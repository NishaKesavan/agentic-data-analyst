from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SupervisorPlan(BaseModel):
    """High-level analysis plan produced by the supervisor agent."""

    focus: Literal["outcome", "measure", "mixed"] = "mixed"
    outcome_column: str | None = None
    measure_column: str | None = None
    dimension_columns: list[str] = Field(default_factory=list)
    run_cleaning: bool = True
    run_outliers: bool = True
    run_charts: bool = True
    max_charts: int = 6
    skip_stages: list[str] = Field(default_factory=list)
    rationale: str = ""
    next_actions: list[str] = Field(default_factory=list)
    generator: Literal["rules", "llm", "hybrid"] = "rules"
    metadata: dict[str, Any] = Field(default_factory=dict)
