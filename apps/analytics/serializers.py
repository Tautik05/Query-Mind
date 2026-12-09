from rest_framework import serializers


class DatabaseStatusSerializer(serializers.Serializer):
    """Serializer for database connectivity and application health status."""

    status = serializers.CharField()
    database_engine = serializers.CharField()
    database_connected = serializers.BooleanField()
    detail = serializers.CharField(allow_blank=True, required=False)
