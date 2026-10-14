from django.conf import settings
from django.core.management.base import BaseCommand

from apps.chat.models import ModelConfig

# Connection details come from config (the source of truth). Admin choices such as
# is_active / is_default are only set when a row is first created, then left alone.
CONNECTION_FIELDS = ("display_name", "served_model_name", "base_url", "context_window", "max_output_tokens")


def model_rows():
    host = settings.LLM_HOST
    return [
        {
            "slug": "qwen2.5-1.5b",
            "display_name": "Qwen2.5 1.5B Instruct",
            "served_model_name": "Qwen/Qwen2.5-1.5B-Instruct",
            "base_url": f"http://{host}:8000/v1",
            "context_window": 4096,
            "max_output_tokens": 1024,
            "is_active": True,
            "is_default": True,
        },
        {
            "slug": "llama3.2-3b",
            "display_name": "Llama 3.2 3B Instruct",
            "served_model_name": "meta-llama/Llama-3.2-3B-Instruct",
            "base_url": f"http://{host}:8001/v1",
            "context_window": 4096,
            "max_output_tokens": 1024,
            "is_active": False,  # enable in the admin once you serve it
            "is_default": False,
        },
    ]


class Command(BaseCommand):
    help = "Create model rows, and re-sync their connection details (host/ports) on existing ones."

    def handle(self, *args, **options):
        for data in model_rows():
            obj, created = ModelConfig.objects.get_or_create(slug=data["slug"], defaults=data)
            if created:
                self.stdout.write(f"Created: {obj.slug}")
                continue
            for field in CONNECTION_FIELDS:
                setattr(obj, field, data[field])
            obj.save(update_fields=list(CONNECTION_FIELDS))
            self.stdout.write(f"Updated connection: {obj.slug} -> {obj.base_url}")