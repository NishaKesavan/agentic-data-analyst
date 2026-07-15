from __future__ import annotations

from functools import lru_cache
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.core.config import settings, normalize_database_url


@lru_cache
def get_engine() -> Engine:
    """Sync SQLAlchemy engine for health checks and future persistence."""
    url = normalize_database_url(settings.DATABASE_URL)
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(url, pool_pre_ping=True, connect_args=connect_args)


def check_database() -> dict[str, Any]:
    """Return connectivity status for the configured DATABASE_URL."""
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        dialect = engine.dialect.name
        return {"ok": True, "dialect": dialect}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
