"""Shared helpers for QueryMind LangGraph agent nodes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from agents.state import QueryMindState


def append_execution_trace(
    state: QueryMindState,
    node_name: str,
    detail: str,
    mcp_tools: list[str] | None = None,
) -> dict[str, Any]:
    """Return an updated execution_metadata dict with the latest node event."""
    meta = dict(state.get('execution_metadata') or {})
    trace = list(meta.get('trace') or [])
    trace.append(
        {
            'node': node_name,
            'detail': detail,
            'timestamp': datetime.now(UTC).isoformat(),
        }
    )
    meta['trace'] = trace

    if mcp_tools:
        used = list(meta.get('mcp_tools_used') or [])
        for tool in mcp_tools:
            if tool not in used:
                used.append(tool)
        meta['mcp_tools_used'] = used

    return meta
