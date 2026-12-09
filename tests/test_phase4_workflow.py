import os
import uuid

import pytest

from agents.graph import (
    _route_after_execution,
    _route_after_review,
    _route_after_validation,
    run_analysis_workflow,
)


def test_conditional_routing_respects_retry_limit() -> None:
    assert _route_after_review({'sql_review': {'approved': True}, 'retry_count': 0}) == 'sql_validator'
    assert _route_after_review({'sql_review': {'approved': False}, 'retry_count': 1}) == 'sql_generator'
    assert _route_after_review({'sql_review': {'approved': False}, 'retry_count': 3}) == 'sql_validator'

    assert _route_after_validation({'validation_result': {'is_valid': True}, 'retry_count': 0}) == 'sql_executor'
    assert _route_after_validation({'validation_result': {'is_valid': False}, 'retry_count': 2}) == 'sql_generator'
    assert _route_after_validation({'validation_result': {'is_valid': False}, 'retry_count': 3}) == 'data_analyst'

    assert _route_after_execution({'execution_result': {'success': True}, 'retry_count': 0}) == 'data_analyst'
    assert _route_after_execution({'execution_result': {'success': False}, 'retry_count': 1}) == 'sql_generator'
    assert _route_after_execution({'execution_result': {'success': False}, 'retry_count': 3}) == 'data_analyst'


@pytest.mark.asyncio
async def test_full_langgraph_workflow_end_to_end() -> None:
    if not os.environ.get('GEMINI_API_KEY') or not os.environ.get('ANALYTICS_DATABASE_URL'):
        pytest.skip('GEMINI_API_KEY and ANALYTICS_DATABASE_URL are required.')

    thread_id = f'test-thread-{uuid.uuid4()}'
    result = await run_analysis_workflow(
        question='Compare total revenue across product categories.',
        conversation_id=thread_id,
        user_id='test-user',
    )

    assert result['analytical_plan']['metrics']
    assert result['schema_information']['selected_context']['relevant_tables']
    assert result['generated_sql']
    assert result['validation_result']['is_valid'] is True
    assert result['execution_result']['success'] is True
    assert result['execution_result']['row_count'] == 6
    assert result['analytical_insights']['summary']
    assert result['analytical_insights']['mcp_statistics']
    assert result['chart_configuration']['should_render'] is True
    assert len(result['chart_configuration']['labels']) == 6
    assert result['final_answer']

    tools_used = result['execution_metadata']['mcp_tools_used']
    assert any(t.startswith('postgres_analytics.') for t in tools_used)
    assert any(t.startswith('python_data_analysis.') for t in tools_used)
