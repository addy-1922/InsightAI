from django.urls import path

from .views import (
    AskDocumentQuestionView,
    ConversationDetailView,
    ConversationListView,
    LLMStatusView,
)

urlpatterns = [
    path("status/", LLMStatusView.as_view(), name="rag-status"),
    path("documents/<int:document_id>/ask/", AskDocumentQuestionView.as_view(), name="rag-ask"),
    path("conversations/", ConversationListView.as_view(), name="conversation-list"),
    path("conversations/<int:pk>/", ConversationDetailView.as_view(), name="conversation-detail"),
]
