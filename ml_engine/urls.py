from django.urls import path
from .views import DocumentAnalysisView, DocumentComparisonView

urlpatterns = [
    path("documents/<int:document_id>/analyze/", DocumentAnalysisView.as_view(), name="document-analysis"),
    path("documents/compare/", DocumentComparisonView.as_view(), name="document-compare"),
]
