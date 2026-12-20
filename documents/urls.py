
from django.urls import path

from .views import (
    DocumentListCreateView,
    DocumentDetailView,
    DocumentProcessView,
    DocumentChunkView,
    DocumentSearchView,
    DocumentEmbeddingView,
)


urlpatterns = [
    path('', DocumentListCreateView.as_view(), name='document-list-create'),
    path('<int:pk>/', DocumentDetailView.as_view(), name='document-detail'),
    path('<int:pk>/process/', DocumentProcessView.as_view(), name='document-process'),
    path('<int:pk>/chunks/', DocumentChunkView.as_view(), name='document-chunks'),
    path('<int:pk>/search/', DocumentSearchView.as_view(), name='document-search'),
    path('<int:pk>/embeddings/', DocumentEmbeddingView.as_view(), name='document-embeddings'),
]
