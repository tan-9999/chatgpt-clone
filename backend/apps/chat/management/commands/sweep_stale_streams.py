from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.chat.models import Message


class Command(BaseCommand):
    help = "Mark assistant messages stuck in 'streaming' (e.g. after a server crash) as 'error'."

    def add_arguments(self, parser):
        parser.add_argument("--older-than-minutes", type=int, default=10)

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(minutes=options["older_than_minutes"])
        count = Message.objects.filter(
            status=Message.Status.STREAMING, created_at__lt=cutoff
        ).update(status=Message.Status.ERROR)
        self.stdout.write(f"Marked {count} stale message(s) as error.")