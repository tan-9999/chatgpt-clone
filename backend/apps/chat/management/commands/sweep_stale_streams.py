from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.chat.models import Message
from apps.rag.models import Document


class Command(BaseCommand):
    help = "Mark messages stuck in 'streaming' and documents stuck in 'processing' (e.g. after a crash) as failed."

    def add_arguments(self, parser):
        parser.add_argument("--older-than-minutes", type=int, default=10)

    def handle(self, *args, **options):
        now = timezone.now()
        cutoff = now - timedelta(minutes=options["older_than_minutes"])
        messages = Message.objects.filter(
            status=Message.Status.STREAMING, created_at__lt=cutoff
        ).update(status=Message.Status.ERROR)
        docs = Document.objects.filter(
            status=Document.Status.PROCESSING, created_at__lt=cutoff
        ).update(status=Document.Status.FAILED, error="Processing was interrupted. Please upload again.")
        self.stdout.write(f"Marked {messages} stale message(s) and {docs} stale document(s).")