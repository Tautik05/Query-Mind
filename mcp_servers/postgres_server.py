"""PostgreSQL Analytics MCP Server for QueryMind.

Exposes controlled, read-only schema inspection and SQL execution tools
over stdio using the official Python MCP SDK (`FastMCP`) and Psycopg 3.
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from psycopg import sql

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / '.env')

from services.sql_safety import (
    APPROVED_SCHEMA,
    APPROVED_TABLES,
    DEFAULT_MAX_ROWS,
    validate_readonly_sql,
)

mcp = FastMCP('QueryMind PostgreSQL Analytics')


def _get_analytics_dsn() -> str:
    dsn = os.environ.get('ANALYTICS_DATABASE_URL', '').strip()
    if not dsn:
        raise RuntimeError('ANALYTICS_DATABASE_URL is not configured.')
    return dsn


def _serialize_value(val: Any) -> Any:
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val


def _validate_table_name(table_name: str) -> str:
    clean = table_name.strip().lower()
    if clean.startswith(f'{APPROVED_SCHEMA}.'):
        clean = clean.split('.', 1)[1]
    if clean not in APPROVED_TABLES:
        allowed = ', '.join(sorted(APPROVED_TABLES))
        raise ValueError(f'Table `{table_name}` is not in approved tables ({allowed}).')
    return clean


@mcp.tool()
def list_tables() -> dict[str, Any]:
    """List all approved analytical tables and their row counts."""
    dsn = _get_analytics_dsn()
    tables: list[dict[str, Any]] = []
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = %s AND table_type = 'BASE TABLE'
            ORDER BY table_name;
            """,
            (APPROVED_SCHEMA,),
        )
        for (table_name,) in cur.fetchall():
            if table_name not in APPROVED_TABLES:
                continue
            cur.execute(
                sql.SQL('SELECT COUNT(*) FROM {}.{};').format(
                    sql.Identifier(APPROVED_SCHEMA),
                    sql.Identifier(table_name),
                )
            )
            row_count = cur.fetchone()[0]
            tables.append({'schema': APPROVED_SCHEMA, 'table_name': table_name, 'row_count': row_count})

    return {'schema': APPROVED_SCHEMA, 'tables': tables}


@mcp.tool()
def get_table_schema(table_name: str) -> dict[str, Any]:
    """Return columns, data types, nullability, and primary keys for an approved table."""
    clean_table = _validate_table_name(table_name)
    dsn = _get_analytics_dsn()

    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position;
            """,
            (APPROVED_SCHEMA, clean_table),
        )
        columns = [
            {
                'name': col_name,
                'data_type': data_type,
                'is_nullable': is_nullable == 'YES',
                'default': col_default,
            }
            for col_name, data_type, is_nullable, col_default in cur.fetchall()
        ]

        cur.execute(
            """
            SELECT a.attname
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = ANY(i.indkey)
            WHERE i.indisprimary
              AND n.nspname = %s
              AND c.relname = %s
            ORDER BY array_position(i.indkey, a.attnum);
            """,
            (APPROVED_SCHEMA, clean_table),
        )
        primary_keys = [row[0] for row in cur.fetchall()]

    return {
        'schema': APPROVED_SCHEMA,
        'table_name': clean_table,
        'primary_keys': primary_keys,
        'columns': columns,
    }


@mcp.tool()
def get_table_relationships() -> dict[str, Any]:
    """Return foreign key relationships across approved analytical tables."""
    dsn = _get_analytics_dsn()
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                src_cls.relname AS source_table,
                src_att.attname AS source_column,
                tgt_cls.relname AS target_table,
                tgt_att.attname AS target_column
            FROM pg_constraint con
            JOIN pg_class src_cls ON src_cls.oid = con.conrelid
            JOIN pg_namespace src_ns ON src_ns.oid = src_cls.relnamespace
            JOIN pg_class tgt_cls ON tgt_cls.oid = con.confrelid
            JOIN pg_attribute src_att
              ON src_att.attrelid = src_cls.oid AND src_att.attnum = con.conkey[1]
            JOIN pg_attribute tgt_att
              ON tgt_att.attrelid = tgt_cls.oid AND tgt_att.attnum = con.confkey[1]
            WHERE con.contype = 'f'
              AND src_ns.nspname = %s
            ORDER BY src_cls.relname, src_att.attname;
            """,
            (APPROVED_SCHEMA,),
        )
        relationships = [
            {
                'source_table': src_tbl,
                'source_column': src_col,
                'target_table': tgt_tbl,
                'target_column': tgt_col,
            }
            for src_tbl, src_col, tgt_tbl, tgt_col in cur.fetchall()
            if src_tbl in APPROVED_TABLES and tgt_tbl in APPROVED_TABLES
        ]

    return {'schema': APPROVED_SCHEMA, 'relationships': relationships}


@mcp.tool()
def get_sample_rows(table_name: str, limit: int = 5) -> dict[str, Any]:
    """Fetch a bounded number of sample rows (1-20) from an approved table."""
    clean_table = _validate_table_name(table_name)
    bounded_limit = max(1, min(int(limit), 20))
    dsn = _get_analytics_dsn()

    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            sql.SQL('SELECT * FROM {}.{} LIMIT %s;').format(
                sql.Identifier(APPROVED_SCHEMA),
                sql.Identifier(clean_table),
            ),
            (bounded_limit,),
        )
        columns = [desc.name for desc in cur.description] if cur.description else []
        rows = [
            {col: _serialize_value(val) for col, val in zip(columns, row, strict=True)}
            for row in cur.fetchall()
        ]

    return {
        'schema': APPROVED_SCHEMA,
        'table_name': clean_table,
        'columns': columns,
        'rows': rows,
        'row_count': len(rows),
    }


@mcp.tool()
def execute_readonly_query(
    sql_query: str,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """Validate and execute a read-only SELECT query against the analytics schema."""
    validation = validate_readonly_sql(sql_query, max_rows=max_rows)
    if not validation.is_valid:
        return {
            'success': False,
            'error': validation.error,
            'sql': sql_query,
            'columns': [],
            'rows': [],
            'row_count': 0,
        }

    dsn = _get_analytics_dsn()
    try:
        with psycopg.connect(dsn) as conn, conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '10s';")
            cur.execute(validation.normalized_sql)
            columns = [desc.name for desc in cur.description] if cur.description else []
            rows = [
                {col: _serialize_value(val) for col, val in zip(columns, row, strict=True)}
                for row in cur.fetchall()
            ]
        return {
            'success': True,
            'error': '',
            'sql': validation.normalized_sql,
            'columns': columns,
            'rows': rows,
            'row_count': len(rows),
        }
    except psycopg.Error as exc:
        return {
            'success': False,
            'error': f'Query execution failed: {exc.diag.message_primary or str(exc)}',
            'sql': validation.normalized_sql,
            'columns': [],
            'rows': [],
            'row_count': 0,
        }


@mcp.tool()
def get_database_overview() -> dict[str, Any]:
    """Return a complete overview of approved tables, schemas, and relationships."""
    table_list = list_tables()
    schemas = [get_table_schema(t['table_name']) for t in table_list['tables']]
    relationships = get_table_relationships()
    return {
        'schema': APPROVED_SCHEMA,
        'tables': table_list['tables'],
        'schemas': schemas,
        'relationships': relationships['relationships'],
    }


if __name__ == '__main__':
    mcp.run(transport='stdio')
