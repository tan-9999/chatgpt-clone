from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

from .models import Conversation, Message, ModelConfig, UsageRecord

User = get_user_model()
CONVS = "/api/v1/conversations/"


class ChatApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user("alice@example.com", "S3cure-pass-phrase!")
        self.bob = User.objects.create_user("bob@example.com", "S3cure-pass-phrase!")
        self.qwen = ModelConfig.objects.create(
            slug="qwen", display_name="Qwen", served_model_name="Qwen/x", is_default=True
        )
        self.inactive = ModelConfig.objects.create(
            slug="off", display_name="Off", served_model_name="off/x", is_active=False
        )
        self.client.force_authenticate(self.alice)

    def _make(self, user, title="Chat"):
        return Conversation.objects.create(user=user, title=title, model=self.qwen)

    # --- auth / isolation ---
    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(CONVS).status_code, 401)

    def test_list_only_shows_own_conversations(self):
        self._make(self.alice, "mine")
        self._make(self.bob, "theirs")
        r = self.client.get(CONVS)
        self.assertEqual([c["title"] for c in r.data["results"]], ["mine"])

    def test_other_users_conversation_is_404_for_every_verb(self):
        theirs = self._make(self.bob)
        url = f"{CONVS}{theirs.id}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"title": "pwned"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.client.get(f"{url}messages/").status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual(theirs.title, "Chat")

    def test_cannot_assign_conversation_to_another_user(self):
        r = self.client.post(CONVS, {"title": "x", "user": self.bob.id}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Conversation.objects.get(pk=r.data["id"]).user, self.alice)

    # --- create / rename / delete ---
    def test_create_uses_default_model(self):
        r = self.client.post(CONVS, {"title": "Hello"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["model"], "qwen")

    def test_cannot_pick_inactive_model(self):
        r = self.client.post(CONVS, {"title": "x", "model": "off"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_rename_trims_whitespace(self):
        c = self._make(self.alice)
        r = self.client.patch(f"{CONVS}{c.id}/", {"title": "  Renamed  "}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["title"], "Renamed")

    def test_rejects_blank_and_overlong_titles(self):
        c = self._make(self.alice)
        for bad in ["", "   ", "x" * 201]:
            r = self.client.patch(f"{CONVS}{c.id}/", {"title": bad}, format="json")
            self.assertEqual(r.status_code, 400, bad)

    def test_rejects_overlong_system_prompt(self):
        r = self.client.post(CONVS, {"title": "x", "system_prompt": "a" * 4001}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_put_not_allowed(self):
        c = self._make(self.alice)
        self.assertEqual(self.client.put(f"{CONVS}{c.id}/", {"title": "x"}, format="json").status_code, 405)

    def test_delete_cascades_messages_but_keeps_usage(self):
        c = self._make(self.alice)
        m = Message.objects.create(conversation=c, role="user", content="hi")
        UsageRecord.objects.create(user=self.alice, conversation=c, message=m, prompt_tokens=5)
        self.assertEqual(self.client.delete(f"{CONVS}{c.id}/").status_code, 204)
        self.assertEqual(Message.objects.count(), 0)
        usage = UsageRecord.objects.get()
        self.assertIsNone(usage.conversation)
        self.assertEqual(usage.total_tokens, 5)

    # --- messages / ordering ---
    def test_messages_are_chronological_and_counted(self):
        c = self._make(self.alice)
        Message.objects.create(conversation=c, role="user", content="one")
        Message.objects.create(conversation=c, role="assistant", content="two")
        r = self.client.get(f"{CONVS}{c.id}/messages/")
        self.assertEqual([m["content"] for m in r.data["results"]], ["one", "two"])
        self.assertEqual(self.client.get(f"{CONVS}{c.id}/").data["message_count"], 2)

    def test_new_message_moves_conversation_to_top(self):
        old = self._make(self.alice, "old")
        self._make(self.alice, "newer")
        Message.objects.create(conversation=old, role="user", content="bump")
        r = self.client.get(CONVS)
        self.assertEqual(r.data["results"][0]["title"], "old")

    # --- models endpoint ---
    def test_models_list_hides_infra_and_inactive(self):
        r = self.client.get("/api/v1/models/")
        self.assertEqual([m["slug"] for m in r.data], ["qwen"])
        self.assertNotIn("base_url", r.data[0])
        self.assertNotIn("served_model_name", r.data[0])

    def test_only_one_default_model(self):
        other = ModelConfig.objects.create(
            slug="other", display_name="Other", served_model_name="o/x", is_default=True
        )
        self.qwen.refresh_from_db()
        self.assertFalse(self.qwen.is_default)
        self.assertTrue(other.is_default)