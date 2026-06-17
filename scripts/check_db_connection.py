"""Test database connectivity using DB_* or DATABASE_URL from the environment."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Project root (/app) — config.py lives here, not under scripts/
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

load_dotenv(override=False)


def main() -> int:
    db_type = (os.getenv('DB_TYPE') or '').strip().lower()

    if db_type == 'mysql':
        import pymysql

        host = os.getenv('DB_HOST', 'localhost')
        port = int(os.getenv('DB_PORT', '3306'))
        user = os.getenv('DB_USER', '')
        password = os.getenv('DB_PASSWORD', '')
        database = os.getenv('DB_NAME', '')

        print(f"Testing MySQL: {user}@{host}:{port}/{database}")
        try:
            conn = pymysql.connect(
                host=host,
                port=port,
                user=user,
                password=password,
                database=database,
                charset='utf8mb4',
                connect_timeout=10,
            )
            with conn.cursor() as cur:
                cur.execute('SELECT 1')
                cur.fetchone()
            conn.close()
        except Exception as exc:
            print(f"FAILED: {exc}")
            return 1

        print("SUCCESS: MySQL connection OK (pymysql)")

        # Same URI path as Flask / flask db upgrade
        from config import build_database_uri
        from sqlalchemy import create_engine, text

        print("Testing SQLAlchemy URI (Flask path)...")
        try:
            engine = create_engine(build_database_uri())
            with engine.connect() as conn:
                conn.execute(text('SELECT 1'))
        except Exception as exc:
            print(f"FAILED SQLAlchemy: {exc}")
            return 1

        print("SUCCESS: SQLAlchemy connection OK")
        return 0

    database_url = os.getenv('DATABASE_URL', '').strip()
    if database_url.startswith(('postgresql:', 'postgres:')):
        import psycopg2

        print(f"Testing PostgreSQL: {database_url.split('@')[-1]}")
        try:
            conn = psycopg2.connect(database_url)
            conn.close()
        except Exception as exc:
            print(f"FAILED: {exc}")
            return 1

        print("SUCCESS: PostgreSQL connection OK")
        return 0

    print("No MySQL (DB_TYPE=mysql) or PostgreSQL (DATABASE_URL) configuration found.")
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
