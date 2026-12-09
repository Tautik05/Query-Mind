"""Read-only analytical database helper service for API endpoints."""

from __future__ import annotations

import os
from typing import Any

import psycopg

from services.sql_safety import APPROVED_SCHEMA, APPROVED_TABLES


def get_analytical_schema_overview() -> dict[str, Any]:
    """Inspect the approved analytical schema using the read-only analytics role."""
    dsn = os.environ.get('ANALYTICS_DATABASE_URL', '').strip()
    if not dsn:
        return {'schema': APPROVED_SCHEMA, 'tables': [], 'relationships': []}

    tables: list[dict[str, Any]] = []
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        for table_name in sorted(APPROVED_TABLES):
            cur.execute(
                """
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_schema = %s AND table_name = %s
                ORDER BY ordinal_position;
                """,
                (APPROVED_SCHEMA, table_name),
            )
            columns = [
                {'name': col, 'data_type': dtype, 'is_nullable': nullable == 'YES'}
                for col, dtype, nullable in cur.fetchall()
            ]
            tables.append({'table_name': table_name, 'columns': columns})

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
            WHERE con.contype = 'f' AND src_ns.nspname = %s
            ORDER BY src_cls.relname, src_att.attname;
            """,
            (APPROVED_SCHEMA,),
        )
        relationships = [
            {
                'source_table': s_tbl,
                'source_column': s_col,
                'target_table': t_tbl,
                'target_column': t_col,
            }
            for s_tbl, s_col, t_tbl, t_col in cur.fetchall()
            if s_tbl in APPROVED_TABLES and t_tbl in APPROVED_TABLES
        ]

    return {
        'schema': APPROVED_SCHEMA,
        'tables': tables,
        'relationships': relationships,
    }


def get_ecommerce_kpis() -> dict[str, Any]:
    """Fetch high-level e-commerce KPIs using the read-only analytics role."""
    dsn = os.environ.get('ANALYTICS_DATABASE_URL', '').strip()
    if not dsn:
        return {}

    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                COALESCE(SUM(total_amount), 0)::FLOAT AS total_revenue,
                COUNT(*)::INT AS total_orders,
                COALESCE(AVG(total_amount), 0)::FLOAT AS avg_order_value
            FROM analytics.orders
            WHERE order_status NOT IN ('cancelled', 'refunded');
            """
        )
        total_revenue, total_orders, avg_order_value = cur.fetchone()

        cur.execute('SELECT COUNT(*)::INT FROM analytics.customers;')
        total_customers = cur.fetchone()[0]

        cur.execute('SELECT COUNT(*)::INT FROM analytics.products;')
        total_products = cur.fetchone()[0]

    return {
        'total_revenue': round(float(total_revenue), 2),
        'total_orders': int(total_orders),
        'avg_order_value': round(float(avg_order_value), 2),
        'total_customers': int(total_customers),
        'total_products': int(total_products),
    }
