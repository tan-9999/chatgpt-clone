from django.urls import path

from .views import ConversationDocumentsView, DocumentDetailView

urlpatterns = [
    path("conversations/<uuid:conversation_id>/documents/", ConversationDocumentsView.as_view(),
         name="conversation-documents"),
    path("conversations/<uuid:conversation_id>/documents/<uuid:document_id>/", DocumentDetailView.as_view(),
         name="conversation-document"),
]