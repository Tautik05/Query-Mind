from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

User = get_user_model()


@pytest.mark.django_db
def test_auth_flow_and_permissions() -> None:
    client = APIClient()

    # Unauthenticated access is rejected
    assert client.get(reverse('conversation-list-create')).status_code == status.HTTP_403_FORBIDDEN

    # Register
    reg_res = client.post(
        reverse('auth-register'),
        {'username': 'analyst1', 'email': 'a1@example.com', 'password': 'StrongPassword123!'},
        format='json',
    )
    assert reg_res.status_code == status.HTTP_201_CREATED
    assert reg_res.json()['username'] == 'analyst1'

    # Me
    me_res = client.get(reverse('auth-me'))
    assert me_res.status_code == status.HTTP_200_OK
    assert me_res.json()['username'] == 'analyst1'

    # Logout & Login
    assert client.post(reverse('auth-logout')).status_code == status.HTTP_200_OK
    assert client.get(reverse('auth-me')).status_code == status.HTTP_403_FORBIDDEN

    login_res = client.post(
        reverse('auth-login'),
        {'username': 'analyst1', 'password': 'StrongPassword123!'},
        format='json',
    )
    assert login_res.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_conversations_crud_and_user_isolation() -> None:
    user_a = User.objects.create_user(username='user_a', password='StrongPassword123!')
    user_b = User.objects.create_user(username='user_b', password='StrongPassword123!')

    client_a = APIClient()
    client_a.force_authenticate(user=user_a)
    client_b = APIClient()
    client_b.force_authenticate(user=user_b)

    create_res = client_a.post(
        reverse('conversation-list-create'),
        {'title': 'Q4 Sales'},
        format='json',
    )
    assert create_res.status_code == status.HTTP_201_CREATED
    conv_id = create_res.json()['id']

    # User A sees it; User B gets 404
    assert len(client_a.get(reverse('conversation-list-create')).json()) == 1
    assert len(client_b.get(reverse('conversation-list-create')).json()) == 0
    assert (
        client_b.get(reverse('conversation-detail', args=[conv_id])).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert (
        client_b.delete(reverse('conversation-detail', args=[conv_id])).status_code
        == status.HTTP_404_NOT_FOUND
    )

    assert (
        client_a.delete(reverse('conversation-detail', args=[conv_id])).status_code
        == status.HTTP_204_NO_CONTENT
    )


@pytest.mark.django_db
def test_schema_and_dashboard_stats_endpoints() -> None:
    user = User.objects.create_user(username='dash_user', password='StrongPassword123!')
    client = APIClient()
    client.force_authenticate(user=user)

    schema_res = client.get(reverse('schema-overview'))
    assert schema_res.status_code == status.HTTP_200_OK
    schema_data = schema_res.json()
    assert schema_data['schema'] == 'analytics'
    assert {t['table_name'] for t in schema_data['tables']} == {
        'categories',
        'customers',
        'order_items',
        'orders',
        'products',
    }

    stats_res = client.get(reverse('dashboard-stats'))
    assert stats_res.status_code == status.HTTP_200_OK
    stats_data = stats_res.json()
    assert stats_data['total_analyses'] == 0
    assert stats_data['ecommerce_kpis']['total_customers'] == 250


@pytest.mark.django_db
def test_analyze_endpoints_and_sse_stream() -> None:
    user_a = User.objects.create_user(username='ana_a', password='StrongPassword123!')
    user_b = User.objects.create_user(username='ana_b', password='StrongPassword123!')

    client_a = APIClient()
    client_a.force_authenticate(user=user_a)
    client_b = APIClient()
    client_b.force_authenticate(user=user_b)

    fake_state = {
        'analytical_plan': {'metrics': ['revenue']},
        'generated_sql': 'SELECT SUM(total_amount) AS rev FROM analytics.orders LIMIT 200',
        'sql_explanation': 'Computes total revenue.',
        'sql_review': {'approved': True},
        'validation_result': {'is_valid': True},
        'execution_result': {
            'success': True,
            'columns': ['rev'],
            'rows': [{'rev': 500000.0}],
            'row_count': 1,
        },
        'analytical_insights': {'summary': 'Total revenue is $500,000.'},
        'chart_configuration': {'should_render': False},
        'execution_metadata': {
            'trace': [{'node': 'query_planner', 'detail': 'Planned'}],
            'mcp_tools_used': ['postgres_analytics.execute_readonly_query'],
        },
        'final_answer': 'Total revenue is $500,000.',
        'retry_count': 0,
    }

    with patch('services.analysis_service.run_analysis_workflow', return_value=fake_state):
        res = client_a.post(
            reverse('analyze'),
            {'question': 'What is total revenue?'},
            format='json',
        )

    assert res.status_code == status.HTTP_201_CREATED
    payload = res.json()
    analysis_id = payload['id']
    assert payload['execution_status'] == 'completed'

    assert client_a.get(reverse('analysis-detail', args=[analysis_id])).status_code == 200
    assert client_a.get(reverse('analysis-trace', args=[analysis_id])).status_code == 200
    sql_res = client_a.get(reverse('analysis-sql', args=[analysis_id]))
    assert sql_res.status_code == 200
    assert len(sql_res.json()['sql_logs']) == 1

    # User B cannot access User A's analysis
    assert (
        client_b.get(reverse('analysis-detail', args=[analysis_id])).status_code
        == status.HTTP_404_NOT_FOUND
    )

    # Test SSE streaming endpoint
    async def _fake_stream(*args, **kwargs):
        yield {'query_planner': {'analytical_plan': {'metrics': ['revenue']}}}
        yield {'final_response': fake_state}

    with patch('services.streaming_service.stream_analysis_workflow', side_effect=_fake_stream):
        stream_res = client_a.post(
            reverse('analyze-stream'),
            {'question': 'What is total revenue?'},
            format='json',
        )
        assert stream_res.status_code == status.HTTP_200_OK
        assert 'text/event-stream' in stream_res['Content-Type']
        chunks = b''.join(stream_res.streaming_content).decode('utf-8')
        assert 'event: progress' in chunks
        assert 'event: completed' in chunks
