"""Agent 6: Data Analyst Node (uses Python Data Analysis MCP Server)."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.nodes.common import append_execution_trace
from agents.prompts.templates import DATA_ANALYST_PROMPT
from agents.schemas import DataInsightsOutput
from agents.state import QueryMindState
from mcp_servers.client import call_mcp_tool
from services.llm_service import get_llm


def _detect_columns(rows: list[dict[str, Any]]) -> tuple[str | None, str | None]:
    """Identify a primary label/period column and numeric value column from query rows."""
    if not rows:
        return None, None
    first = rows[0]
    label_col: str | None = None
    value_col: str | None = None
    for key, val in first.items():
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if value_col is None:
                value_col = key
        elif label_col is None:
            label_col = key
    return label_col, value_col


async def _run_mcp_analysis(
    rows: list[dict[str, Any]],
    plan: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Run controlled Pandas/NumPy MCP tools based on the shape of query results."""
    label_col, value_col = _detect_columns(rows)
    mcp_results: dict[str, Any] = {}
    tools_used: list[str] = []

    if not rows or not value_col:
        return mcp_results, tools_used

    mcp_results['summary_statistics'] = await call_mcp_tool(
        'python_data_analysis',
        'calculate_summary_statistics',
        {'rows': rows, 'value_column': value_col},
    )
    tools_used.append('python_data_analysis.calculate_summary_statistics')

    if label_col and len(rows) >= 2:
        mcp_results['top_items'] = await call_mcp_tool(
            'python_data_analysis',
            'calculate_top_n',
            {'rows': rows, 'label_column': label_col, 'value_column': value_col, 'n': 5},
        )
        tools_used.append('python_data_analysis.calculate_top_n')

        output_fmt = str(plan.get('expected_output_format', '')).lower()
        is_time_series = output_fmt == 'time_series' or any(
            kw in label_col.lower() for kw in ('month', 'year', 'quarter', 'date', 'period')
        )
        if is_time_series:
            mcp_results['time_series'] = await call_mcp_tool(
                'python_data_analysis',
                'analyze_time_series',
                {'rows': rows, 'period_column': label_col, 'value_column': value_col},
            )
            tools_used.append('python_data_analysis.analyze_time_series')

        if len(rows) >= 4:
            mcp_results['outliers'] = await call_mcp_tool(
                'python_data_analysis',
                'detect_outliers',
                {'rows': rows, 'label_column': label_col, 'value_column': value_col},
            )
            tools_used.append('python_data_analysis.detect_outliers')

    return mcp_results, tools_used


async def data_analyst_node(state: QueryMindState) -> dict[str, Any]:
    """Analyze SQL results using Python Data Analysis MCP tools and generate insights."""
    exec_result = state.get('execution_result') or {}
    rows = exec_result.get('rows') or []
    plan = state.get('analytical_plan') or {}

    if not exec_result.get('success') or not rows:
        fallback = DataInsightsOutput(
            summary=(
                f'Query did not return analytical rows. Error: {state.get("execution_error", "No matching records.")}'
            ),
            key_findings=[],
            trends=[],
            outliers=[],
            recommendations=[],
        ).model_dump()
        meta = append_execution_trace(state, 'data_analyst', 'No rows to analyze')
        return {'analytical_insights': fallback, 'execution_metadata': meta}

    mcp_stats, tools_used = await _run_mcp_analysis(rows, plan)

    llm = get_llm(temperature=0.0).with_structured_output(DataInsightsOutput)
    human_content = (
        f'User question: {state["user_question"]}\n\n'
        f'SQL executed:\n{state.get("generated_sql", "")}\n\n'
        f'Query result rows (first 50 of {len(rows)}):\n'
        f'{json.dumps(rows[:50], indent=2)}\n\n'
        f'Python Data Analysis MCP outputs:\n{json.dumps(mcp_stats, indent=2)}'
    )

    insights: DataInsightsOutput = await llm.ainvoke(
        [
            SystemMessage(content=DATA_ANALYST_PROMPT),
            HumanMessage(content=human_content),
        ]
    )

    insights_dict = insights.model_dump()
    insights_dict['mcp_statistics'] = mcp_stats

    meta = append_execution_trace(
        state,
        'data_analyst',
        f'Analyzed {len(rows)} rows using {len(tools_used)} Python MCP tools',
        mcp_tools=tools_used,
    )
    return {
        'analytical_insights': insights_dict,
        'execution_metadata': meta,
    }
