from django.urls import path

from .views import DashboardStatsView, DocumentAnalysisView, DocumentComparisonView

urlpatterns = [
    path("dashboard/", DashboardStatsView.as_view(), name="ml-dashboard"),
    path("documents/<int:document_id>/analyze/", DocumentAnalysisView.as_view(), name="document-analysis"),
    path("documents/compare/", DocumentComparisonView.as_view(), name="document-compare"),
]
