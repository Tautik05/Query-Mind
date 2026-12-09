"""Service layer connecting Django persistence to the LangGraph workflow."""

from __future__ import annotations

import asyncio
import time
from typing import Any
from uuid import UUID

from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction

from agents.graph import run_analysis_workflow
from agents.state import QueryMindState
from apps.analytics.models import AnalysisExecution, SQLExecutionLog
from apps.conversations.models import Conversation, Message


def get_or_create_conversation(
    user: AbstractBaseUser,
    conversation_id: str | UUID | None = None,
    title: str = '',
) -> Conversation:
    """Fetch a user-owned Conversation or create a new one."""
    if conversation_id:
        return Conversation.objects.get(id=conversation_id, user=user)
    clean_title = (title or 'New Analysis').strip()[:255]
    return Conversation.objects.create(user=user, title=clean_title)


@transaction.atomic
def create_running_analysis(
    user: AbstractBaseUser,
    conversation: Conversation,
    question: str,
) -> AnalysisExecution:
    """Persist the user message and create a running AnalysisExecution record."""
    Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content=question,
    )
    if conversation.title == 'New Analysis' and question.strip():
        conversation.title = question.strip()[:120]
        conversation.save(update_fields=['title', 'updated_at'])
    else:
        conversation.save(update_fields=['updated_at'])

    return AnalysisExecution.objects.create(
        conversation=conversation,
        user=user,
        question=question,
        execution_status=AnalysisExecution.Status.RUNNING,
    )


@transaction.atomic
def finalize_analysis_execution(
    analysis: AnalysisExecution,
    state: QueryMindState | dict[str, Any],
    elapsed_seconds: float,
) -> AnalysisExecution:
    """Persist workflow outputs, assistant message, and SQL execution log."""
    exec_result = state.get('execution_result') or {}
    validation_result = state.get('validation_result') or {}
    generated_sql = state.get('generated_sql', '') or ''
    final_answer = state.get('final_answer', '') or 'Analysis completed.'
    execution_error = state.get('execution_error', '') or ''
    retry_count = int(state.get('retry_count', 0) or 0)

    succeeded = bool(exec_result.get('success', False))
    analysis.generated_sql = generated_sql
    analysis.execution_status = (
        AnalysisExecution.Status.COMPLETED
        if succeeded
        else AnalysisExecution.Status.FAILED
    )
    analysis.result_summary = final_answer
    analysis.execution_time = round(elapsed_seconds, 3)
    analysis.result_data = {
        'analytical_plan': state.get('analytical_plan', {}),
        'sql_explanation': state.get('sql_explanation', ''),
        'sql_review': state.get('sql_review', {}),
        'validation_result': validation_result,
        'columns': exec_result.get('columns', []),
        'rows': exec_result.get('rows', []),
        'row_count': exec_result.get('row_count', 0),
        'analytical_insights': state.get('analytical_insights', {}),
        'chart_configuration': state.get('chart_configuration'),
        'execution_metadata': state.get('execution_metadata', {}),
        'execution_error': execution_error,
    }
    analysis.save()

    Message.objects.create(
        conversation=analysis.conversation,
        role=Message.Role.ASSISTANT,
        content=final_answer,
    )

    if generated_sql:
        if succeeded:
            log_status = SQLExecutionLog.Status.SUCCESS
        elif validation_result and not validation_result.get('is_valid', True):
            log_status = SQLExecutionLog.Status.REJECTED
        else:
            log_status = SQLExecutionLog.Status.ERROR

        SQLExecutionLog.objects.create(
            analysis_execution=analysis,
            sql_query=generated_sql,
            execution_status=log_status,
            error_message=execution_error,
            retry_count=retry_count,
            execution_time=round(elapsed_seconds, 3),
        )

    return analysis


def execute_and_persist_analysis(
    user: AbstractBaseUser,
    question: str,
    conversation_id: str | UUID | None = None,
) -> AnalysisExecution:
    """Run the LangGraph workflow for a question and persist all records."""
    conversation = get_or_create_conversation(
        user=user,
        conversation_id=conversation_id,
        title=question[:120],
    )
    analysis = create_running_analysis(user=user, conversation=conversation, question=question)

    started = time.perf_counter()
    try:
        state = asyncio.run(
            run_analysis_workflow(
                question=question,
                conversation_id=str(conversation.id),
                user_id=user.pk,
            )
        )
        elapsed = time.perf_counter() - started
        return finalize_analysis_execution(analysis, state, elapsed)
    except Exception as exc:  # noqa: BLE001
        elapsed = time.perf_counter() - started
        error_state: dict[str, Any] = {
            'execution_result': {'success': False, 'columns': [], 'rows': [], 'row_count': 0},
            'execution_error': str(exc),
            'final_answer': f'Analysis failed: {exc}',
        }
        return finalize_analysis_execution(analysis, error_state, elapsed)
