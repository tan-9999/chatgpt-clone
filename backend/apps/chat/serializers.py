import re

from django.conf import settings
from rest_framework import serializers

from .models import Conversation, Message, ModelConfig

from .services.sanitize import neutralize_special_tokens

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class ModelConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModelConfig
        fields = ("slug", "display_name", "context_window", "max_output_tokens", "is_default")
        # base_url / served_model_name are deliberately NOT exposed.


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ("id", "role", "content", "status", "prompt_tokens", "completion_tokens", "sources", "created_at")
        read_only_fields = fields


class ConversationSerializer(serializers.ModelSerializer):
    title = serializers.CharField(max_length=200)  # blank rejected, whitespace trimmed
    system_prompt = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    model = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=ModelConfig.objects.filter(is_active=True),
        required=False,
    )
    message_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ("id", "title", "model", "system_prompt", "message_count", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def get_message_count(self, obj):
        return getattr(obj, "message_count", 0)

    def validate_system_prompt(self, value):
        return neutralize_special_tokens(value)


class SendMessageSerializer(serializers.Serializer):
    content = serializers.CharField(trim_whitespace=True)
    temperature = serializers.FloatField(min_value=0.0, max_value=2.0, required=False)

    def validate_content(self, value):
        value = _CONTROL_CHARS.sub("", value).strip()  # strip NULs and other control characters
        value = neutralize_special_tokens(value)
        if not value:
            raise serializers.ValidationError("Message cannot be empty.")
        if len(value) > settings.MAX_USER_MESSAGE_CHARS:
            raise serializers.ValidationError(
                f"Message too long (max {settings.MAX_USER_MESSAGE_CHARS} characters)."
            )
        return value