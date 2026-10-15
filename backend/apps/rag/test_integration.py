import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework_simplejwt.tokens import AccessToken

from apps.chat import streaming
from apps.chat.models import Conversation, Message, ModelConfig
from apps.chat.services.llm import Delta, Done

from .models import Document, DocumentChunk
from .tests import fake_embed

User = get_user_model()


def parse_sse(raw):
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


@override_settings(RAG_MAX_DISTANCE=0.6)
class StreamRagTests(TestCase):
    def setUp(self):
        cache.clear()
        patcher = patch("apps.rag.embeddings.embed_texts", fake_embed)
        self.embed_spy = patcher.start()
        self.addCleanup(patcher.stop)

        self.alice = User.objects.create_user("alice@example.com", "S3cure-pass-phrase!")
        self.model = ModelConfig.objects.create(
            slug="qwen", display_name="Qwen", served_model_name="Qwen/x", is_default=True
        )
        self.conv = Conversation.objects.create(user=self.alice, title="New chat", model=self.model)
        self.url = f"/api/v1/conversations/{self.conv.id}/stream/"
        self.auth = {"Authorization": f"Bearer {AccessToken.for_user(self.alice)}"}

    def _fake_llm(self):
        calls = []

        async def gen(model_cfg, messages, **kwargs):
            calls.append(messages)
            yield Delta("Paris [1]")
            yield Done("stop", 40, 3)

        return calls, patch("apps.chat.streaming.stream_chat_completion", gen)

    async def _ask(self, question):
        resp = await self.async_client.post(
            self.url, data=json.dumps({"content": question}),
            content_type="application/json", headers=self.auth,
        )
        raw = b"".join([c async for c in resp.streaming_content]).decode()
        await streaming.wait_for_background_tasks()
        return parse_sse(raw)

    async def _add_document(self, filename, text):
        doc = await Document.objects.acreate(
            user=self.alice, conversation=self.conv, filename=filename,
            size_bytes=len(text), status=Document.Status.READY, chunk_count=1,
        )
        await DocumentChunk.objects.acreate(
            document=doc, conversation=self.conv, chunk_index=0,
            content=text, embedding=fake_embed([text])[0],
        )

    async def test_retrieved_context_reaches_the_model_and_sources_are_saved(self):
        await self._add_document("france.txt", "The capital of France is Paris.")
        calls, p = self._fake_llm()
        with p:
            events = await self._ask("What is the capital of France?")

        sent = calls[0][-1]["content"]
        self.assertIn('<document id="1" source="france.txt">', sent)
        self.assertTrue(sent.endswith("Question: What is the capital of France?"))

        meta = events[0][1]
        self.assertEqual(meta["sources"][0]["filename"], "france.txt")

        assistant = await Message.objects.aget(conversation=self.conv, role="assistant")
        self.assertEqual(assistant.sources[0]["filename"], "france.txt")
        user = await Message.objects.aget(conversation=self.conv, role="user")
        self.assertEqual(user.content, "What is the capital of France?")  # stored plain

    async def test_history_does_not_replay_old_document_blocks(self):
        await self._add_document("france.txt", "The capital of France is Paris.")
        calls, p = self._fake_llm()
        with p:
            await self._ask("What is the capital of France?")
            await self._ask("And what is the capital of France again?")
        history = [m["content"] for m in calls[1][1:-1]]
        self.assertEqual(history[0], "What is the capital of France?")
        self.assertFalse(any("<document" in m for m in history))

    async def test_chat_without_documents_is_unchanged(self):
        calls, p = self._fake_llm()
        with p:
            events = await self._ask("Hello there")
        self.assertEqual(calls[0][-1]["content"], "Hello there")
        self.assertEqual(events[0][1]["sources"], [])