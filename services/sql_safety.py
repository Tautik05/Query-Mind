"""Deterministic SQLGlot-based AST validator for read-only analytical SQL."""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

APPROVED_SCHEMA = 'analytics'
APPROVED_TABLES = frozenset({
    'categories',
    'products',
    'customers',
    'orders',
    'order_items',
})
DEFAULT_MAX_ROWS = 200
ABSOLUTE_MAX_ROWS = 500

DISALLOWED_FUNCTIONS = frozenset({
    'pg_sleep',
    'pg_read_file',
    'pg_read_binary_file',
    'pg_ls_dir',
    'pg_stat_file',
    'lo_import',
    'lo_export',
    'dblink',
    'dblink_exec',
    'inet_server_addr',
    'inet_client_addr',
    'current_setting',
    'set_config',
    'pg_terminate_backend',
    'pg_cancel_backend',
    'pg_reload_conf',
})

DISALLOWED_NODE_TYPES = tuple(
    cls
    for cls in (
        getattr(exp, 'Insert', None),
        getattr(exp, 'Update', None),
        getattr(exp, 'Delete', None),
        getattr(exp, 'Drop', None),
        getattr(exp, 'Create', None),
        getattr(exp, 'Alter', None),
        getattr(exp, 'TruncateTable', None),
        getattr(exp, 'Command', None),
        getattr(exp, 'Copy', None),
        getattr(exp, 'Merge', None),
        getattr(exp, 'Transaction', None),
        getattr(exp, 'Commit', None),
        getattr(exp, 'Rollback', None),
        getattr(exp, 'Set', None),
        getattr(exp, 'Grant', None),
        getattr(exp, 'Revoke', None),
    )
    if cls is not None
)


@dataclass(frozen=True)
class SQLValidationResult:
    """Result of deterministic SQL safety validation."""

    is_valid: bool
    normalized_sql: str = ''
    error: str = ''


def _collect_cte_names(statement: exp.Expression) -> set[str]:
    names: set[str] = set()
    for cte in statement.find_all(exp.CTE):
        alias = cte.alias_or_name
        if alias:
            names.add(alias.lower())
    return names


def _enforce_row_limit(statement: exp.Expression, max_rows: int) -> exp.Expression:
    """Ensure the top-level query has a LIMIT <= max_rows."""
    limit_node = statement.args.get('limit')
    if limit_node is not None and isinstance(limit_node.expression, exp.Literal):
        try:
            requested = int(limit_node.expression.this)
            if 1 <= requested <= max_rows:
                return statement
        except (TypeError, ValueError):
            pass

    if isinstance(statement, exp.Select):
        statement.set('limit', exp.Limit(expression=exp.Literal.number(max_rows)))
        return statement

    return exp.select('*').from_(statement.subquery('_limited')).limit(max_rows)


def validate_readonly_sql(
    sql_query: str,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> SQLValidationResult:
    """Validate that SQL is a single safe SELECT against approved analytics tables."""
    if not sql_query or not sql_query.strip():
        return SQLValidationResult(is_valid=False, error='SQL query must not be empty.')

    bounded_limit = max(1, min(max_rows, ABSOLUTE_MAX_ROWS))

    try:
        statements = sqlglot.parse(sql_query, read='postgres')
    except sqlglot.errors.ParseError as exc:
        return SQLValidationResult(is_valid=False, error=f'SQL parse error: {exc}')

    non_empty = [stmt for stmt in statements if stmt is not None]
    if len(non_empty) != 1:
        return SQLValidationResult(
            is_valid=False,
            error='Only a single SQL statement is permitted.',
        )

    stmt = non_empty[0]
    if not isinstance(stmt, (exp.Select, exp.Union)):
        return SQLValidationResult(
            is_valid=False,
            error=f'Only SELECT queries are allowed (got {type(stmt).__name__}).',
        )

    cte_names = _collect_cte_names(stmt)

    for node in stmt.walk():
        if isinstance(node, DISALLOWED_NODE_TYPES):
            return SQLValidationResult(
                is_valid=False,
                error=f'Disallowed SQL operation: {type(node).__name__}.',
            )

        if isinstance(node, exp.Table):
            schema_name = (node.db or '').lower()
            table_name = (node.name or '').lower()

            if schema_name and schema_name != APPROVED_SCHEMA:
                return SQLValidationResult(
                    is_valid=False,
                    error=f'Access to schema `{schema_name}` is not permitted.',
                )

            if not table_name:
                continue

            if table_name not in cte_names and table_name not in APPROVED_TABLES:
                return SQLValidationResult(
                    is_valid=False,
                    error=f'Access to table `{table_name}` is not permitted.',
                )

        if isinstance(node, (exp.Anonymous, exp.Func)):
            func_name = (
                node.name.lower()
                if isinstance(node, exp.Anonymous)
                else node.sql_name().lower()
            )
            if (
                func_name in DISALLOWED_FUNCTIONS
                or func_name.startswith(('pg_read_', 'pg_ls_', 'dblink'))
            ):
                return SQLValidationResult(
                    is_valid=False,
                    error=f'Disallowed SQL function `{func_name}`.',
                )

    limited_stmt = _enforce_row_limit(stmt.copy(), bounded_limit)
    normalized_sql = limited_stmt.sql(dialect='postgres')
    return SQLValidationResult(is_valid=True, normalized_sql=normalized_sql)
