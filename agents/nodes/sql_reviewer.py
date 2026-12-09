"""Agent 4: SQL Review Node."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.nodes.common import append_execution_trace
from agents.prompts.templates import SQL_REVIEWER_PROMPT
from agents.schemas import SQLReviewOutput
from agents.state import QueryMindState
from services.llm_service import get_llm


async def sql_reviewer_node(state: QueryMindState) -> dict[str, Any]:
    """Review generated SQL for correctness, joins, double-counting, and filters."""
    llm = get_llm(temperature=0.0).with_structured_output(SQLReviewOutput)
    schema_info = state.get('schema_information') or {}

    human_content = (
        f'User question: {state["user_question"]}\n\n'
        f'Analytical plan:\n{json.dumps(state.get("analytical_plan", {}), indent=2)}\n\n'
        f'Inspected schema:\n{json.dumps(schema_info.get("selected_context", {}), indent=2)}\n\n'
        f'Generated SQL:\n{state.get("generated_sql", "")}\n\n'
        f'SQL explanation:\n{state.get("sql_explanation", "")}'
    )

    review: SQLReviewOutput = await llm.ainvoke(
        [
            SystemMessage(content=SQL_REVIEWER_PROMPT),
            HumanMessage(content=human_content),
        ]
    )

    review_dict = review.model_dump()
    retry_count = state.get('retry_count', 0)
    if not review.approved:
        retry_count += 1

    status_label = 'approved' if review.approved else f'rejected ({"; ".join(review.issues)})'
    meta = append_execution_trace(state, 'sql_reviewer', f'SQL review {status_label}')
    return {
        'sql_review': review_dict,
        'retry_count': retry_count,
        'execution_metadata': meta,
    }
