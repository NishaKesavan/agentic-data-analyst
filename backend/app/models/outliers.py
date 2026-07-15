from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class OutlierColumnReport(BaseModel):
    column: str
    method: str = "iqr"
    outlier_count: int
    outlier_pct: float
    lower_bound: float
    upper_bound: float
    expected_range: str
    top_values: list[float] = Field(default_factory=list)
    bottom_values: list[float] = Field(default_factory=list)
    statement: str


class OutlierResult(BaseModel):
    file_id: str
    columns: list[OutlierColumnReport] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)


class MutualInfoPair(BaseModel):
    feature: str
    target: str
    score: float


class FeatureRelationshipResult(BaseModel):
    file_id: str
    correlation_heatmap_columns: list[str] = Field(default_factory=list)
    top_numeric_correlations: list[dict[str, Any]] = Field(default_factory=list)
    mutual_information: list[MutualInfoPair] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
