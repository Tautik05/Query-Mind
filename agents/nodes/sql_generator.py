"""Agent 3: SQL Generation Node."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.nodes.common import append_execution_trace
from agents.prompts.templates import SQL_GENERATOR_PROMPT
from agents.schemas import GeneratedSQLOutput
from agents.state import QueryMindState
from services.llm_service import get_llm


async def sql_generator_node(state: QueryMindState) -> dict[str, Any]:
    """Generate PostgreSQL SELECT SQL from the analytical plan and inspected schema."""
    llm = get_llm(temperature=0.0).with_structured_output(GeneratedSQLOutput)

    schema_info = state.get('schema_information') or {}
    selected_context = schema_info.get('selected_context', {})
    overview = schema_info.get('database_overview', {})

    feedback_parts: list[str] = []
    sql_review = state.get('sql_review') or {}
    if sql_review and not sql_review.get('approved', True):
        feedback_parts.append(
            f'Previous SQL Review Feedback:\n{json.dumps(sql_review, indent=2)}'
        )
    if state.get('execution_error'):
        feedback_parts.append(f'Previous Validation/Execution Error:\n{state["execution_error"]}')
    if state.get('generated_sql') and feedback_parts:
        feedback_parts.append(f'Previous SQL Attempt:\n{state["generated_sql"]}')

    feedback_block = '\n\n'.join(feedback_parts) if feedback_parts else 'None (initial attempt).'

    human_content = (
        f'User question: {state["user_question"]}\n\n'
        f'Analytical plan:\n{json.dumps(state.get("analytical_plan", {}), indent=2)}\n\n'
        f'Selected schema context:\n{json.dumps(selected_context, indent=2)}\n\n'
        f'Full schema overview:\n{json.dumps(overview.get("schemas", []), indent=2)}\n\n'
        f'Relationships:\n{json.dumps(overview.get("relationships", []), indent=2)}\n\n'
        f'Correction context:\n{feedback_block}'
    )

    result: GeneratedSQLOutput = await llm.ainvoke(
        [
            SystemMessage(content=SQL_GENERATOR_PROMPT),
            HumanMessage(content=human_content),
        ]
    )

    meta = append_execution_trace(
        state,
        'sql_generator',
        f'Generated SQL (attempt {state.get("retry_count", 0) + 1})',
    )
    return {
        'generated_sql': result.sql.strip(),
        'sql_explanation': result.explanation,
        'execution_error': '',
        'execution_metadata': meta,
    }
