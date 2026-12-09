from django.contrib import admin

from apps.analytics.models import AnalysisExecution, SQLExecutionLog


@admin.register(AnalysisExecution)
class AnalysisExecutionAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'execution_status', 'execution_time', 'created_at')
    list_filter = ('execution_status', 'created_at')
    search_fields = ('question', 'user__username')


@admin.register(SQLExecutionLog)
class SQLExecutionLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'analysis_execution', 'execution_status', 'retry_count', 'created_at')
    list_filter = ('execution_status',)
