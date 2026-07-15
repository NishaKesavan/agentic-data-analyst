from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DistributionBin(BaseModel):
    bin_start: float
    bin_end: float
    count: int
    density: float


class NumericEDA(BaseModel):
    column: str
    count: int
    mean: float | None
    median: float | None
    std: float | None
    variance: float | None
    min: float | None
    max: float | None
    q25: float | None
    q75: float | None
    skewness: float | None
    kurtosis: float | None
    distribution: list[DistributionBin] = Field(default_factory=list)


class CategoryFrequency(BaseModel):
    value: str
    count: int
    percentage: float


class CategoricalEDA(BaseModel):
    column: str
    count: int
    unique_count: int
    mode: str | None
    mode_frequency: int | None
    frequencies: list[CategoryFrequency] = Field(default_factory=list)


class EDAResult(BaseModel):
    file_id: str
    rows: int
    columns: int
    numeric: list[NumericEDA] = Field(default_factory=list)
    categorical: list[CategoricalEDA] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
