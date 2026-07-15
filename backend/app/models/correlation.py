from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


CorrelationMethod = Literal["pearson", "spearman", "chi_square"]
VariableRole = Literal["numeric", "ordinal", "categorical"]


class CorrelationPair(BaseModel):
    column_a: str
    column_b: str
    type_a: VariableRole
    type_b: VariableRole
    method: CorrelationMethod
    coefficient: float | None = Field(
        description="Pearson/Spearman r, or Cramer's V for chi-square",
    )
    p_value: float | None = None
    statistic: float | None = Field(
        default=None,
        description="Underlying test statistic when applicable (e.g. chi-square)",
    )
    degrees_of_freedom: int | None = None
    n_obs: int
    significant: bool | None = None
    strength: str
    explanation: str


class CorrelationResult(BaseModel):
    file_id: str
    pairs: list[CorrelationPair]
    matrix: dict[str, dict[str, float | None]] = Field(
        default_factory=dict,
        description="Numeric/ordinal correlation matrix using Pearson/Spearman as selected",
    )
    summary: dict[str, Any] = Field(default_factory=dict)
