from __future__ import annotations

import os
from functools import lru_cache

from app.core.config import settings


def configure_langsmith() -> dict[str, str | bool]:
    """
    Configure LangSmith / LangChain tracing from application settings.

    Safe to call multiple times; returns the effective tracing configuration.
    """
    tracing_enabled = bool(settings.LANGCHAIN_TRACING_V2 and settings.LANGCHAIN_API_KEY)

    os.environ["LANGCHAIN_TRACING_V2"] = "true" if tracing_enabled else "false"
    os.environ["LANGSMITH_TRACING"] = "true" if tracing_enabled else "false"
    os.environ["LANGCHAIN_PROJECT"] = settings.LANGCHAIN_PROJECT
    os.environ["LANGSMITH_PROJECT"] = settings.LANGCHAIN_PROJECT

    if settings.LANGCHAIN_API_KEY:
        os.environ["LANGCHAIN_API_KEY"] = settings.LANGCHAIN_API_KEY
        os.environ["LANGSMITH_API_KEY"] = settings.LANGCHAIN_API_KEY

    return {
        "enabled": tracing_enabled,
        "project": settings.LANGCHAIN_PROJECT,
        "has_api_key": bool(settings.LANGCHAIN_API_KEY),
    }


@lru_cache
def get_traceable():
    """Return langsmith.traceable, or a no-op decorator when unavailable."""
    try:
        from langsmith import traceable

        return traceable
    except Exception:  # pragma: no cover
        def _noop(**_kwargs):
            def decorator(fn):
                return fn

            return decorator

        return _noop
