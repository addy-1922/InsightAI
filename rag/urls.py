from django.urls import path
from .views import AskDocumentQuestionView, ConversationListView, ConversationDetailView

urlpatterns = [
    path("documents/<int:document_id>/ask/", AskDocumentQuestionView.as_view(), name="rag-ask"),
    path("conversations/", ConversationListView.as_view(), name="conversation-list"),
    path("conversations/<int:pk>/", ConversationDetailView.as_view(), name="conversation-detail"),
]
