from django.contrib import admin

from .models import Conversation, Message, ModelConfig, UsageRecord


@admin.register(ModelConfig)
class ModelConfigAdmin(admin.ModelAdmin):
    list_display = ("slug", "display_name", "served_model_name", "base_url", "is_active", "is_default")
    list_editable = ("is_active",)


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    fields = ("role", "status", "content", "prompt_tokens", "completion_tokens")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "model", "updated_at")
    list_filter = ("model",)
    search_fields = ("title", "user__email")
    inlines = [MessageInline]


@admin.register(UsageRecord)
class UsageRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "model", "prompt_tokens", "completion_tokens", "latency_ms", "ttft_ms", "created_at")
    list_filter = ("model",)