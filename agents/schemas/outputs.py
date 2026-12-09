"""Pydantic models for structured agent outputs and Chart.js configs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


def _coerce_str(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, list):
        return ', '.join(str(item) for item in value if item is not None)
    return str(value)


class AnalyticalPlan(BaseModel):
    """Structured analytical plan produced by the Query Planner Agent."""

    intent: str = Field(description='Core analytical goal of the user question.')
    metrics: list[str] = Field(description='Metrics to compute, e.g. revenue, order_count.')
    aggregation: str = Field(description='Primary aggregation method, e.g. SUM, COUNT, AVG.')
    filters: list[str] = Field(default_factory=list, description='Business or status filters.')
    date_range: str = Field(default='all_time', description='Timeframe or date filter description.')
    grouping: list[str] = Field(default_factory=list, description='Dimensions to group by.')
    sorting: str = Field(default='', description='Sort order, e.g. revenue DESC.')
    expected_output_format: str = Field(
        default='table',
        description='Expected result shape: scalar, table, time_series, or comparison.',
    )

    @field_validator('intent', 'aggregation', 'date_range', 'sorting', 'expected_output_format', mode='before')
    @classmethod
    def _normalize_str_fields(cls, value: Any) -> str:
        return _coerce_str(value)
    requires_multiple_queries: bool = Field(
        default=False,
        description='Whether multiple queries would normally be required.',
    )
    suggested_chart_type: Literal[
        'bar',
        'horizontal_bar',
        'line',
        'pie',
        'doughnut',
        'grouped_bar',
        'area',
        'none',
    ] = Field(default='bar', description='Recommended visualization type.')


class SchemaContext(BaseModel):
    """Relevant schema context selected by the Schema Analyst Agent."""

    relevant_tables: list[str] = Field(description='Tables needed to answer the question.')
    key_columns: dict[str, list[str]] = Field(
        default_factory=dict,
        description='Mapping of table_name -> relevant columns.',
    )
    join_paths: list[str] = Field(
        default_factory=list,
        description='Explicit join conditions between tables.',
    )
    notes: str = Field(default='', description='Important data type or status value notes.')

    @field_validator('notes', mode='before')
    @classmethod
    def _normalize_notes(cls, value: Any) -> str:
        return _coerce_str(value)


class GeneratedSQLOutput(BaseModel):
    """Structured SQL output from the SQL Generation Agent."""

    sql: str = Field(description='Valid PostgreSQL SELECT query (no trailing prose).')
    explanation: str = Field(description='Concise explanation of what the SQL computes.')
    assumptions: list[str] = Field(default_factory=list, description='Assumptions made.')


class SQLReviewOutput(BaseModel):
    """Structured review verdict from the SQL Review Agent."""

    approved: bool = Field(description='True if the SQL is accurate and ready for validation.')
    issues: list[str] = Field(default_factory=list, description='Specific issues found, if any.')
    feedback: str = Field(default='', description='Actionable correction guidance if rejected.')

    @field_validator('feedback', mode='before')
    @classmethod
    def _normalize_feedback(cls, value: Any) -> str:
        return _coerce_str(value)
    double_counting_risk: bool = Field(
        default=False,
        description='Whether joins could cause row multiplication/double counting.',
    )


class DataInsightsOutput(BaseModel):
    """Structured business insights from the Data Analyst Agent."""

    summary: str = Field(description='Executive summary grounded in query results and MCP stats.')
    key_findings: list[str] = Field(default_factory=list, description='Traceable numeric findings.')
    trends: list[str] = Field(default_factory=list, description='Observed trends or growth rates.')
    outliers: list[str] = Field(default_factory=list, description='Notable anomalies or outliers.')
    recommendations: list[str] = Field(default_factory=list, description='Actionable takeaways.')


class ChartDataset(BaseModel):
    """Single dataset series for Chart.js."""

    label: str
    data: list[float]


class ChartConfiguration(BaseModel):
    """Validated Chart.js configuration produced by the Visualization Agent."""

    should_render: bool = Field(default=True, description='Whether a chart adds value.')
    chart_type: Literal[
        'bar',
        'horizontal_bar',
        'line',
        'pie',
        'doughnut',
        'grouped_bar',
        'area',
    ] = Field(default='bar')
    title: str = Field(default='Analysis Results')
    x_label: str = Field(default='')
    y_label: str = Field(default='')
    labels: list[str] = Field(default_factory=list)
    datasets: list[ChartDataset] = Field(default_factory=list)
