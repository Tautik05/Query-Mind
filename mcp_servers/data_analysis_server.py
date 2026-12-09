"""Python Data Analysis MCP Server for QueryMind.

Exposes controlled Pandas/NumPy analytical tools over stdio using the
official Python MCP SDK (`FastMCP`). No arbitrary code execution is allowed.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from mcp.server.fastmcp import FastMCP

mcp = FastMCP('QueryMind Python Data Analysis')


def _to_dataframe(rows: list[dict[str, Any]], required_columns: list[str]) -> pd.DataFrame:
    if not rows:
        raise ValueError('Input `rows` must not be empty.')
    df = pd.DataFrame(rows)
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f'Missing required columns: {", ".join(missing)}.')
    return df


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    series = pd.to_numeric(df[column], errors='coerce').dropna()
    if series.empty:
        raise ValueError(f'Column `{column}` contains no valid numeric values.')
    return series.astype(float)


def _round_float(val: Any, digits: int = 4) -> float | None:
    if val is None or pd.isna(val):
        return None
    return round(float(val), digits)


@mcp.tool()
def calculate_summary_statistics(
    rows: list[dict[str, Any]],
    value_column: str,
) -> dict[str, Any]:
    """Calculate summary statistics (count, sum, mean, median, std, min, max, quartiles)."""
    df = _to_dataframe(rows, [value_column])
    series = _numeric_series(df, value_column)

    return {
        'column': value_column,
        'count': int(series.count()),
        'sum': _round_float(series.sum(), 2),
        'mean': _round_float(series.mean(), 2),
        'median': _round_float(series.median(), 2),
        'std': _round_float(series.std(ddof=1) if len(series) > 1 else 0.0, 2),
        'min': _round_float(series.min(), 2),
        'max': _round_float(series.max(), 2),
        'q25': _round_float(series.quantile(0.25), 2),
        'q75': _round_float(series.quantile(0.75), 2),
    }


@mcp.tool()
def calculate_percentage_change(
    previous_value: float,
    current_value: float,
) -> dict[str, Any]:
    """Calculate absolute and percentage change between two numeric values."""
    prev = float(previous_value)
    curr = float(current_value)
    diff = curr - prev
    pct_change = ((diff / abs(prev)) * 100.0) if prev != 0 else None
    return {
        'previous_value': round(prev, 2),
        'current_value': round(curr, 2),
        'absolute_change': round(diff, 2),
        'percentage_change': round(pct_change, 2) if pct_change is not None else None,
    }


@mcp.tool()
def calculate_growth_rate(
    rows: list[dict[str, Any]],
    period_column: str,
    value_column: str,
) -> dict[str, Any]:
    """Calculate period-over-period growth rates and overall growth for a series."""
    df = _to_dataframe(rows, [period_column, value_column]).copy()
    df[value_column] = pd.to_numeric(df[value_column], errors='coerce')
    df = df.dropna(subset=[value_column]).sort_values(by=period_column).reset_index(drop=True)
    if df.empty:
        raise ValueError(f'No valid numeric values in `{value_column}`.')

    df['pct_change'] = df[value_column].pct_change() * 100.0
    periods = [
        {
            'period': str(row[period_column]),
            'value': _round_float(row[value_column], 2),
            'growth_pct': _round_float(row['pct_change'], 2),
        }
        for _, row in df.iterrows()
    ]

    first_val = float(df[value_column].iloc[0])
    last_val = float(df[value_column].iloc[-1])
    overall_pct = ((last_val - first_val) / abs(first_val) * 100.0) if first_val != 0 else None

    return {
        'period_column': period_column,
        'value_column': value_column,
        'overall_growth_pct': round(overall_pct, 2) if overall_pct is not None else None,
        'periods': periods,
    }


@mcp.tool()
def calculate_top_n(
    rows: list[dict[str, Any]],
    label_column: str,
    value_column: str,
    n: int = 5,
    ascending: bool = False,
) -> dict[str, Any]:
    """Return top (or bottom) N items and their percentage share of the total."""
    bounded_n = max(1, min(int(n), 50))
    df = _to_dataframe(rows, [label_column, value_column]).copy()
    df[value_column] = pd.to_numeric(df[value_column], errors='coerce')
    df = df.dropna(subset=[value_column])
    if df.empty:
        raise ValueError(f'No valid numeric values in `{value_column}`.')

    total = float(df[value_column].sum())
    sorted_df = df.sort_values(by=value_column, ascending=ascending).head(bounded_n)

    items = []
    for _, row in sorted_df.iterrows():
        val = float(row[value_column])
        share = (val / total * 100.0) if total != 0 else 0.0
        items.append(
            {
                'label': str(row[label_column]),
                'value': round(val, 2),
                'share_pct': round(share, 2),
            }
        )

    return {
        'label_column': label_column,
        'value_column': value_column,
        'total': round(total, 2),
        'n': len(items),
        'ascending': ascending,
        'items': items,
    }


@mcp.tool()
def calculate_moving_average(
    rows: list[dict[str, Any]],
    period_column: str,
    value_column: str,
    window: int = 3,
) -> dict[str, Any]:
    """Calculate rolling moving average over a sorted time series."""
    bounded_window = max(2, min(int(window), 24))
    df = _to_dataframe(rows, [period_column, value_column]).copy()
    df[value_column] = pd.to_numeric(df[value_column], errors='coerce')
    df = df.dropna(subset=[value_column]).sort_values(by=period_column).reset_index(drop=True)
    if df.empty:
        raise ValueError(f'No valid numeric values in `{value_column}`.')

    df['moving_avg'] = df[value_column].rolling(window=bounded_window, min_periods=1).mean()
    series = [
        {
            'period': str(row[period_column]),
            'value': _round_float(row[value_column], 2),
            'moving_average': _round_float(row['moving_avg'], 2),
        }
        for _, row in df.iterrows()
    ]
    return {
        'period_column': period_column,
        'value_column': value_column,
        'window': bounded_window,
        'series': series,
    }


@mcp.tool()
def detect_outliers(
    rows: list[dict[str, Any]],
    label_column: str,
    value_column: str,
    z_threshold: float = 2.0,
) -> dict[str, Any]:
    """Detect statistical outliers using z-score and IQR fences."""
    threshold = max(1.0, float(z_threshold))
    df = _to_dataframe(rows, [label_column, value_column]).copy()
    df[value_column] = pd.to_numeric(df[value_column], errors='coerce')
    df = df.dropna(subset=[value_column]).reset_index(drop=True)
    if len(df) < 3:
        return {
            'label_column': label_column,
            'value_column': value_column,
            'outliers': [],
            'note': 'At least 3 data points are required for outlier detection.',
        }

    values = df[value_column].to_numpy(dtype=float)
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=1))
    q1 = float(np.percentile(values, 25))
    q3 = float(np.percentile(values, 75))
    iqr = q3 - q1
    lower_fence = q1 - 1.5 * iqr
    upper_fence = q3 + 1.5 * iqr

    outliers = []
    for _, row in df.iterrows():
        val = float(row[value_column])
        z_score = ((val - mean) / std) if std > 0 else 0.0
        is_iqr_outlier = val < lower_fence or val > upper_fence
        if abs(z_score) >= threshold or is_iqr_outlier:
            outliers.append(
                {
                    'label': str(row[label_column]),
                    'value': round(val, 2),
                    'z_score': round(z_score, 2),
                    'direction': 'high' if val >= mean else 'low',
                }
            )

    return {
        'label_column': label_column,
        'value_column': value_column,
        'mean': round(mean, 2),
        'std': round(std, 2),
        'iqr_bounds': [round(lower_fence, 2), round(upper_fence, 2)],
        'outliers': outliers,
    }


@mcp.tool()
def compare_groups(
    rows: list[dict[str, Any]],
    group_column: str,
    value_column: str,
) -> dict[str, Any]:
    """Aggregate and compare groups by sum, mean, count, and share percentage."""
    df = _to_dataframe(rows, [group_column, value_column]).copy()
    df[value_column] = pd.to_numeric(df[value_column], errors='coerce')
    df = df.dropna(subset=[value_column])
    if df.empty:
        raise ValueError(f'No valid numeric values in `{value_column}`.')

    grouped = (
        df.groupby(group_column, dropna=False)[value_column]
        .agg(['count', 'sum', 'mean'])
        .reset_index()
        .sort_values(by='sum', ascending=False)
    )
    grand_total = float(grouped['sum'].sum())

    groups = []
    for _, row in grouped.iterrows():
        grp_sum = float(row['sum'])
        share = (grp_sum / grand_total * 100.0) if grand_total != 0 else 0.0
        groups.append(
            {
                'group': str(row[group_column]),
                'count': int(row['count']),
                'sum': round(grp_sum, 2),
                'mean': round(float(row['mean']), 2),
                'share_pct': round(share, 2),
            }
        )

    return {
        'group_column': group_column,
        'value_column': value_column,
        'grand_total': round(grand_total, 2),
        'groups': groups,
    }


@mcp.tool()
def analyze_time_series(
    rows: list[dict[str, Any]],
    period_column: str,
    value_column: str,
) -> dict[str, Any]:
    """Perform comprehensive time-series analysis: peak, trough, trend, and growth."""
    growth_info = calculate_growth_rate(rows, period_column, value_column)
    periods = growth_info['periods']
    if not periods:
        raise ValueError('No periods available for time-series analysis.')

    peak = max(periods, key=lambda p: p['value'])
    trough = min(periods, key=lambda p: p['value'])

    first_val = periods[0]['value']
    last_val = periods[-1]['value']
    if last_val > first_val * 1.02:
        trend = 'upward'
    elif last_val < first_val * 0.98:
        trend = 'downward'
    else:
        trend = 'flat'

    growth_values = [p['growth_pct'] for p in periods if p['growth_pct'] is not None]
    avg_pop_growth = (
        round(float(np.mean(growth_values)), 2) if growth_values else None
    )

    return {
        'period_column': period_column,
        'value_column': value_column,
        'period_count': len(periods),
        'trend': trend,
        'overall_growth_pct': growth_info['overall_growth_pct'],
        'average_period_growth_pct': avg_pop_growth,
        'peak_period': peak,
        'trough_period': trough,
        'periods': periods,
    }


if __name__ == '__main__':
    mcp.run(transport='stdio')
