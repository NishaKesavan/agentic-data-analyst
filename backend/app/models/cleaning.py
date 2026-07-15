from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


FillNumericStrategy = Literal["none", "mean", "median", "zero"]
FillCategoricalStrategy = Literal["none", "mode", "constant"]


class CleaningConfig(BaseModel):
    """Configurable cleaning operations applied by the Cleaning Agent."""

    coerce_dtypes: bool = Field(
        default=True,
        description="Coerce columns that look numeric/datetime based on the dataset profile",
    )
    drop_duplicates: bool = True
    drop_empty_rows: bool = True
    drop_empty_columns: bool = True
    strip_strings: bool = True
    normalize_column_names: bool = True
    fill_numeric_strategy: FillNumericStrategy = "median"
    fill_categorical_strategy: FillCategoricalStrategy = "mode"
    fill_constant: str = ""
    drop_columns_missing_pct: float | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Drop columns whose missing percentage is at or above this threshold",
    )
    drop_rows_missing_pct: float | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Drop rows whose missing percentage is at or above this threshold",
    )


class TransformationLog(BaseModel):
    step: int
    operation: str
    detail: str
    rows_before: int
    rows_after: int
    columns_before: int
    columns_after: int
    affected_columns: list[str] = Field(default_factory=list)


class CleaningChangeSummary(BaseModel):
    operations_applied: int
    rows_before: int
    rows_after: int
    rows_removed: int
    columns_before: int
    columns_after: int
    columns_removed: list[str] = Field(default_factory=list)
    columns_renamed: dict[str, str] = Field(default_factory=dict)
    missing_cells_before: int
    missing_cells_after: int
    duplicate_rows_removed: int = 0
    notes: list[str] = Field(default_factory=list)


class CleaningResult(BaseModel):
    source_file_id: str
    cleaned_file_id: str
    cleaned_filename: str
    stored_path: str
    rows: int
    columns: list[str]
    transformations: list[TransformationLog]
    change_summary: CleaningChangeSummary
    preview: list[dict[str, Any]] = Field(
        default_factory=list,
        description="First few rows of the cleaned dataset",
    )
