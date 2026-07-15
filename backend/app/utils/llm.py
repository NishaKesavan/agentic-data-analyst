from __future__ import annotations

import json
from typing import Any

from app.core.config import settings
from app.core.tracing import get_traceable

traceable = get_traceable()


def llm_available() -> bool:
    return bool(settings.OPENAI_API_KEY or settings.ANTHROPIC_API_KEY)


@traceable(name="llm_complete_json", run_type="llm")
def complete_json(
    system_prompt: str,
    user_prompt: str,
    *,
    require_viz_flag: bool = False,
) -> dict[str, Any] | list[Any] | None:
    """
    Ask the configured LLM for a JSON response.
    Returns None when no API key is configured or the call fails.
    Traced in LangSmith when LANGCHAIN_TRACING_V2 is enabled.
    """
    if require_viz_flag and not settings.USE_LLM_FOR_VIZ:
        return None
    if not llm_available():
        return None

    try:
        if settings.OPENAI_API_KEY:
            return _openai_json(system_prompt, user_prompt)
        return _anthropic_json(system_prompt, user_prompt)
    except Exception:
        return None


def _openai_json(system_prompt: str, user_prompt: str) -> dict[str, Any] | list[Any]:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(
        model=settings.LLM_MODEL,
        temperature=0,
        api_key=settings.OPENAI_API_KEY,
        model_kwargs={"response_format": {"type": "json_object"}},
    )
    response = llm.invoke(
        [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
    )
    return json.loads(str(response.content))


def _anthropic_json(system_prompt: str, user_prompt: str) -> dict[str, Any] | list[Any]:
    from langchain_anthropic import ChatAnthropic
    from langchain_core.messages import HumanMessage, SystemMessage

    llm = ChatAnthropic(
        model="claude-3-5-sonnet-latest",
        temperature=0,
        api_key=settings.ANTHROPIC_API_KEY,
    )
    response = llm.invoke(
        [
            SystemMessage(content=system_prompt + "\nRespond with valid JSON only."),
            HumanMessage(content=user_prompt),
        ]
    )
    content = str(response.content).strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:].strip()
    return json.loads(content)
