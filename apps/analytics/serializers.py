from rest_framework import serializers

from apps.analytics.models import AnalysisExecution, SQLExecutionLog


class DatabaseStatusSerializer(serializers.Serializer):
    """Serializer for database connectivity and application health status."""

    status = serializers.CharField()
    database_engine = serializers.CharField()
    database_connected = serializers.BooleanField()
    detail = serializers.CharField(allow_blank=True, required=False)


class AnalyzeRequestSerializer(serializers.Serializer):
    """Validate incoming natural-language analytical question payload."""

    question = serializers.CharField(min_length=3, max_length=2000)
    conversation_id = serializers.UUIDField(required=False, allow_null=True)


class SQLExecutionLogSerializer(serializers.ModelSerializer):
    """Serializer for SQL execution audit logs."""

    class Meta:
        model = SQLExecutionLog
        fields = (
            'id',
            'sql_query',
            'execution_status',
            'error_message',
            'retry_count',
            'execution_time',
            'created_at',
        )
        read_only_fields = fields


class AnalysisExecutionSerializer(serializers.ModelSerializer):
    """Serializer for complete AnalysisExecution results."""

    conversation_id = serializers.UUIDField(source='conversation.id', read_only=True)

    class Meta:
        model = AnalysisExecution
        fields = (
            'id',
            'conversation_id',
            'question',
            'generated_sql',
            'execution_status',
            'result_summary',
            'result_data',
            'execution_time',
            'created_at',
        )
        read_only_fields = fields
