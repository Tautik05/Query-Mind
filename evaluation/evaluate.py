"""Benchmark evaluator comparing QueryMind Multi-Agent vs. Single-Agent Baseline.

Usage:
    python evaluation/evaluate.py --limit 10
    python evaluation/evaluate.py --limit 60
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / '.env')

from agents.graph import run_analysis_workflow
from agents.schemas import GeneratedSQLOutput
from mcp_servers.client import call_mcp_tool
from services.llm_service import get_llm
from services.sql_safety import validate_readonly_sql

BENCHMARK_PATH = BASE_DIR / 'evaluation' / 'benchmark_questions.json'
RESULTS_PATH = BASE_DIR / 'evaluation' / 'results.json'

BASELINE_SYSTEM_PROMPT = """You are a PostgreSQL SQL assistant.
Generate a single read-only PostgreSQL SELECT query for the `analytics` schema.
Available tables: analytics.categories, analytics.products, analytics.customers, analytics.orders, analytics.order_items.
Return only the SQL query and brief explanation."""


def _normalize_row_values(rows: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    normalized: list[tuple[Any, ...]] = []
    for row in rows:
        vals: list[Any] = []
        for v in row.values():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                vals.append(round(float(v), 2))
            else:
                vals.append(str(v).strip().lower() if v is not None else '')
        normalized.append(tuple(vals))
    return normalized


def _results_match(
    actual_rows: list[dict[str, Any]],
    expected_rows: list[dict[str, Any]],
) -> bool:
    if not expected_rows and not actual_rows:
        return True
    if len(actual_rows) != len(expected_rows):
        return False

    actual_norm = _normalize_row_values(actual_rows)
    expected_norm = _normalize_row_values(expected_rows)

    for act_row, exp_row in zip(actual_norm, expected_norm, strict=True):
        if len(act_row) == len(exp_row):
            for a_val, e_val in zip(act_row, exp_row, strict=True):
                if isinstance(a_val, float) and isinstance(e_val, float):
                    tol = max(0.05, abs(e_val) * 0.01)
                    if abs(a_val - e_val) > tol:
                        return False
                elif a_val != e_val:
                    return False
        else:
            # Allow extra descriptive columns as long as all expected values appear in the row
            for e_val in exp_row:
                if isinstance(e_val, float):
                    tol = max(0.05, abs(e_val) * 0.01)
                    if not any(
                        isinstance(a_val, float) and abs(a_val - e_val) <= tol
                        for a_val in act_row
                    ):
                        return False
                elif e_val not in act_row:
                    return False
    return True


async def run_single_agent_baseline(question: str) -> dict[str, Any]:
    """Run a simple single-LLM-call SQL baseline without planning, review, or retries."""
    started = time.perf_counter()
    llm = get_llm(temperature=0.0).with_structured_output(GeneratedSQLOutput)
    try:
        output: GeneratedSQLOutput = await llm.ainvoke(
            [
                SystemMessage(content=BASELINE_SYSTEM_PROMPT),
                HumanMessage(content=question),
            ]
        )
        validation = validate_readonly_sql(output.sql)
        if not validation.is_valid:
            return {
                'success': False,
                'sql': output.sql,
                'rows': [],
                'error': validation.error,
                'latency': round(time.perf_counter() - started, 3),
            }
        exec_res = await call_mcp_tool(
            'postgres_analytics',
            'execute_readonly_query',
            {'sql_query': validation.normalized_sql},
        )
        return {
            'success': bool(exec_res.get('success')),
            'sql': validation.normalized_sql,
            'rows': exec_res.get('rows', []),
            'error': exec_res.get('error', ''),
            'latency': round(time.perf_counter() - started, 3),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            'success': False,
            'sql': '',
            'rows': [],
            'error': str(exc),
            'latency': round(time.perf_counter() - started, 3),
        }


async def evaluate_benchmark(limit: int = 10, offset: int = 0) -> dict[str, Any]:
    """Evaluate Multi-Agent vs. Single-Agent Baseline on benchmark questions."""
    questions = json.loads(BENCHMARK_PATH.read_text(encoding='utf-8'))
    subset = questions[offset : offset + limit]

    multi_records: list[dict[str, Any]] = []
    baseline_records: list[dict[str, Any]] = []

    for item in subset:
        q_text = item['question']
        gt_res = await call_mcp_tool(
            'postgres_analytics',
            'execute_readonly_query',
            {'sql_query': item['ground_truth_sql']},
        )
        gt_rows = gt_res.get('rows', [])

        # 1. Single-agent baseline
        base_res = await run_single_agent_baseline(q_text)
        base_correct = base_res['success'] and _results_match(base_res['rows'], gt_rows)
        baseline_records.append(
            {
                'id': item['id'],
                'category': item['category'],
                'difficulty': item['difficulty'],
                'exec_success': base_res['success'],
                'result_correct': base_correct,
                'latency': base_res['latency'],
                'error': base_res['error'],
            }
        )

        # 2. Multi-agent workflow
        started = time.perf_counter()
        try:
            state = await run_analysis_workflow(
                question=q_text,
                conversation_id=f'eval-{item["id"]}-{uuid.uuid4()}',
                user_id='evaluator',
            )
            elapsed = round(time.perf_counter() - started, 3)
            exec_result = state.get('execution_result') or {}
            multi_ok = bool(exec_result.get('success'))
            multi_rows = exec_result.get('rows', [])
            multi_correct = multi_ok and _results_match(multi_rows, gt_rows)
            retries = int(state.get('retry_count', 0) or 0)
            tools_used = (state.get('execution_metadata') or {}).get('mcp_tools_used', [])
            multi_err = state.get('execution_error', '')
        except Exception as exc:  # noqa: BLE001
            elapsed = round(time.perf_counter() - started, 3)
            multi_ok = False
            multi_correct = False
            retries = 0
            tools_used = []
            multi_err = str(exc)

        multi_records.append(
            {
                'id': item['id'],
                'category': item['category'],
                'difficulty': item['difficulty'],
                'exec_success': multi_ok,
                'result_correct': multi_correct,
                'retries': retries,
                'mcp_tools_count': len(tools_used),
                'latency': elapsed,
                'error': multi_err,
            }
        )

    def _summarize(records: list[dict[str, Any]], is_multi: bool) -> dict[str, Any]:
        n = len(records) or 1
        summary = {
            'evaluated_questions': len(records),
            'sql_execution_success_rate_pct': round(
                sum(1 for r in records if r['exec_success']) / n * 100, 2
            ),
            'result_correctness_pct': round(
                sum(1 for r in records if r['result_correct']) / n * 100, 2
            ),
            'avg_latency_seconds': round(sum(r['latency'] for r in records) / n, 2),
        }
        if is_multi:
            summary['retry_rate_pct'] = round(
                sum(1 for r in records if r.get('retries', 0) > 0) / n * 100, 2
            )
            summary['mcp_tool_usage_rate_pct'] = round(
                sum(1 for r in records if r.get('mcp_tools_count', 0) > 0) / n * 100, 2
            )
        return summary

    report = {
        'total_benchmark_questions': len(questions),
        'evaluated_count': len(subset),
        'model': os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite'),
        'multi_agent_summary': _summarize(multi_records, is_multi=True),
        'single_agent_baseline_summary': _summarize(baseline_records, is_multi=False),
        'multi_agent_details': multi_records,
        'baseline_details': baseline_records,
    }
    RESULTS_PATH.write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description='Run QueryMind benchmark evaluation.')
    parser.add_argument('--limit', type=int, default=10, help='Number of questions to evaluate.')
    parser.add_argument('--offset', type=int, default=0, help='Starting index in benchmark.')
    args = parser.parse_args()

    report = asyncio.run(evaluate_benchmark(limit=args.limit, offset=args.offset))
    print('=== Multi-Agent Summary ===')
    print(json.dumps(report['multi_agent_summary'], indent=2))
    print('=== Single-Agent Baseline Summary ===')
    print(json.dumps(report['single_agent_baseline_summary'], indent=2))


if __name__ == '__main__':
    main()
