from django.urls import path

from apps.analytics.views import (
    AnalysisDetailView,
    AnalysisSQLView,
    AnalysisTraceView,
    AnalyzeStreamView,
    AnalyzeView,
    DatabaseStatusView,
    SchemaOverviewView,
)

urlpatterns = [
    path('database/status/', DatabaseStatusView.as_view(), name='database-status'),
    path('schema/', SchemaOverviewView.as_view(), name='schema-overview'),
    path('analyze/', AnalyzeView.as_view(), name='analyze'),
    path('analyze/stream/', AnalyzeStreamView.as_view(), name='analyze-stream'),
    path('analysis/<uuid:analysis_id>/', AnalysisDetailView.as_view(), name='analysis-detail'),
    path(
        'analysis/<uuid:analysis_id>/trace/',
        AnalysisTraceView.as_view(),
        name='analysis-trace',
    ),
    path(
        'analysis/<uuid:analysis_id>/sql/',
        AnalysisSQLView.as_view(),
        name='analysis-sql',
    ),
]
