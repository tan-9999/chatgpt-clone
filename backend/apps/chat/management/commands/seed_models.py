from django.core.management.base import BaseCommand

from apps.chat.models import ModelConfig

MODELS = [
    {
        "slug": "qwen2.5-1.5b",
        "display_name": "Qwen2.5 1.5B Instruct",
        "served_model_name": "Qwen/Qwen2.5-1.5B-Instruct",
        "base_url": "http://localhost:8000/v1",
        "context_window": 4096,
        "max_output_tokens": 1024,
        "is_active": True,
        "is_default": True,
    },
    {
        "slug": "llama3.2-3b",
        "display_name": "Llama 3.2 3B Instruct",
        "served_model_name": "meta-llama/Llama-3.2-3B-Instruct",
        "base_url": "http://localhost:8001/v1",
        "context_window": 4096,
        "max_output_tokens": 1024,
        "is_active": False,  # enable in admin once you serve it
        "is_default": False,
    },
]


class Command(BaseCommand):
    help = "Create or update the default ModelConfig rows."

    def handle(self, *args, **options):
        for data in MODELS:
            slug = data.pop("slug")
            obj, created = ModelConfig.objects.update_or_create(slug=slug, defaults=data)
            self.stdout.write(f"{'Created' if created else 'Updated'}: {obj.slug}")