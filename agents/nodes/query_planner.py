"""Agent 1: Query Planner Node."""

from __future__ import annotations

from datetime import date
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.nodes.common import append_execution_trace
from agents.prompts.templates import QUERY_PLANNER_PROMPT
from agents.schemas import AnalyticalPlan
from agents.state import QueryMindState
from services.llm_service import get_llm


async def query_planner_node(state: QueryMindState) -> dict[str, Any]:
    """Understand the user's question and produce a structured analytical plan."""
    llm = get_llm(temperature=0.0).with_structured_output(AnalyticalPlan)
    today_str = date.today().isoformat()
    prompt = (
        f'Current date: {today_str}\n'
        f'User question: {state["user_question"]}'
    )
    plan: AnalyticalPlan = await llm.ainvoke(
        [
            SystemMessage(content=QUERY_PLANNER_PROMPT),
            HumanMessage(content=prompt),
        ]
    )
    plan_dict = plan.model_dump()
    meta = append_execution_trace(
        state,
        'query_planner',
        f'Planned {plan.expected_output_format} analysis for metrics: {", ".join(plan.metrics)}',
    )
    return {
        'analytical_plan': plan_dict,
        'retry_count': state.get('retry_count', 0),
        'execution_metadata': meta,
    }
