import os

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.shortcuts import get_object_or_404
from django.utils.text import get_valid_filename
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.chat.models import Conversation
from apps.chat.services.limits import check_upload_limit

from .ingest import ALLOWED_EXTENSIONS, start_processing
from .models import Document
from .serializers import DocumentSerializer


def _safe_name(raw: str) -> str:
    base = os.path.basename((raw or "").replace("\\", "/"))
    try:
        name = get_valid_filename(base)
    except SuspiciousFileOperation:
        name = ""
    return (name or "document")[:200]


class ConversationDocumentsView(APIView):
    parser_classes = [MultiPartParser]

    def get(self, request, conversation_id):
        conversation = get_object_or_404(Conversation, pk=conversation_id, user=request.user)
        docs = Document.objects.filter(conversation=conversation)
        return Response(DocumentSerializer(docs, many=True).data)

    def post(self, request, conversation_id):
        limited = check_upload_limit(request.user.pk)
        if limited:
            return Response(
                {"detail": limited.message, "retry_after": limited.retry_after},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(limited.retry_after)},
            )

        conversation = get_object_or_404(Conversation, pk=conversation_id, user=request.user)

        upload = request.FILES.get("file")
        if upload is None:
            return Response({"detail": "Attach a file in the 'file' field."}, status=400)
        if upload.size > settings.RAG_MAX_UPLOAD_BYTES:
            mb = settings.RAG_MAX_UPLOAD_BYTES / 1024 / 1024
            return Response({"detail": f"File too large (max {mb:g} MB)."}, status=400)

        name = _safe_name(upload.name)
        if os.path.splitext(name.lower())[1] not in ALLOWED_EXTENSIONS:
            return Response({"detail": "Only .txt, .md and .pdf files are supported."}, status=400)
        if Document.objects.filter(conversation=conversation).count() >= settings.RAG_MAX_DOCS_PER_CONVERSATION:
            return Response(
                {"detail": f"This conversation already has {settings.RAG_MAX_DOCS_PER_CONVERSATION} documents. Delete one first."},
                status=400,
            )

        data = upload.read()
        doc = Document.objects.create(
            user=request.user, conversation=conversation, filename=name, size_bytes=len(data)
        )
        start_processing(doc.pk, data)
        doc.refresh_from_db()
        return Response(DocumentSerializer(doc).data, status=status.HTTP_202_ACCEPTED)


class DocumentDetailView(APIView):
    def _get(self, request, conversation_id, document_id):
        return get_object_or_404(
            Document, pk=document_id, conversation_id=conversation_id, user=request.user
        )

    def get(self, request, conversation_id, document_id):
        return Response(DocumentSerializer(self._get(request, conversation_id, document_id)).data)

    def delete(self, request, conversation_id, document_id):
        self._get(request, conversation_id, document_id).delete()  # chunks cascade
        return Response(status=status.HTTP_204_NO_CONTENT)