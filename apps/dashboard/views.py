from django.db.models import Avg
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import AnalysisExecution
from apps.conversations.models import Conversation
from apps.dashboard.serializers import DashboardStatsSerializer
from services.database_service import get_ecommerce_kpis


class DashboardStatsView(APIView):
    """Return user-scoped analysis statistics and high-level e-commerce KPIs."""

    permission_classes = (IsAuthenticated,)

    def get(self, request: Request) -> Response:
        user_analyses = AnalysisExecution.objects.filter(user=request.user)
        total_analyses = user_analyses.count()
        completed_analyses = user_analyses.filter(
            execution_status=AnalysisExecution.Status.COMPLETED
        ).count()
        failed_analyses = user_analyses.filter(
            execution_status=AnalysisExecution.Status.FAILED
        ).count()
        avg_time = user_analyses.aggregate(avg=Avg('execution_time'))['avg'] or 0.0

        recent = [
            {
                'id': str(item.id),
                'conversation_id': str(item.conversation_id),
                'question': item.question,
                'execution_status': item.execution_status,
                'execution_time': item.execution_time,
                'created_at': item.created_at.isoformat(),
            }
            for item in user_analyses[:10]
        ]

        payload = {
            'total_conversations': Conversation.objects.filter(user=request.user).count(),
            'total_analyses': total_analyses,
            'completed_analyses': completed_analyses,
            'failed_analyses': failed_analyses,
            'avg_execution_time': round(float(avg_time), 3),
            'recent_analyses': recent,
            'ecommerce_kpis': get_ecommerce_kpis(),
        }
        serializer = DashboardStatsSerializer(payload)
        return Response(serializer.data, status=status.HTTP_200_OK)
