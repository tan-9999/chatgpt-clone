from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ("id", "filename", "size_bytes", "status", "error", "chunk_count", "created_at")
        read_only_fields = fields