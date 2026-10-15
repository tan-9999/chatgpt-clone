import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class ModelConfig(models.Model):
    """A self-hosted model the user can pick. Each can live on its own vLLM instance."""

    slug = models.SlugField(unique=True)
    display_name = models.CharField(max_length=100)
    served_model_name = models.CharField(
        max_length=200,
        help_text="Exact model name vLLM serves (what goes in the 'model' field of the request).",
    )
    base_url = models.URLField(
        default="http://localhost:8000/v1",
        help_text="OpenAI-compatible base URL of the server hosting this model.",
    )
    context_window = models.PositiveIntegerField(default=4096)
    max_output_tokens = models.PositiveIntegerField(default=1024)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="single_default_model",
            )
        ]

    def __str__(self):
        return self.display_name

    def save(self, *args, **kwargs):
        if self.is_default:
            with transaction.atomic():
                ModelConfig.objects.exclude(pk=self.pk).filter(is_default=True).update(is_default=False)
                super().save(*args, **kwargs)
        else:
            super().save(*args, **kwargs)

    @classmethod
    def get_default(cls):
        return cls.objects.filter(is_active=True).order_by("-is_default", "id").first()
    @classmethod
    async def aget_default(cls):
        return await cls.objects.filter(is_active=True).order_by("-is_default", "id").afirst()


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations"
    )
    title = models.CharField(max_length=200, default="New chat")
    model = models.ForeignKey(
        ModelConfig, null=True, blank=True, on_delete=models.SET_NULL, related_name="conversations"
    )
    system_prompt = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["user", "-updated_at"])]

    def __str__(self):
        return f"{self.title} ({self.user_id})"


class Message(models.Model):
    class Role(models.TextChoices):
        SYSTEM = "system"
        USER = "user"
        ASSISTANT = "assistant"

    class Status(models.TextChoices):
        COMPLETE = "complete"
        STREAMING = "streaming"
        ERROR = "error"
        CANCELLED = "cancelled"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.COMPLETE)
    prompt_tokens = models.PositiveIntegerField(null=True, blank=True)
    completion_tokens = models.PositiveIntegerField(null=True, blank=True)
    sources = models.JSONField(default=list, blank=True)  # chunks the model was shown (for citations)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["conversation", "created_at"])]

    def __str__(self):
        return f"{self.role}: {self.content[:40]}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Bump the conversation so the sidebar sorts by recent activity.
        Conversation.objects.filter(pk=self.conversation_id).update(updated_at=timezone.now())


class UsageRecord(models.Model):
    """One row per model call. Survives conversation deletion for accurate stats."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="usage_records"
    )
    conversation = models.ForeignKey(
        Conversation, null=True, blank=True, on_delete=models.SET_NULL, related_name="usage_records"
    )
    message = models.ForeignKey(
        Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="usage_records"
    )
    model = models.ForeignKey(
        ModelConfig, null=True, blank=True, on_delete=models.SET_NULL, related_name="usage_records"
    )
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0, help_text="Total request time")
    ttft_ms = models.PositiveIntegerField(null=True, blank=True, help_text="Time to first token")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    @property
    def total_tokens(self):
        return self.prompt_tokens + self.completion_tokens