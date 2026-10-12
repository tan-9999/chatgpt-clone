from django.db.models import Count
from rest_framework import generics, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination

from .models import ModelConfig
from .serializers import ConversationSerializer, MessageSerializer, ModelConfigSerializer
from .models import Conversation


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
            .order_by("-updated_at")  # explicit: Meta.ordering is ignored on aggregate queries
        )

    def perform_create(self, serializer):
        model = serializer.validated_data.get("model") or ModelConfig.get_default()
        serializer.save(user=self.request.user, model=model)

    @action(detail=True, methods=["get"], pagination_class=MessagePagination)
    def messages(self, request, pk=None):
        conversation = self.get_object()  # 404 if it isn't yours
        page = self.paginate_queryset(conversation.messages.order_by("created_at", "id"))
        serializer = MessageSerializer(page, many=True)
        return self.get_paginated_response(serializer.data)