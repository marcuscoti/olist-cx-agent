"""Database access shared by every tool."""
import os
import re
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

ORDER_ID = re.compile(r"[0-9a-f]{32}")


@lru_cache(maxsize=1)
def get_engine():
    return create_engine(
        URL.create(
            "mysql+pymysql",
            username=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            database=os.environ["DB_NAME"],
            query={"charset": "utf8mb4"},
        ),
        pool_pre_ping=True,
    )


def fetch_all(sql: str, **params) -> list[dict]:
    """Run a SELECT with bound parameters and return the rows as dicts."""
    with get_engine().connect() as conn:
        return [dict(row) for row in conn.execute(text(sql), params).mappings()]

def db_error(code: str, message: str) -> dict:
    return {"ok": False, "error": code, "message": message}


def clean_id(order_id: str) -> str | None:
    value = str(order_id).strip().lower()
    return value if ORDER_ID.fullmatch(value) else None


def date_iso(value) -> str | None:
    return value.date().isoformat() if value else None

def execute(sql: str, **params) -> int:
    """Run an INSERT/UPDATE in a transaction and return the affected rows."""
    with get_engine().begin() as conn:
        return conn.execute(text(sql), params).rowcount