import os

import pytest

from mcp_servers.client import call_mcp_tool, create_langchain_mcp_client
from services.sql_safety import validate_readonly_sql


def test_sql_safety_allows_valid_select_and_cte() -> None:
    res = validate_readonly_sql(
        'WITH monthly AS (SELECT order_date, total_amount FROM orders) '
        'SELECT order_date, SUM(total_amount) AS rev FROM monthly GROUP BY order_date'
    )
    assert res.is_valid is True
    assert 'LIMIT 200' in res.normalized_sql.upper()


@pytest.mark.parametrize(
    'bad_sql',
    [
        '',
        'INSERT INTO categories (category_name) VALUES (\'X\')',
        'UPDATE orders SET total_amount = 0',
        'DELETE FROM orders WHERE order_id = 1',
        'DROP TABLE orders',
        'ALTER TABLE orders ADD COLUMN x INT',
        'SELECT * FROM orders; DROP TABLE orders;',
        'SELECT * FROM public.auth_user',
        'SELECT * FROM pg_catalog.pg_tables',
        'SELECT pg_sleep(5) FROM orders',
        'SELECT pg_read_file(\'/etc/passwd\') FROM orders',
    ],
)
def test_sql_safety_rejects_unsafe_queries(bad_sql: str) -> None:
    res = validate_readonly_sql(bad_sql)
    assert res.is_valid is False
    assert res.error


@pytest.mark.asyncio
async def test_postgres_mcp_server_tools_over_stdio() -> None:
    if not os.environ.get('ANALYTICS_DATABASE_URL'):
        pytest.skip('ANALYTICS_DATABASE_URL is not configured.')

    tables_res = await call_mcp_tool('postgres_analytics', 'list_tables')
    table_names = {t['table_name'] for t in tables_res['tables']}
    assert table_names == {'categories', 'customers', 'order_items', 'orders', 'products'}

    schema_res = await call_mcp_tool(
        'postgres_analytics', 'get_table_schema', {'table_name': 'orders'}
    )
    assert schema_res['primary_keys'] == ['order_id']
    col_names = {c['name'] for c in schema_res['columns']}
    assert {'order_id', 'customer_id', 'order_date', 'total_amount'}.issubset(col_names)

    rel_res = await call_mcp_tool('postgres_analytics', 'get_table_relationships')
    assert len(rel_res['relationships']) >= 4

    sample_res = await call_mcp_tool(
        'postgres_analytics', 'get_sample_rows', {'table_name': 'products', 'limit': 3}
    )
    assert sample_res['row_count'] == 3

    overview_res = await call_mcp_tool('postgres_analytics', 'get_database_overview')
    assert len(overview_res['schemas']) == 5

    exec_ok = await call_mcp_tool(
        'postgres_analytics',
        'execute_readonly_query',
        {'sql_query': 'SELECT COUNT(*) AS cnt FROM orders'},
    )
    assert exec_ok['success'] is True
    assert exec_ok['rows'][0]['cnt'] == 3000

    exec_blocked = await call_mcp_tool(
        'postgres_analytics',
        'execute_readonly_query',
        {'sql_query': 'DELETE FROM orders WHERE order_id = 1'},
    )
    assert exec_blocked['success'] is False
    assert 'SELECT' in exec_blocked['error']


@pytest.mark.asyncio
async def test_data_analysis_mcp_server_tools_over_stdio() -> None:
    sample_series = [
        {'month': '2025-01', 'revenue': 100.0, 'category': 'Electronics'},
        {'month': '2025-02', 'revenue': 120.0, 'category': 'Electronics'},
        {'month': '2025-03', 'revenue': 110.0, 'category': 'Apparel'},
        {'month': '2025-04', 'revenue': 350.0, 'category': 'Electronics'},
    ]

    summary = await call_mcp_tool(
        'python_data_analysis',
        'calculate_summary_statistics',
        {'rows': sample_series, 'value_column': 'revenue'},
    )
    assert summary['count'] == 4
    assert summary['sum'] == 680.0

    pct = await call_mcp_tool(
        'python_data_analysis',
        'calculate_percentage_change',
        {'previous_value': 100.0, 'current_value': 125.0},
    )
    assert pct['percentage_change'] == 25.0

    growth = await call_mcp_tool(
        'python_data_analysis',
        'calculate_growth_rate',
        {'rows': sample_series, 'period_column': 'month', 'value_column': 'revenue'},
    )
    assert growth['overall_growth_pct'] == 250.0

    top_n = await call_mcp_tool(
        'python_data_analysis',
        'calculate_top_n',
        {'rows': sample_series, 'label_column': 'month', 'value_column': 'revenue', 'n': 2},
    )
    assert top_n['items'][0]['label'] == '2025-04'

    ma = await call_mcp_tool(
        'python_data_analysis',
        'calculate_moving_average',
        {'rows': sample_series, 'period_column': 'month', 'value_column': 'revenue', 'window': 2},
    )
    assert len(ma['series']) == 4

    outliers = await call_mcp_tool(
        'python_data_analysis',
        'detect_outliers',
        {'rows': sample_series, 'label_column': 'month', 'value_column': 'revenue', 'z_threshold': 1.4},
    )
    assert any(o['label'] == '2025-04' for o in outliers['outliers'])

    groups = await call_mcp_tool(
        'python_data_analysis',
        'compare_groups',
        {'rows': sample_series, 'group_column': 'category', 'value_column': 'revenue'},
    )
    assert groups['groups'][0]['group'] == 'Electronics'

    ts = await call_mcp_tool(
        'python_data_analysis',
        'analyze_time_series',
        {'rows': sample_series, 'period_column': 'month', 'value_column': 'revenue'},
    )
    assert ts['trend'] == 'upward'
    assert ts['peak_period']['period'] == '2025-04'


@pytest.mark.asyncio
async def test_langchain_mcp_adapters_load_all_tools() -> None:
    client = create_langchain_mcp_client()
    tools = await client.get_tools()
    tool_names = {tool.name for tool in tools}
    assert len(tool_names) == 14
    assert 'execute_readonly_query' in tool_names
    assert 'calculate_summary_statistics' in tool_names
