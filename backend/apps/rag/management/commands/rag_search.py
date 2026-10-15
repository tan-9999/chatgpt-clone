from django.core.management.base import BaseCommand
from pgvector.django import CosineDistance

from apps.rag import embeddings
from apps.rag.models import Document, DocumentChunk


class Command(BaseCommand):
    help = "Show the closest chunks for a query in one conversation (to tune RAG_MAX_DISTANCE / chunking)."

    def add_arguments(self, parser):
        parser.add_argument("conversation_id")
        parser.add_argument("query")
        parser.add_argument("--k", type=int, default=8)

    def handle(self, *args, **options):
        vector = embeddings.embed_texts([options["query"]])[0]
        rows = (
            DocumentChunk.objects.filter(
                conversation_id=options["conversation_id"], document__status=Document.Status.READY
            )
            .select_related("document")
            .annotate(distance=CosineDistance("embedding", vector))
            .order_by("distance")[: options["k"]]
        )
        for r in rows:
            self.stdout.write(f"{r.distance:.3f}  {r.document.filename}#{r.chunk_index}  {r.content[:80]!r}")