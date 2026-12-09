"""MCP client helpers for connecting to QueryMind's stdio MCP servers."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE_DIR = Path(__file__).resolve().parent.parent
POSTGRES_SERVER_PATH = BASE_DIR / 'mcp_servers' / 'postgres_server.py'
DATA_ANALYSIS_SERVER_PATH = BASE_DIR / 'mcp_servers' / 'data_analysis_server.py'


def get_mcp_server_configs() -> dict[str, dict[str, Any]]:
    """Return MultiServerMCPClient stdio configuration for both QueryMind MCP servers."""
    env = dict(os.environ)
    return {
        'postgres_analytics': {
            'command': sys.executable,
            'args': [str(POSTGRES_SERVER_PATH)],
            'transport': 'stdio',
            'env': env,
        },
        'python_data_analysis': {
            'command': sys.executable,
            'args': [str(DATA_ANALYSIS_SERVER_PATH)],
            'transport': 'stdio',
            'env': env,
        },
    }


def create_langchain_mcp_client() -> MultiServerMCPClient:
    """Create a MultiServerMCPClient configured for both QueryMind MCP servers."""
    return MultiServerMCPClient(get_mcp_server_configs())


async def call_mcp_tool(
    server_name: str,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Invoke a single tool on a named MCP server over stdio and parse its JSON result."""
    configs = get_mcp_server_configs()
    if server_name not in configs:
        raise ValueError(f'Unknown MCP server `{server_name}`.')

    cfg = configs[server_name]
    params = StdioServerParameters(
        command=cfg['command'],
        args=cfg['args'],
        env=cfg['env'],
    )

    async with (
        stdio_client(params) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        result = await session.call_tool(tool_name, arguments or {})
        if not result.content:
            return {}
        text_payload = ''.join(
            block.text for block in result.content if hasattr(block, 'text')
        )
        try:
            parsed = json.loads(text_payload)
            return parsed if isinstance(parsed, dict) else {'result': parsed}
        except json.JSONDecodeError:
            return {'raw': text_payload}
