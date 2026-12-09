import uuid

from django.conf import settings
from django.db import models

from apps.conversations.models import Conversation


class AnalysisExecution(models.Model):
    """Stores a single analytical question execution and its structured outputs."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        RUNNING = 'running', 'Running'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='analyses',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='analyses',
    )
    question = models.TextField()
    generated_sql = models.TextField(blank=True, default='')
    execution_status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    result_summary = models.TextField(blank=True, default='')
    result_data = models.JSONField(default=dict, blank=True)
    execution_time = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at'], name='idx_ae_user_created'),
            models.Index(fields=['conversation', '-created_at'], name='idx_ae_conv_created'),
            models.Index(fields=['execution_status'], name='idx_ae_status'),
        ]

    def __str__(self) -> str:
        return f'{self.question[:50]} ({self.execution_status})'


class SQLExecutionLog(models.Model):
    """Audit log for SQL validation and execution attempts per AnalysisExecution."""

    class Status(models.TextChoices):
        SUCCESS = 'success', 'Success'
        REJECTED = 'rejected', 'Rejected'
        ERROR = 'error', 'Error'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis_execution = models.ForeignKey(
        AnalysisExecution,
        on_delete=models.CASCADE,
        related_name='sql_logs',
    )
    sql_query = models.TextField()
    execution_status = models.CharField(max_length=20, choices=Status.choices)
    error_message = models.TextField(blank=True, default='')
    retry_count = models.PositiveIntegerField(default=0)
    execution_time = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['analysis_execution', 'created_at'], name='idx_sqllog_ae_created'),
        ]

    def __str__(self) -> str:
        return f'SQL Log ({self.execution_status}, retry={self.retry_count})'
