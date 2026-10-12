from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import ConversationViewSet, ModelListView

router = DefaultRouter()
router.register("conversations", ConversationViewSet, basename="conversation")

urlpatterns = [path("models/", ModelListView.as_view(), name="model-list")] + router.urls