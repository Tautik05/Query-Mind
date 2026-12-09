"""Typed shared state for the QueryMind LangGraph workflow."""

from __future__ import annotations

from typing import Any, TypedDict


class QueryMindState(TypedDict, total=False):
    """Shared state passed across all nodes in the QueryMind StateGraph."""

    user_question: str
    conversation_id: str
    user_id: int | str
    analytical_plan: dict[str, Any]
    schema_information: dict[str, Any]
    generated_sql: str
    sql_explanation: str
    sql_review: dict[str, Any]
    validation_result: dict[str, Any]
    execution_result: dict[str, Any]
    execution_error: str
    retry_count: int
    analytical_insights: dict[str, Any]
    chart_configuration: dict[str, Any] | None
    final_answer: str
    execution_metadata: dict[str, Any]
