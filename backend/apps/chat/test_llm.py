import json
from unittest.mock import patch

import httpx
from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from .models import Conversation, Message, ModelConfig, UsageRecord
from .services.context import ContextTooLong, build_context
from .services.llm import ChatResult, LLMError, LLMUnavailable, chat_completion

User = get_user_model()


def _cfg():
    return ModelConfig(
        slug="t", display_name="T", served_model_name="m",
        base_url="http://llm.test/v1", max_output_tokens=100,
    )


class LLMClientTests(SimpleTestCase):
    def test_parses_successful_response(self):
        def handler(request):
            body = json.loads(request.content)
            self.assertEqual(request.url.path, "/v1/chat/completions")
            self.assertEqual(body["model"], "m")
            self.assertFalse(body["stream"])
            self.assertEqual(body["max_tokens"], 100)
            return httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": "Hi!"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            })

        result = async_to_sync(chat_completion)(
            _cfg(), [{"role": "user", "content": "hello"}], transport=httpx.MockTransport(handler)
        )
        self.assertEqual(result.content, "Hi!")
        self.assertEqual((result.prompt_tokens, result.completion_tokens), (12, 3))
        self.assertEqual(result.finish_reason, "stop")

    def test_connection_failure_is_unavailable(self):
        def handler(request):
            raise httpx.ConnectError("refused", request=request)

        with self.assertRaises(LLMUnavailable):
            async_to_sync(chat_completion)(_cfg(), [], transport=httpx.MockTransport(handler))

    def test_http_error_is_llm_error_but_not_unavailable(self):
        transport = httpx.MockTransport(lambda r: httpx.Response(500, text="boom"))
        with self.assertRaises(LLMError) as ctx:
            async_to_sync(chat_completion)(_cfg(), [], transport=transport)
        self.assertNotIsInstance(ctx.exception, LLMUnavailable)

    def test_malformed_body_is_llm_error(self):
        transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"nope": 1}))
        with self.assertRaises(LLMError):
            async_to_sync(chat_completion)(_cfg(), [], transport=transport)


class ContextTests(SimpleTestCase):
    def test_system_first_user_last(self):
        msgs = build_context(
            system_prompt="sys", history=[("user", "a"), ("assistant", "b")],
            user_text="c", context_window=4096, max_output_tokens=1024,
        )
        self.assertEqual([m["role"] for m in msgs], ["system", "user", "assistant", "user"])
        self.assertEqual(msgs[-1]["content"], "c")

    def test_drops_oldest_and_leading_assistant(self):
        history = [
            ("user", "old " * 200),
            ("assistant", "older " * 200),
            ("user", "recent"),
            ("assistant", "reply"),
        ]
        msgs = build_context(
            system_prompt="sys", history=history, user_text="c",
            context_window=700, max_output_tokens=100,
        )
        # "old..." exceeds the budget; "older..." fits but would dangle at the start, so it's dropped too.
        self.assertEqual([m["content"] for m in msgs[1:]], ["recent", "reply", "c"])

    def test_raises_when_new_message_cannot_fit(self):
        with self.assertRaises(ContextTooLong):
            build_context(
                system_prompt="sys", history=[], user_text="x" * 5000,
                context_window=1000, max_output_tokens=200,
            )


class SendApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user("alice@example.com", "S3cure-pass-phrase!")
        self.bob = User.objects.create_user("bob@example.com", "S3cure-pass-phrase!")
        self.model = ModelConfig.objects.create(
            slug="qwen", display_name="Qwen", served_model_name="Qwen/x", is_default=True
        )
        self.conv = Conversation.objects.create(user=self.alice, title="New chat", model=self.model)
        self.url = f"/api/v1/conversations/{self.conv.id}/send/"
        self.client.force_authenticate(self.alice)

    def _fake_llm(self, content="Hello there!", exc=None):
        calls = []

        async def fake(model_cfg, messages, **kwargs):
            calls.append(messages)
            if exc:
                raise exc
            return ChatResult(content=content, prompt_tokens=21, completion_tokens=4,
                              finish_reason="stop", latency_ms=123)

        return calls, patch("apps.chat.views.chat_completion", fake)

    def test_happy_path_persists_messages_usage_and_title(self):
        calls, p = self._fake_llm()
        with p:
            r = self.client.post(self.url, {"content": "  Hi  "}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["assistant_message"]["content"], "Hello there!")
        self.assertEqual(r.data["usage"]["total_tokens"], 25)
        self.assertEqual(self.conv.messages.count(), 2)
        usage = UsageRecord.objects.get()
        self.assertEqual((usage.user, usage.prompt_tokens, usage.completion_tokens, usage.latency_ms),
                         (self.alice, 21, 4, 123))
        self.conv.refresh_from_db()
        self.assertEqual(self.conv.title, "Hi")
        self.assertEqual(calls[0][0]["role"], "system")
        self.assertEqual(calls[0][-1], {"role": "user", "content": "Hi"})

    def test_custom_title_is_not_overwritten(self):
        Conversation.objects.filter(pk=self.conv.pk).update(title="My project")
        _, p = self._fake_llm()
        with p:
            self.client.post(self.url, {"content": "Hi"}, format="json")
        self.conv.refresh_from_db()
        self.assertEqual(self.conv.title, "My project")

    def test_history_and_conversation_system_prompt_are_sent(self):
        Conversation.objects.filter(pk=self.conv.pk).update(system_prompt="Talk like a pirate")
        Message.objects.create(conversation=self.conv, role="user", content="earlier question")
        Message.objects.create(conversation=self.conv, role="assistant", content="earlier answer")
        calls, p = self._fake_llm()
        with p:
            self.client.post(self.url, {"content": "new question"}, format="json")
        self.assertIn("pirate", calls[0][0]["content"])
        self.assertEqual([m["content"] for m in calls[0][1:]],
                         ["earlier question", "earlier answer", "new question"])

    def test_errored_or_cancelled_messages_are_not_sent_as_history(self):
        Message.objects.create(conversation=self.conv, role="user", content="q")
        Message.objects.create(conversation=self.conv, role="assistant", content="partial", status="cancelled")
        calls, p = self._fake_llm()
        with p:
            self.client.post(self.url, {"content": "next"}, format="json")
        self.assertEqual([m["content"] for m in calls[0][1:]], ["q", "next"])

    def test_cannot_send_to_someone_elses_conversation(self):
        theirs = Conversation.objects.create(user=self.bob, title="x", model=self.model)
        calls, p = self._fake_llm()
        with p:
            r = self.client.post(f"/api/v1/conversations/{theirs.id}/send/", {"content": "hi"}, format="json")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(calls, [])
        self.assertEqual(theirs.messages.count(), 0)

    def test_requires_auth(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(self.url, {"content": "hi"}, format="json").status_code, 401)

    def test_input_validation(self):
        calls, p = self._fake_llm()
        with p:
            for bad in ["", "   ", "\x00\x01", "x" * 8001]:
                r = self.client.post(self.url, {"content": bad}, format="json")
                self.assertEqual(r.status_code, 400, repr(bad[:10]))
        self.assertEqual(calls, [])

    def test_control_characters_are_stripped(self):
        calls, p = self._fake_llm()
        with p:
            r = self.client.post(self.url, {"content": "he\x07l\x1blo"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(calls[0][-1]["content"], "hello")

    def test_null_characters_are_rejected(self):
        calls, p = self._fake_llm()
        with p:
            r = self.client.post(self.url, {"content": "he\x00llo"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(calls, [])


    def test_model_server_down_returns_503_and_persists_nothing(self):
        _, p = self._fake_llm(exc=LLMUnavailable("down"))
        with p:
            r = self.client.post(self.url, {"content": "hi"}, format="json")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.conv.messages.count(), 0)
        self.assertEqual(UsageRecord.objects.count(), 0)

    def test_model_server_error_returns_502_without_leaking_details(self):
        _, p = self._fake_llm(exc=LLMError("secret internal traceback"))
        with p:
            r = self.client.post(self.url, {"content": "hi"}, format="json")
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("secret", str(r.data))