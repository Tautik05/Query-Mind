"""Agent 7: Visualization Agent and Final Response Nodes."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.nodes.common import append_execution_trace
from agents.prompts.templates import VISUALIZATION_PROMPT
from agents.schemas import ChartConfiguration
from agents.state import QueryMindState
from services.llm_service import get_llm


async def visualization_agent_node(state: QueryMindState) -> dict[str, Any]:
    """Generate a Pydantic-validated Chart.js configuration from query results."""
    exec_result = state.get('execution_result') or {}
    rows = exec_result.get('rows') or []

    if not exec_result.get('success') or len(rows) < 2:
        disabled = ChartConfiguration(
            should_render=False,
            title='No Chart Required',
            labels=[],
            datasets=[],
        ).model_dump()
        meta = append_execution_trace(
            state,
            'visualization_agent',
            'Skipped chart (fewer than 2 data rows)',
        )
        return {'chart_configuration': disabled, 'execution_metadata': meta}

    llm = get_llm(temperature=0.0).with_structured_output(ChartConfiguration)
    human_content = (
        f'User question: {state["user_question"]}\n\n'
        f'Analytical plan:\n{json.dumps(state.get("analytical_plan", {}), indent=2)}\n\n'
        f'Columns: {json.dumps(exec_result.get("columns", []))}\n'
        f'Rows (first 30):\n{json.dumps(rows[:30], indent=2)}'
    )

    chart_cfg: ChartConfiguration = await llm.ainvoke(
        [
            SystemMessage(content=VISUALIZATION_PROMPT),
            HumanMessage(content=human_content),
        ]
    )

    meta = append_execution_trace(
        state,
        'visualization_agent',
        (
            f'Generated {chart_cfg.chart_type} chart configuration'
            if chart_cfg.should_render
            else 'Determined no chart is needed'
        ),
    )
    return {
        'chart_configuration': chart_cfg.model_dump(),
        'execution_metadata': meta,
    }


async def final_response_node(state: QueryMindState) -> dict[str, Any]:
    """Assemble the final structured natural-language answer."""
    insights = state.get('analytical_insights') or {}
    summary = insights.get('summary', '').strip()
    findings = insights.get('key_findings') or []
    trends = insights.get('trends') or []
    outliers = insights.get('outliers') or []

    parts: list[str] = []
    if summary:
        parts.append(summary)
    if findings:
        parts.append('Key Findings:\n' + '\n'.join(f'- {item}' for item in findings))
    if trends:
        parts.append('Trends:\n' + '\n'.join(f'- {item}' for item in trends))
    if outliers:
        parts.append('Notable Outliers:\n' + '\n'.join(f'- {item}' for item in outliers))

    final_answer = '\n\n'.join(parts) if parts else 'Analysis completed.'
    meta = append_execution_trace(state, 'final_response', 'Final response assembled')
    return {
        'final_answer': final_answer,
        'execution_metadata': meta,
    }
