import pytest
from django.contrib.auth import get_user_model

from apps.analytics.models import AnalysisExecution, SQLExecutionLog
from apps.conversations.models import Conversation, Message
from services.analysis_service import (
    create_running_analysis,
    finalize_analysis_execution,
    get_or_create_conversation,
)

User = get_user_model()


@pytest.mark.django_db
def test_persistence_lifecycle_and_user_isolation() -> None:
    user_a = User.objects.create_user(username='alice', password='password123')
    user_b = User.objects.create_user(username='bob', password='password123')

    conv_a = get_or_create_conversation(user_a, title='Revenue Analysis')
    assert conv_a.user == user_a

    # User B cannot access User A's conversation
    with pytest.raises(Conversation.DoesNotExist):
        get_or_create_conversation(user_b, conversation_id=conv_a.id)

    analysis = create_running_analysis(user_a, conv_a, 'What is total revenue?')
    assert analysis.execution_status == AnalysisExecution.Status.RUNNING
    assert Message.objects.filter(conversation=conv_a, role=Message.Role.USER).count() == 1

    mock_state = {
        'generated_sql': 'SELECT SUM(total_amount) AS total_revenue FROM analytics.orders LIMIT 200',
        'sql_explanation': 'Sums order total_amount.',
        'analytical_plan': {'metrics': ['revenue']},
        'sql_review': {'approved': True},
        'validation_result': {'is_valid': True},
        'execution_result': {
            'success': True,
            'columns': ['total_revenue'],
            'rows': [{'total_revenue': 123456.78}],
            'row_count': 1,
        },
        'analytical_insights': {'summary': 'Total revenue is $123,456.78.'},
        'chart_configuration': {'should_render': False},
        'execution_metadata': {'trace': [], 'mcp_tools_used': []},
        'final_answer': 'Total revenue is $123,456.78.',
        'retry_count': 0,
    }

    finalized = finalize_analysis_execution(analysis, mock_state, elapsed_seconds=1.25)
    assert finalized.execution_status == AnalysisExecution.Status.COMPLETED
    assert finalized.execution_time == 1.25
    assert finalized.result_data['row_count'] == 1
    assert Message.objects.filter(conversation=conv_a, role=Message.Role.ASSISTANT).count() == 1
    assert SQLExecutionLog.objects.filter(
        analysis_execution=finalized,
        execution_status=SQLExecutionLog.Status.SUCCESS,
    ).count() == 1

    # User isolation on queries
    assert Conversation.objects.filter(user=user_b).count() == 0
    assert AnalysisExecution.objects.filter(user=user_b).count() == 0
