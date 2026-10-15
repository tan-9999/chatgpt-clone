import uuid

from django.conf import settings
from django.db import models
from pgvector.django import VectorField

EMBEDDING_DIM = 384  # BAAI/bge-small-en-v1.5. Changing the model means a new migration AND re-embedding.


class Document(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing"
        READY = "ready"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    conversation = models.ForeignKey("chat.Conversation", on_delete=models.CASCADE, related_name="documents")
    filename = models.CharField(max_length=255)
    size_bytes = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PROCESSING)
    error = models.CharField(max_length=255, blank=True, default="")
    chunk_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["conversation", "-created_at"])]

    def __str__(self):
        return f"{self.filename} ({self.status})"


class DocumentChunk(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    # Denormalized so retrieval filters on one indexed column instead of joining.
    conversation = models.ForeignKey("chat.Conversation", on_delete=models.CASCADE, related_name="+")
    chunk_index = models.PositiveIntegerField()
    content = models.TextField()
    embedding = VectorField(dimensions=EMBEDDING_DIM)

    class Meta:
        ordering = ["document_id", "chunk_index"]
        indexes = [models.Index(fields=["conversation"])]