from rest_framework import serializers

from .models import Conversation, Message, ModelConfig


class ModelConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModelConfig
        fields = ("slug", "display_name", "context_window", "max_output_tokens", "is_default")
        # base_url / served_model_name are deliberately NOT exposed.


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ("id", "role", "content", "status", "prompt_tokens", "completion_tokens", "created_at")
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