"""LangGraph StateGraph orchestration and PostgreSQL checkpointing for QueryMind."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph

from agents.nodes.data_analyst import data_analyst_node
from agents.nodes.query_planner import query_planner_node
from agents.nodes.schema_analyst import schema_analyst_node
from agents.nodes.sql_generator import sql_generator_node
from agents.nodes.sql_reviewer import sql_reviewer_node
from agents.nodes.sql_validator import sql_execution_node, sql_validation_node
from agents.nodes.visualization_agent import (
    final_response_node,
    visualization_agent_node,
)
from agents.state import QueryMindState

MAX_SQL_RETRIES = 2


def _route_after_review(state: QueryMindState) -> str:
    review = state.get('sql_review') or {}
    if review.get('approved', False):
        return 'sql_validator'
    if state.get('retry_count', 0) <= MAX_SQL_RETRIES:
        return 'sql_generator'
    return 'sql_validator'


def _route_after_validation(state: QueryMindState) -> str:
    validation = state.get('validation_result') or {}
    if validation.get('is_valid', False):
        return 'sql_executor'
    if state.get('retry_count', 0) <= MAX_SQL_RETRIES:
        return 'sql_generator'
    return 'data_analyst'


def _route_after_execution(state: QueryMindState) -> str:
    exec_result = state.get('execution_result') or {}
    if exec_result.get('success', False):
        return 'data_analyst'
    if state.get('retry_count', 0) <= MAX_SQL_RETRIES:
        return 'sql_generator'
    return 'data_analyst'


def build_querymind_graph(
    checkpointer: BaseCheckpointSaver | None = None,
):
    """Build and compile the QueryMind multi-agent StateGraph."""
    builder = StateGraph(QueryMindState)

    builder.add_node('query_planner', query_planner_node)
    builder.add_node('schema_analyst', schema_analyst_node)
    builder.add_node('sql_generator', sql_generator_node)
    builder.add_node('sql_reviewer', sql_reviewer_node)
    builder.add_node('sql_validator', sql_validation_node)
    builder.add_node('sql_executor', sql_execution_node)
    builder.add_node('data_analyst', data_analyst_node)
    builder.add_node('visualization_agent', visualization_agent_node)
    builder.add_node('final_response', final_response_node)

    builder.add_edge(START, 'query_planner')
    builder.add_edge('query_planner', 'schema_analyst')
    builder.add_edge('schema_analyst', 'sql_generator')
    builder.add_edge('sql_generator', 'sql_reviewer')

    builder.add_conditional_edges(
        'sql_reviewer',
        _route_after_review,
        {'sql_validator': 'sql_validator', 'sql_generator': 'sql_generator'},
    )
    builder.add_conditional_edges(
        'sql_validator',
        _route_after_validation,
        {
            'sql_executor': 'sql_executor',
            'sql_generator': 'sql_generator',
            'data_analyst': 'data_analyst',
        },
    )
    builder.add_conditional_edges(
        'sql_executor',
        _route_after_execution,
        {'data_analyst': 'data_analyst', 'sql_generator': 'sql_generator'},
    )

    builder.add_edge('data_analyst', 'visualization_agent')
    builder.add_edge('visualization_agent', 'final_response')
    builder.add_edge('final_response', END)

    return builder.compile(checkpointer=checkpointer)


def _initial_state(
    question: str,
    conversation_id: str,
    user_id: int | str,
) -> QueryMindState:
    return {
        'user_question': question,
        'conversation_id': str(conversation_id),
        'user_id': user_id,
        'retry_count': 0,
        'execution_error': '',
        'execution_metadata': {'trace': [], 'mcp_tools_used': []},
    }


class WindowsCompatiblePostgresSaver(PostgresSaver):
    """PostgresSaver with async methods bridged via asyncio.to_thread.

    Avoids psycopg async ProactorEventLoop conflicts on Windows while
    keeping the default ProactorEventLoop intact for MCP stdio subprocesses.
    """

    async def aget_tuple(self, config):
        return await asyncio.to_thread(self.get_tuple, config)

    async def alist(self, config, *, filter=None, before=None, limit=None):
        items = await asyncio.to_thread(
            lambda: list(self.list(config, filter=filter, before=before, limit=limit))
        )
        for item in items:
            yield item

    async def aput(self, config, checkpoint, metadata, new_versions):
        return await asyncio.to_thread(
            self.put, config, checkpoint, metadata, new_versions
        )

    async def aput_writes(self, config, writes, task_id, task_path=''):
        return await asyncio.to_thread(
            self.put_writes, config, writes, task_id, task_path
        )


async def run_analysis_workflow(
    question: str,
    conversation_id: str,
    user_id: int | str = 'anonymous',
) -> QueryMindState:
    """Execute the full multi-agent workflow with PostgreSQL checkpoint persistence."""
    db_url = os.environ.get('DATABASE_URL', '').strip()
    if not db_url:
        graph = build_querymind_graph()
        return await graph.ainvoke(_initial_state(question, conversation_id, user_id))

    with WindowsCompatiblePostgresSaver.from_conn_string(db_url) as checkpointer:
        await asyncio.to_thread(checkpointer.setup)
        graph = build_querymind_graph(checkpointer=checkpointer)
        config = {'configurable': {'thread_id': str(conversation_id)}}
        return await graph.ainvoke(
            _initial_state(question, conversation_id, user_id),
            config=config,
        )


async def stream_analysis_workflow(
    question: str,
    conversation_id: str,
    user_id: int | str = 'anonymous',
) -> AsyncIterator[dict[str, Any]]:
    """Stream node-level updates from the multi-agent workflow for SSE."""
    db_url = os.environ.get('DATABASE_URL', '').strip()
    config = {'configurable': {'thread_id': str(conversation_id)}}
    initial = _initial_state(question, conversation_id, user_id)

    if not db_url:
        graph = build_querymind_graph()
        async for update in graph.astream(initial, stream_mode='updates'):
            yield update
        return

    with WindowsCompatiblePostgresSaver.from_conn_string(db_url) as checkpointer:
        await asyncio.to_thread(checkpointer.setup)
        graph = build_querymind_graph(checkpointer=checkpointer)
        async for update in graph.astream(initial, config=config, stream_mode='updates'):
            yield update
