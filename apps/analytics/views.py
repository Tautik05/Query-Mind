from django.db import connection
from django.db.utils import OperationalError
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import AnalysisExecution
from apps.analytics.serializers import (
    AnalysisExecutionSerializer,
    AnalyzeRequestSerializer,
    DatabaseStatusSerializer,
    SQLExecutionLogSerializer,
)
from apps.conversations.models import Conversation
from services.analysis_service import execute_and_persist_analysis
from services.database_service import get_analytical_schema_overview
from services.streaming_service import stream_analysis_sse


class DatabaseStatusView(APIView):
    """Verify application and Neon PostgreSQL database connectivity."""

    permission_classes = (AllowAny,)

    def get(self, request: Request) -> Response:
        db_connected = False
        detail = 'Database connection verified.'
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1;')
                cursor.fetchone()
            db_connected = True
        except OperationalError as exc:
            detail = f'Database connection failed: {exc}'

        payload = {
            'status': 'ok' if db_connected else 'degraded',
            'database_engine': connection.vendor,
            'database_connected': db_connected,
            'detail': detail,
        }
        serializer = DatabaseStatusSerializer(payload)
        http_status = (
            status.HTTP_200_OK
            if db_connected
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return Response(serializer.data, status=http_status)


class SchemaOverviewView(APIView):
    """Return the approved analytical schema metadata via the read-only role."""

    permission_classes = (IsAuthenticated,)

    def get(self, request: Request) -> Response:
        overview = get_analytical_schema_overview()
        return Response(overview, status=status.HTTP_200_OK)


class AnalyzeView(APIView):
    """Execute the multi-agent analytical workflow for a natural-language question."""

    permission_classes = (IsAuthenticated,)

    def post(self, request: Request) -> Response:
        serializer = AnalyzeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        question = serializer.validated_data['question'].strip()
        conversation_id = serializer.validated_data.get('conversation_id')

        if conversation_id and not Conversation.objects.filter(
            id=conversation_id, user=request.user
        ).exists():
            return Response(
                {'detail': 'Conversation not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        analysis = execute_and_persist_analysis(
            user=request.user,
            question=question,
            conversation_id=conversation_id,
        )
        return Response(
            AnalysisExecutionSerializer(analysis).data,
            status=status.HTTP_201_CREATED,
        )


class AnalyzeStreamView(APIView):
    """Stream real-time LangGraph agent progress via Server-Sent Events (SSE)."""

    permission_classes = (IsAuthenticated,)

    def post(self, request: Request) -> StreamingHttpResponse | Response:
        serializer = AnalyzeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        question = serializer.validated_data['question'].strip()
        conversation_id = serializer.validated_data.get('conversation_id')

        if conversation_id and not Conversation.objects.filter(
            id=conversation_id, user=request.user
        ).exists():
            return Response(
                {'detail': 'Conversation not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        response = StreamingHttpResponse(
            stream_analysis_sse(
                user=request.user,
                question=question,
                conversation_id=conversation_id,
            ),
            content_type='text/event-stream',
        )
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        return response


class AnalysisDetailView(APIView):
    """Retrieve a user-owned AnalysisExecution record."""

    permission_classes = (IsAuthenticated,)

    def get(self, request: Request, analysis_id: str) -> Response:
        analysis = get_object_or_404(
            AnalysisExecution,
            id=analysis_id,
            user=request.user,
        )
        return Response(
            AnalysisExecutionSerializer(analysis).data,
            status=status.HTTP_200_OK,
        )


class AnalysisTraceView(APIView):
    """Retrieve the agent execution trace and MCP tool usage for an analysis."""

    permission_classes = (IsAuthenticated,)

    def get(self, request: Request, analysis_id: str) -> Response:
        analysis = get_object_or_404(
            AnalysisExecution,
            id=analysis_id,
            user=request.user,
        )
        metadata = (analysis.result_data or {}).get('execution_metadata', {})
        return Response(
            {
                'id': str(analysis.id),
                'question': analysis.question,
                'execution_status': analysis.execution_status,
                'execution_time': analysis.execution_time,
                'trace': metadata.get('trace', []),
                'mcp_tools_used': metadata.get('mcp_tools_used', []),
            },
            status=status.HTTP_200_OK,
        )


class AnalysisSQLView(APIView):
    """Retrieve generated SQL, review/validation metadata, and SQL logs."""

    permission_classes = (IsAuthenticated,)

    def get(self, request: Request, analysis_id: str) -> Response:
        analysis = get_object_or_404(
            AnalysisExecution.objects.prefetch_related('sql_logs'),
            id=analysis_id,
            user=request.user,
        )
        result_data = analysis.result_data or {}
        logs = SQLExecutionLogSerializer(analysis.sql_logs.all(), many=True).data
        return Response(
            {
                'id': str(analysis.id),
                'question': analysis.question,
                'generated_sql': analysis.generated_sql,
                'sql_explanation': result_data.get('sql_explanation', ''),
                'sql_review': result_data.get('sql_review', {}),
                'validation_result': result_data.get('validation_result', {}),
                'sql_logs': logs,
            },
            status=status.HTTP_200_OK,
        )
