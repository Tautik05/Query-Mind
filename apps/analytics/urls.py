from django.urls import path

from apps.analytics.views import DatabaseStatusView

urlpatterns = [
    path('database/status/', DatabaseStatusView.as_view(), name='database-status'),
]
