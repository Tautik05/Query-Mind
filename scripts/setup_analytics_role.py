"""Configure the dedicated read-only PostgreSQL role for QueryMind analytics.

Creates (or updates) the `querymind_analytics` role with:
- USAGE on schema `analytics`
- SELECT-only access to all tables in schema `analytics`
- No access to schema `public` (Django/LangGraph application tables)
- `search_path = analytics`
- `default_transaction_read_only = on`
- `statement_timeout = '10s'`

Usage:
    python scripts/setup_analytics_role.py
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from urllib.parse import quote_plus, urlparse, urlunparse

import psycopg
from dotenv import load_dotenv
from psycopg import sql

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / '.env'
load_dotenv(ENV_PATH)

ROLE_NAME = 'querymind_analytics'


def _build_analytics_url(base_url: str, username: str, password: str) -> str:
    parsed = urlparse(base_url)
    host = parsed.hostname or 'localhost'
    port = f':{parsed.port}' if parsed.port else ''
    netloc = f'{quote_plus(username)}:{quote_plus(password)}@{host}{port}'
    return urlunparse(
        (parsed.scheme, netloc, parsed.path, parsed.params, parsed.query, parsed.fragment)
    )


def _upsert_env_var(env_path: Path, key: str, value: str) -> None:
    lines = env_path.read_text(encoding='utf-8').splitlines() if env_path.exists() else []
    updated = False
    new_lines: list[str] = []
    for line in lines:
        if line.startswith(f'{key}='):
            new_lines.append(f'{key}={value}')
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f'{key}={value}')
    env_path.write_text('\n'.join(new_lines) + '\n', encoding='utf-8')


def setup_analytics_role() -> str:
    """Create or update the read-only analytics role and return its connection URL."""
    database_url = os.environ.get('DATABASE_URL')
    if not database_url:
        raise RuntimeError('DATABASE_URL environment variable is not set.')

    password = os.environ.get('ANALYTICS_ROLE_PASSWORD') or secrets.token_urlsafe(24)

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT 1 FROM pg_roles WHERE rolname = %s;', (ROLE_NAME,))
            exists = cur.fetchone() is not None
            if exists:
                cur.execute(
                    sql.SQL('ALTER ROLE {} WITH LOGIN PASSWORD {};').format(
                        sql.Identifier(ROLE_NAME),
                        sql.Literal(password),
                    )
                )
            else:
                cur.execute(
                    sql.SQL(
                        'CREATE ROLE {} WITH LOGIN PASSWORD {} '
                        'NOSUPERUSER NOCREATEDB NOCREATEROLE;'
                    ).format(
                        sql.Identifier(ROLE_NAME),
                        sql.Literal(password),
                    )
                )

            cur.execute(f'GRANT USAGE ON SCHEMA analytics TO {ROLE_NAME};')
            cur.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO {ROLE_NAME};')
            cur.execute(
                f'ALTER DEFAULT PRIVILEGES IN SCHEMA analytics '
                f'GRANT SELECT ON TABLES TO {ROLE_NAME};'
            )

            cur.execute(f'REVOKE ALL ON SCHEMA public FROM {ROLE_NAME};')
            cur.execute(f'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {ROLE_NAME};')

            cur.execute(f'ALTER ROLE {ROLE_NAME} SET search_path TO analytics;')
            cur.execute(f'ALTER ROLE {ROLE_NAME} SET default_transaction_read_only = on;')
            cur.execute(f"ALTER ROLE {ROLE_NAME} SET statement_timeout = '10s';")

        conn.commit()

    analytics_url = _build_analytics_url(database_url, ROLE_NAME, password)
    _upsert_env_var(ENV_PATH, 'ANALYTICS_DATABASE_URL', analytics_url)
    return analytics_url


def main() -> None:
    setup_analytics_role()
    print(f'Configured read-only role `{ROLE_NAME}` and updated `.env` ANALYTICS_DATABASE_URL.')


if __name__ == '__main__':
    main()
