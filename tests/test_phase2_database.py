import os

import psycopg
import pytest


def _get_analytics_url() -> str:
    url = os.environ.get('ANALYTICS_DATABASE_URL')
    if not url:
        pytest.skip('ANALYTICS_DATABASE_URL is not configured.')
    return url


def test_analytical_tables_seeded_and_queryable() -> None:
    """Verify the read-only analytics role can query all 5 seeded tables."""
    url = _get_analytics_url()
    expected_counts = {
        'categories': 6,
        'products': 36,
        'customers': 250,
        'orders': 3000,
        'order_items': 6759,
    }
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        for table, expected_count in expected_counts.items():
            cur.execute(f'SELECT COUNT(*) FROM {table};')
            count = cur.fetchone()[0]
            assert count == expected_count, f'{table}: expected {expected_count}, got {count}'

        cur.execute(
            'SELECT MIN(order_date), MAX(order_date) FROM analytics.orders;'
        )
        min_date, max_date = cur.fetchone()
        assert min_date.year == 2024
        assert max_date.year == 2026


def test_analytics_role_rejects_write_operations() -> None:
    """Verify the read-only analytics role cannot insert, update, delete, or drop."""
    url = _get_analytics_url()
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        with pytest.raises(psycopg.Error):
            cur.execute(
                "INSERT INTO analytics.categories (category_name) VALUES ('Blocked');"
            )
        conn.rollback()

        with pytest.raises(psycopg.Error):
            cur.execute(
                "UPDATE analytics.categories SET category_name = 'Blocked' WHERE category_id = 1;"
            )
        conn.rollback()

        with pytest.raises(psycopg.Error):
            cur.execute('DELETE FROM analytics.categories WHERE category_id = 1;')
        conn.rollback()

        with pytest.raises(psycopg.Error):
            cur.execute('DROP TABLE analytics.categories;')
        conn.rollback()


def test_analytics_role_cannot_access_django_public_tables() -> None:
    """Verify the analytics role cannot read Django application tables in public."""
    url = _get_analytics_url()
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute('SELECT COUNT(*) FROM public.auth_user;')
        conn.rollback()
