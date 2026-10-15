import logging

from asgiref.sync import async_to_sync
from django.conf import settings
from django.db import transaction
from django.db.models import Count
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .models import Conversation, Message, ModelConfig, UsageRecord
from .serializers import (
    ConversationSerializer,
    MessageSerializer,
    ModelConfigSerializer,
    SendMessageSerializer,
)
from .services.context import ContextTooLong, build_context
from .services.llm import LLMError, LLMUnavailable, chat_completion

from rest_framework.exceptions import PermissionDenied

from .services.context import ContextTooLong, build_context, compose_system_prompt
from .services.limits import (
    acquire_stream_slot,
    check_message_limits,
    concurrency_message,
    release_stream_slot,
)
from .services.sanitize import looks_like_injection

from .services.context import ContextTooLong, build_messages, compose_system_prompt
from apps.rag.retrieval import build_augmented_message, safe_retrieve

logger = logging.getLogger(__name__)

DEFAULT_TITLE = "New chat"


class MessagePagination(PageNumberPagination):
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 500


class ModelListView(generics.ListAPIView):
    """GET /models/ : the models a user may choose from."""
    serializer_class = ModelConfigSerializer
    queryset = ModelConfig.objects.filter(is_active=True)
    pagination_class = None


class ConversationViewSet(viewsets.ModelViewSet):
    serializer_class = ConversationSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]  # no PUT

    def get_queryset(self):
        # THE isolation rule: every query is scoped to the requesting user.
        return (
            Conversation.objects.filter(user=self.request.user)
            .select_related("model")
            .annotate(message_count=Count("messages"))
            .order_by("-updated_at")
        )

    def perform_create(self, serializer):
        if Conversation.objects.filter(user=self.request.user).count() >= settings.MAX_CONVERSATIONS_PER_USER:
            raise PermissionDenied(
                f"Conversation limit reached ({settings.MAX_CONVERSATIONS_PER_USER}). Delete some to create new ones."
            )
        model = serializer.validated_data.get("model") or ModelConfig.get_default()
        serializer.save(user=self.request.user, model=model)

    @action(detail=True, methods=["get"], pagination_class=MessagePagination)
    def messages(self, request, pk=None):
        conversation = self.get_object()  # 404 if it isn't yours
        page = self.paginate_queryset(conversation.messages.order_by("created_at", "id"))
        return self.get_paginated_response(MessageSerializer(page, many=True).data)

    @action(detail=True, methods=["post"], url_path="send")
    def send(self, request, pk=None):
        """Non-streaming chat turn."""
        limited = check_message_limits(request.user.pk)
        if limited:
            return Response(
                {"detail": limited.message, "retry_after": limited.retry_after},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(limited.retry_after)},
            )

        conversation = self.get_object()  # 404 if it isn't yours

        serializer = SendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        text = serializer.validated_data["content"]
        temperature = serializer.validated_data.get("temperature", 0.7)

        model_cfg = conversation.model if (conversation.model and conversation.model.is_active) else None
        model_cfg = model_cfg or ModelConfig.get_default()
        if model_cfg is None:
            return Response({"detail": "No model is available."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        history = list(
            conversation.messages.filter(
                status=Message.Status.COMPLETE,
                role__in=[Message.Role.USER, Message.Role.ASSISTANT],
            ).values_list("role", "content")
        )

        chunks = safe_retrieve(conversation.pk, text)
        augmented, sources = build_augmented_message(text, chunks)
        try:
            messages, used_docs = build_messages(
                system_prompt=compose_system_prompt(conversation.system_prompt),
                history=history,
                question=text,
                augmented=augmented,
                context_window=model_cfg.context_window,
                max_output_tokens=model_cfg.max_output_tokens,
            )
        except ContextTooLong as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if not used_docs:
            sources = []

        if looks_like_injection(text):
            logger.warning("possible prompt injection (user=%s conversation=%s)", request.user.pk, conversation.pk)

        if not acquire_stream_slot(request.user.pk):
            return Response(
                {"detail": concurrency_message(), "retry_after": 3},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": "3"},
            )
        try:
            result = async_to_sync(chat_completion)(model_cfg, messages, temperature=temperature)
        except LLMUnavailable:
            logger.warning("LLM unreachable for model %s", model_cfg.slug)
            return Response(
                {"detail": "The model server is unavailable. Try again shortly."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except LLMError:
            logger.exception("LLM error for model %s", model_cfg.slug)
            return Response(
                {"detail": "The model server returned an error."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        finally:
            release_stream_slot(request.user.pk)

        with transaction.atomic():
            user_msg = Message.objects.create(
                conversation=conversation, role=Message.Role.USER, content=text
            )
            assistant_msg = Message.objects.create(
                conversation=conversation,
                role=Message.Role.ASSISTANT,
                content=result.content,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                sources=sources,
            )
            UsageRecord.objects.create(
                user=request.user,
                conversation=conversation,
                message=assistant_msg,
                model=model_cfg,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                latency_ms=result.latency_ms,
            )

            title = conversation.title
            if title == DEFAULT_TITLE:
                title = text.splitlines()[0][:60]
                Conversation.objects.filter(pk=conversation.pk, title=DEFAULT_TITLE).update(title=title)

        return Response(
            {
                "title": title,
                "user_message": MessageSerializer(user_msg).data,
                "assistant_message": MessageSerializer(assistant_msg).data,
                "usage": {
                    "prompt_tokens": result.prompt_tokens,
                    "completion_tokens": result.completion_tokens,
                    "total_tokens": result.prompt_tokens + result.completion_tokens,
                    "latency_ms": result.latency_ms,
                },
            },
            status=status.HTTP_201_CREATED,
        )