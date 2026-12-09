"""Server-Sent Events (SSE) streaming service for LangGraph agent progress."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
import time
from collections.abc import Iterator
from typing import Any
from uuid import UUID

from django.contrib.auth.models import AbstractBaseUser

from agents.graph import stream_analysis_workflow
from services.analysis_service import (
    create_running_analysis,
    finalize_analysis_execution,
    get_or_create_conversation,
)

NODE_PROGRESS_MESSAGES: dict[str, str] = {
    'query_planner': 'Query planning completed.',
    'schema_analyst': 'Schema analysis completed.',
    'sql_generator': 'SQL generated.',
    'sql_reviewer': 'SQL review completed.',
    'sql_validator': 'SQL validation completed.',
    'sql_executor': 'Query execution completed.',
    'data_analyst': 'Data analysis completed.',
    'visualization_agent': 'Visualization generated.',
    'final_response': 'Final response ready.',
}


def _format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, default=str)
    return f'event: {event}\ndata: {payload}\n\n'


def stream_analysis_sse(
    user: AbstractBaseUser,
    question: str,
    conversation_id: str | UUID | None = None,
) -> Iterator[str]:
    """Yield SSE events as the LangGraph multi-agent workflow executes."""
    conversation = get_or_create_conversation(
        user=user,
        conversation_id=conversation_id,
        title=question[:120],
    )
    analysis = create_running_analysis(user=user, conversation=conversation, question=question)

    yield _format_sse(
        'progress',
        {
            'node': 'start',
            'message': 'Query planning started.',
            'conversation_id': str(conversation.id),
            'analysis_id': str(analysis.id),
        },
    )

    event_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
    started = time.perf_counter()

    def _worker() -> None:
        merged_state: dict[str, Any] = {}

        async def _consume() -> None:
            async for update in stream_analysis_workflow(
                question=question,
                conversation_id=str(conversation.id),
                user_id=user.pk,
            ):
                for node_name, node_payload in update.items():
                    if isinstance(node_payload, dict):
                        merged_state.update(node_payload)
                    event_queue.put(
                        (
                            'progress',
                            {
                                'node': node_name,
                                'message': NODE_PROGRESS_MESSAGES.get(
                                    node_name, f'{node_name} completed.'
                                ),
                                'conversation_id': str(conversation.id),
                                'analysis_id': str(analysis.id),
                            },
                        )
                    )

        try:
            asyncio.run(_consume())
            event_queue.put(('__finished__', merged_state))
        except Exception as exc:  # noqa: BLE001
            event_queue.put(('__error__', str(exc)))

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()

    while True:
        event_type, payload = event_queue.get()
        if event_type == '__finished__':
            elapsed = time.perf_counter() - started
            finalized = finalize_analysis_execution(analysis, payload, elapsed)
            yield _format_sse(
                'completed',
                {
                    'analysis_id': str(finalized.id),
                    'conversation_id': str(conversation.id),
                    'execution_status': finalized.execution_status,
                    'execution_time': finalized.execution_time,
                },
            )
            break
        if event_type == '__error__':
            elapsed = time.perf_counter() - started
            error_state: dict[str, Any] = {
                'execution_result': {'success': False, 'columns': [], 'rows': [], 'row_count': 0},
                'execution_error': payload,
                'final_answer': f'Analysis failed: {payload}',
            }
            finalize_analysis_execution(analysis, error_state, elapsed)
            yield _format_sse(
                'error',
                {
                    'analysis_id': str(analysis.id),
                    'conversation_id': str(conversation.id),
                    'error': payload,
                },
            )
            break
        yield _format_sse(event_type, payload)
