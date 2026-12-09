from rest_framework import serializers


class DashboardStatsSerializer(serializers.Serializer):
    """Serializer for user analysis metrics and e-commerce dataset KPIs."""

    total_conversations = serializers.IntegerField()
    total_analyses = serializers.IntegerField()
    completed_analyses = serializers.IntegerField()
    failed_analyses = serializers.IntegerField()
    avg_execution_time = serializers.FloatField()
    recent_analyses = serializers.ListField(child=serializers.DictField())
    ecommerce_kpis = serializers.DictField()
