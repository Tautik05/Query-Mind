from django.db import connection
from django.db.utils import OperationalError
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.serializers import DatabaseStatusSerializer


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
