"""Agent 5: Deterministic SQL Validation and MCP Execution Nodes."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import append_execution_trace
from agents.state import QueryMindState
from mcp_servers.client import call_mcp_tool
from services.sql_safety import validate_readonly_sql


async def sql_validation_node(state: QueryMindState) -> dict[str, Any]:
    """Deterministically validate generated SQL using SQLGlot AST inspection."""
    sql_query = state.get('generated_sql', '')
    validation = validate_readonly_sql(sql_query)

    retry_count = state.get('retry_count', 0)
    execution_error = ''
    if not validation.is_valid:
        retry_count += 1
        execution_error = f'SQL safety validation failed: {validation.error}'

    validation_dict = {
        'is_valid': validation.is_valid,
        'normalized_sql': validation.normalized_sql,
        'error': validation.error,
    }
    meta = append_execution_trace(
        state,
        'sql_validator',
        'SQL passed AST validation' if validation.is_valid else execution_error,
    )
    return {
        'validation_result': validation_dict,
        'generated_sql': validation.normalized_sql or sql_query,
        'execution_error': execution_error,
        'retry_count': retry_count,
        'execution_metadata': meta,
    }


async def sql_execution_node(state: QueryMindState) -> dict[str, Any]:
    """Execute validated SQL safely via the PostgreSQL Analytics MCP Server."""
    sql_to_run = (state.get('validation_result') or {}).get('normalized_sql') or state.get(
        'generated_sql', ''
    )
    result = await call_mcp_tool(
        'postgres_analytics',
        'execute_readonly_query',
        {'sql_query': sql_to_run},
    )

    retry_count = state.get('retry_count', 0)
    execution_error = ''
    if not result.get('success'):
        retry_count += 1
        execution_error = result.get('error', 'Unknown SQL execution error.')

    meta = append_execution_trace(
        state,
        'sql_executor',
        (
            f'Executed query successfully ({result.get("row_count", 0)} rows)'
            if result.get('success')
            else f'Execution failed: {execution_error}'
        ),
        mcp_tools=['postgres_analytics.execute_readonly_query'],
    )
    return {
        'execution_result': result,
        'execution_error': execution_error,
        'retry_count': retry_count,
        'execution_metadata': meta,
    }
