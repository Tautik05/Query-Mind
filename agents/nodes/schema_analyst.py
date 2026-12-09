"""Agent 2: Schema Analyst Node (uses PostgreSQL Analytics MCP Server)."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.nodes.common import append_execution_trace
from agents.prompts.templates import SCHEMA_ANALYST_PROMPT
from agents.schemas import SchemaContext
from agents.state import QueryMindState
from mcp_servers.client import call_mcp_tool
from services.llm_service import get_llm


async def schema_analyst_node(state: QueryMindState) -> dict[str, Any]:
    """Inspect live database schema via MCP tools and select relevant tables/columns."""
    overview = await call_mcp_tool('postgres_analytics', 'get_database_overview')
    sample_orders = await call_mcp_tool(
        'postgres_analytics',
        'get_sample_rows',
        {'table_name': 'orders', 'limit': 3},
    )
    sample_products = await call_mcp_tool(
        'postgres_analytics',
        'get_sample_rows',
        {'table_name': 'products', 'limit': 3},
    )

    llm = get_llm(temperature=0.0).with_structured_output(SchemaContext)
    human_content = (
        f'User question: {state["user_question"]}\n\n'
        f'Analytical plan:\n{json.dumps(state.get("analytical_plan", {}), indent=2)}\n\n'
        f'Database overview (from MCP):\n{json.dumps(overview, indent=2)}\n\n'
        f'Sample orders rows:\n{json.dumps(sample_orders.get("rows", []), indent=2)}\n\n'
        f'Sample products rows:\n{json.dumps(sample_products.get("rows", []), indent=2)}'
    )
    context: SchemaContext = await llm.ainvoke(
        [
            SystemMessage(content=SCHEMA_ANALYST_PROMPT),
            HumanMessage(content=human_content),
        ]
    )

    schema_info = {
        'selected_context': context.model_dump(),
        'database_overview': overview,
    }
    meta = append_execution_trace(
        state,
        'schema_analyst',
        f'Selected tables: {", ".join(context.relevant_tables)}',
        mcp_tools=['postgres_analytics.get_database_overview', 'postgres_analytics.get_sample_rows'],
    )
    return {
        'schema_information': schema_info,
        'execution_metadata': meta,
    }
