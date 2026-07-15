from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


DtypeCategory = Literal["numeric", "integer", "float", "boolean", "datetime", "categorical", "text", "other"]


class ColumnProfile(BaseModel):
    name: str
    dtype: str
    inferred_type: DtypeCategory
    non_null_count: int
    missing_count: int
    missing_pct: float
    unique_count: int
    sample_values: list[Any] = Field(default_factory=list)


class DatasetProfile(BaseModel):
    file_id: str
    filename: str
    rows: int
    columns: int
    column_names: list[str]
    duplicate_rows: int
    duplicate_pct: float
    total_missing_cells: int
    total_missing_pct: float
    memory_usage_bytes: int
    column_profiles: list[ColumnProfile]
    dtype_summary: dict[str, int]
    summary: dict[str, Any] = Field(
        default_factory=dict,
        description="High-level dataset summary metadata",
    )
