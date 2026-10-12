import asyncio
import json
from unittest.mock import patch

import httpx
from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from rest_framework_simplejwt.tokens import AccessToken

from . import streaming
from .models import Conversation, Message, ModelConfig, UsageRecord
from .services.llm import Delta, Done, LLMError, LLMUnavailable, stream_chat_completion

User = get_user_model()


def _cfg():
    return ModelConfig(
        slug="t", display_name="T", served_model_name="m",
        base_url="http://llm.test/v1", max_output_tokens=100,
    )


SSE_BODY = (
    'data: {"choices":[{"delta":{"role":"assistant","content":""},"finish_reason":null}]}\n\n'
    'data: {"choices":[{"delta":{"content":"Hel"},"finish_reason":null}]}\n\n'
    ': keep-alive\n\n'
    'data: {"choices":[{"delta":{"content":"lo"},"finish_reason":"stop"}]}\n\n'
    'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":2,"total_tokens":12}}\n\n'
    'data: [DONE]\n\n'
)


def _collect(agen):
    async def run():
        return [e async for e in agen]
    return async_to_sync(run)()


class _Chunked(httpx.AsyncByteStream):
    """Delivers the body in tiny pieces, like a real network would."""
    def __init__(self, body: bytes, size: int):
        self.body, self.size = body, size

    async def __aiter__(self):
        for i in range(0, len(self.body), self.size):
            yield self.body[i:i + self.size]


class StreamClientTests(SimpleTestCase):
    def _transport(self, body, status=200):
        def handler(request):
            payload = json.loads(request.content)
            self.assertTrue(payload["stream"])
            self.assertEqual(payload["stream_options"], {"include_usage": True})
            return httpx.Response(status, content=body.encode(), headers={"content-type": "text/event-stream"})
        return httpx.MockTransport(handler)

    def test_parses_deltas_and_usage(self):
        events = _collect(stream_chat_completion(_cfg(), [], transport=self._transport(SSE_BODY)))
        self.assertEqual([e.text for e in events if isinstance(e, Delta)], ["Hel", "lo"])
        done = events[-1]
        self.assertIsInstance(done, Done)
        self.assertEqual((done.finish_reason, done.prompt_tokens, done.completion_tokens), ("stop", 10, 2))

    def test_handles_chunks_split_across_network_boundaries(self):
        transport = httpx.MockTransport(
            lambda r: httpx.Response(200, stream=_Chunked(SSE_BODY.encode(), 7))
        )
        events = _collect(stream_chat_completion(_cfg(), [], transport=transport))
        self.assertEqual("".join(e.text for e in events if isinstance(e, Delta)), "Hello")
        self.assertIsInstance(events[-1], Done)

    def test_missing_done_marker_is_an_error(self):
        body = SSE_BODY.replace("data: [DONE]\n\n", "")
        with self.assertRaises(LLMError):
            _collect(stream_chat_completion(_cfg(), [], transport=self._transport(body)))

    def test_error_chunk_is_an_error(self):
        body = 'data: {"error": {"message": "boom"}}\n\n'
        with self.assertRaises(LLMError):
            _collect(stream_chat_completion(_cfg(), [], transport=self._transport(body)))

    def test_http_error_status(self):
        with self.assertRaises(LLMError) as ctx:
            _collect(stream_chat_completion(_cfg(), [], transport=self._transport("oops", status=500)))
        self.assertNotIsInstance(ctx.exception, LLMUnavailable)

    def test_connection_refused_is_unavailable(self):
        def handler(request):
            raise httpx.ConnectError("refused", request=request)
        with self.assertRaises(LLMUnavailable):
            _collect(stream_chat_completion(_cfg(), [], transport=httpx.MockTransport(handler)))


def _parse_sse(raw: str):
    events = []
    for block in raw.strip().split("\n\n"):
        event = data = None
        for line in block.split("\n"):
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        events.append((event, data))
    return events


class StreamApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user("alice@example.com", "S3cure-pass-phrase!")
        self.bob = User.objects.create_user("bob@example.com", "S3cure-pass-phrase!")
        self.model = ModelConfig.objects.create(
            slug="qwen", display_name="Qwen", served_model_name="Qwen/x", is_default=True
        )
        self.conv = Conversation.objects.create(user=self.alice, title="New chat", model=self.model)
        self.url = f"/api/v1/conversations/{self.conv.id}/stream/"
        self.auth = {"Authorization": f"Bearer {AccessToken.for_user(self.alice)}"}

    # --- helpers ---
    def _fake_stream(self, chunks=("Hel", "lo", " world"), *, raise_after=None, exc=None):
        calls = []

        async def gen(model_cfg, messages, **kwargs):
            calls.append(messages)
            for i, c in enumerate(chunks):
                if raise_after is not None and i == raise_after:
                    raise exc
                yield Delta(c)
            yield Done("stop", 20, len(chunks))

        return calls, patch("apps.chat.streaming.stream_chat_completion", gen)

    async def _post(self, content="Hi", headers=None, data=None):
        body = data if data is not None else json.dumps({"content": content})
        return await self.async_client.post(
            self.url,
            data=body,
            content_type="application/json",
            headers=self.auth if headers is None else headers,
        )

    async def _read(self, resp):
        raw = b"".join([c async for c in resp.streaming_content]).decode()
        await streaming.wait_for_background_tasks()
        return _parse_sse(raw)

    # --- happy path ---
    async def test_streams_events_and_persists_everything(self):
        calls, p = self._fake_stream()
        with p:
            resp = await self._post("  Hi  ")
            events = await self._read(resp)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp["Content-Type"].startswith("text/event-stream"))
        self.assertEqual(resp["X-Accel-Buffering"], "no")
        self.assertEqual([e for e, _ in events], ["meta", "delta", "delta", "delta", "done"])
        self.assertEqual("".join(d["text"] for e, d in events if e == "delta"), "Hello world")
        done = events[-1][1]
        self.assertEqual(done["usage"], {"prompt_tokens": 20, "completion_tokens": 3, "total_tokens": 23})
        self.assertIsNotNone(done["ttft_ms"])

        msgs = [m async for m in Message.objects.filter(conversation=self.conv).order_by("id")]
        self.assertEqual([(m.role, m.content, m.status) for m in msgs],
                         [("user", "Hi", "complete"), ("assistant", "Hello world", "complete")])
        self.assertEqual(msgs[1].completion_tokens, 3)
        usage = await UsageRecord.objects.aget()
        self.assertEqual((usage.prompt_tokens, usage.completion_tokens), (20, 3))
        self.assertIsNotNone(usage.ttft_ms)
        conv = await Conversation.objects.aget(pk=self.conv.pk)
        self.assertEqual(conv.title, "Hi")
        self.assertEqual(calls[0][-1], {"role": "user", "content": "Hi"})

    # --- auth / isolation / validation (all before streaming starts) ---
    async def test_requires_valid_token(self):
        calls, p = self._fake_stream()
        with p:
            r1 = await self._post(headers={})
            r2 = await self._post(headers={"Authorization": "Bearer nonsense"})
        self.assertEqual((r1.status_code, r2.status_code), (401, 401))
        self.assertEqual(calls, [])

    async def test_other_users_conversation_is_404(self):
        theirs = await Conversation.objects.acreate(user=self.bob, title="x", model=self.model)
        calls, p = self._fake_stream()
        with p:
            r = await self.async_client.post(
                f"/api/v1/conversations/{theirs.id}/stream/",
                data=json.dumps({"content": "hi"}), content_type="application/json",
                headers=self.auth,
            )
        self.assertEqual(r.status_code, 404)
        self.assertEqual(calls, [])
        self.assertEqual(await Message.objects.filter(conversation=theirs).acount(), 0)

    async def test_get_is_not_allowed(self):
        r = await self.async_client.get(self.url, headers=self.auth)
        self.assertEqual(r.status_code, 405)

    async def test_invalid_input_is_rejected_without_calling_the_model(self):
        calls, p = self._fake_stream()
        with p:
            for bad in ["", "   ", "x" * 8001]:
                self.assertEqual((await self._post(bad)).status_code, 400, repr(bad[:10]))
            self.assertEqual((await self._post(data="not json")).status_code, 400)
        self.assertEqual(calls, [])
        self.assertEqual(await Message.objects.acount(), 0)

    # --- failures ---
    async def test_upstream_down_before_first_token(self):
        _, p = self._fake_stream(raise_after=0, exc=LLMUnavailable("down"))
        with p:
            events = await self._read(await self._post())
        self.assertEqual([e for e, _ in events], ["meta", "error"])
        self.assertFalse(events[-1][1]["partial"])
        assistant = await Message.objects.aget(conversation=self.conv, role="assistant")
        self.assertEqual((assistant.status, assistant.content), ("error", ""))
        self.assertEqual(await Message.objects.filter(role="user").acount(), 1)  # user message kept
        self.assertEqual(await UsageRecord.objects.acount(), 0)

    async def test_failure_mid_stream_keeps_partial_text(self):
        _, p = self._fake_stream(raise_after=2, exc=LLMError("secret internal detail"))
        with p:
            events = await self._read(await self._post())
        self.assertEqual([e for e, _ in events], ["meta", "delta", "delta", "error"])
        self.assertTrue(events[-1][1]["partial"])
        self.assertNotIn("secret", json.dumps(events[-1][1]))
        assistant = await Message.objects.aget(conversation=self.conv, role="assistant")
        self.assertEqual((assistant.status, assistant.content), ("error", "Hello"))
        usage = await UsageRecord.objects.aget()
        self.assertEqual(usage.completion_tokens, 2)  # approximated from delta count

    # --- client disconnect ---
    async def test_cancel_mid_stream_saves_partial_and_marks_cancelled(self):
        started = asyncio.Event()

        async def gen(model_cfg, messages, **kwargs):
            yield Delta("Hel")
            yield Delta("lo")
            started.set()
            await asyncio.sleep(30)  # simulates waiting on vLLM
            yield Done("stop", 1, 2)

        with patch("apps.chat.streaming.stream_chat_completion", gen):
            resp = await self._post()

            async def consume():
                async for _ in resp.streaming_content:
                    pass

            task = asyncio.ensure_future(consume())
            await asyncio.wait_for(started.wait(), timeout=5)
            await asyncio.sleep(0.05)  # let the two deltas reach the consumer
            task.cancel()  # what Django does when the client disconnects
            with self.assertRaises(asyncio.CancelledError):
                await task
            await streaming.wait_for_background_tasks()

        assistant = await Message.objects.aget(conversation=self.conv, role="assistant")
        self.assertEqual((assistant.status, assistant.content), ("cancelled", "Hello"))
        usage = await UsageRecord.objects.aget()
        self.assertEqual(usage.completion_tokens, 2)