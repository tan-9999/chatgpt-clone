from django.urls import path
from rest_framework.routers import DefaultRouter

from .streaming import stream_message
from .views import ConversationViewSet, ModelListView

router = DefaultRouter()
router.register("conversations", ConversationViewSet, basename="conversation")

urlpatterns = [
    path("models/", ModelListView.as_view(), name="model-list"),
    path("conversations/<uuid:conversation_id>/stream/", stream_message, name="conversation-stream"),
] + router.urls