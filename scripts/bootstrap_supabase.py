#!/usr/bin/env python3
"""Enable pgvector on Supabase and run Alembic migrations (fresh schema)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import psycopg2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402

EXTENSIONS_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
"""


def main() -> int:
    settings = get_settings()
    try:
        settings.assert_database_configured()
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1

    sync_url = settings.resolved_sync_database_url
    # psycopg2 wants postgresql:// not postgresql+psycopg2://
    dsn = sync_url.replace("postgresql+psycopg2://", "postgresql://", 1)

    print("Connecting to Supabase (direct port 5432)...")
    try:
        conn = psycopg2.connect(dsn)
        conn.autocommit = True
        with conn.cursor() as cur:
            print("Enabling extensions (vector, uuid-ossp)...")
            cur.execute(EXTENSIONS_SQL)
        conn.close()
        print("Extensions OK.")
    except Exception as exc:
        print(f"Failed to connect or enable extensions: {exc}", file=sys.stderr)
        print(
            "\nCheck SUPABASE_DB_PASSWORD in .env and that your IP is allowed "
            "in Supabase → Database → Network.",
            file=sys.stderr,
        )
        return 1

    print("Running alembic upgrade head...")
    env = {**dict(**__import__("os").environ), "SYNC_DATABASE_URL": sync_url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        check=False,
    )
    if result.returncode != 0:
        print("Alembic migration failed.", file=sys.stderr)
        return result.returncode

    print("\nDone. Supabase is ready.")
    print("Next: uvicorn app.main:app --reload --port 8000")
    print("Then register/login and sync PI-360 patents.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
