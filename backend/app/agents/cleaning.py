from __future__ import annotations

import re
from typing import Any

import pandas as pd

from app.core.config import settings
from app.models.cleaning import (
    CleaningChangeSummary,
    CleaningConfig,
    CleaningResult,
    TransformationLog,
)
from app.models.dataset import DatasetProfile
from app.services.dataset_loader import load_dataframe, save_dataframe
from app.services.inspector import dataset_inspector


class CleaningAgent:
    """
    Apply configurable cleaning operations to a DataFrame using its profile.

    Logs every transformation and returns the cleaned dataset plus a change summary.
    """

    def clean_file(
        self,
        file_id: str,
        config: CleaningConfig | None = None,
        profile: DatasetProfile | None = None,
    ) -> CleaningResult:
        dataframe, path, _encoding = load_dataframe(file_id)
        profile = profile or dataset_inspector.profile_dataframe(
            dataframe=dataframe,
            file_id=file_id,
            filename=path.name,
        )
        cleaned, logs, summary = self.clean_dataframe(dataframe, profile, config)

        cleaned_file_id = f"{file_id}_cleaned"
        extension = path.suffix.lower() if path.suffix.lower() in {".csv", ".xlsx"} else ".csv"
        cleaned_filename = f"{cleaned_file_id}{extension}"
        destination = settings.upload_path / cleaned_filename
        save_dataframe(cleaned, destination)

        preview = cleaned.head(5).where(pd.notnull(cleaned), None).to_dict(orient="records")
        preview = [self._serialize_row(row) for row in preview]

        return CleaningResult(
            source_file_id=file_id,
            cleaned_file_id=cleaned_file_id,
            cleaned_filename=cleaned_filename,
            stored_path=str(destination),
            rows=len(cleaned),
            columns=cleaned.columns.astype(str).tolist(),
            transformations=logs,
            change_summary=summary,
            preview=preview,
        )

    def clean_dataframe(
        self,
        dataframe: pd.DataFrame,
        profile: DatasetProfile,
        config: CleaningConfig | None = None,
    ) -> tuple[pd.DataFrame, list[TransformationLog], CleaningChangeSummary]:
        config = config or CleaningConfig()
        working = dataframe.copy()
        logs: list[TransformationLog] = []
        columns_renamed: dict[str, str] = {}
        columns_removed: list[str] = []
        duplicate_rows_removed = 0
        notes: list[str] = []
        step = 0

        rows_before = len(working)
        columns_before = list(working.columns.astype(str))
        missing_before = int(working.isna().sum().sum())

        inferred = {col.name: col.inferred_type for col in profile.column_profiles}

        def log(operation: str, detail: str, before: pd.DataFrame, after: pd.DataFrame, affected: list[str] | None = None) -> None:
            nonlocal step
            step += 1
            logs.append(
                TransformationLog(
                    step=step,
                    operation=operation,
                    detail=detail,
                    rows_before=len(before),
                    rows_after=len(after),
                    columns_before=before.shape[1],
                    columns_after=after.shape[1],
                    affected_columns=affected or [],
                )
            )

        if config.normalize_column_names:
            before = working
            renaming = {col: self._normalize_column_name(str(col)) for col in working.columns}
            # Ensure uniqueness after normalization
            seen: dict[str, int] = {}
            unique_renaming: dict[str, str] = {}
            for original, normalized in renaming.items():
                if normalized in seen:
                    seen[normalized] += 1
                    unique_renaming[original] = f"{normalized}_{seen[normalized]}"
                else:
                    seen[normalized] = 0
                    unique_renaming[original] = normalized
            working = working.rename(columns=unique_renaming)
            changed = {k: v for k, v in unique_renaming.items() if k != v}
            columns_renamed.update(changed)
            # Keep inferred map aligned
            inferred = {unique_renaming.get(k, k): v for k, v in inferred.items()}
            if changed:
                log(
                    "normalize_column_names",
                    f"Renamed {len(changed)} column(s).",
                    before,
                    working,
                    list(changed.keys()),
                )
            else:
                notes.append("Column names already normalized.")

        if config.strip_strings:
            before = working
            text_like = [
                col
                for col in working.columns
                if inferred.get(str(col), "text") in {"text", "categorical", "other"}
                or pd.api.types.is_object_dtype(working[col])
                or pd.api.types.is_string_dtype(working[col])
            ]
            affected: list[str] = []
            for col in text_like:
                series = working[col]
                if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
                    stripped = series.map(lambda value: value.strip() if isinstance(value, str) else value)
                    if not stripped.equals(series):
                        working[col] = stripped
                        affected.append(str(col))
            if affected:
                log("strip_strings", f"Trimmed whitespace in {len(affected)} column(s).", before, working, affected)

        if config.coerce_dtypes:
            before = working
            affected = []
            for col in list(working.columns):
                col_name = str(col)
                col_type = inferred.get(col_name, "")
                series = working[col]
                if col_type in {"integer", "float", "numeric"} or (
                    (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series))
                    and col_type not in {"datetime", "boolean"}
                ):
                    cleaned = series.map(
                        lambda value: pd.NA
                        if isinstance(value, str) and value.strip() == ""
                        else (value.strip() if isinstance(value, str) else value)
                    )
                    numeric = pd.to_numeric(cleaned, errors="coerce")
                    convertible_ratio = numeric.notna().sum() / max(cleaned.notna().sum(), 1)
                    if convertible_ratio >= 0.8 and numeric.notna().any():
                        working[col] = numeric
                        inferred[col_name] = "float" if col_type == "float" else "numeric"
                        affected.append(col_name)
                        continue

                if col_type == "datetime" and not pd.api.types.is_datetime64_any_dtype(series):
                    parsed = pd.to_datetime(series, errors="coerce")
                    if parsed.notna().any():
                        working[col] = parsed
                        affected.append(col_name)

            if affected:
                log(
                    "coerce_dtypes",
                    f"Coerced dtypes for {len(affected)} column(s) using profile hints.",
                    before,
                    working,
                    affected,
                )

        if config.drop_empty_columns:
            before = working
            empty_cols = [str(col) for col in working.columns if working[col].isna().all()]
            if empty_cols:
                working = working.drop(columns=empty_cols)
                columns_removed.extend(empty_cols)
                for col in empty_cols:
                    inferred.pop(col, None)
                log("drop_empty_columns", f"Dropped {len(empty_cols)} empty column(s).", before, working, empty_cols)

        if config.drop_columns_missing_pct is not None:
            before = working
            threshold = config.drop_columns_missing_pct
            to_drop = [
                str(col)
                for col in working.columns
                if (working[col].isna().mean() * 100) >= threshold
            ]
            if to_drop:
                working = working.drop(columns=to_drop)
                columns_removed.extend(to_drop)
                for col in to_drop:
                    inferred.pop(col, None)
                log(
                    "drop_columns_missing_pct",
                    f"Dropped {len(to_drop)} column(s) with missing_pct >= {threshold}.",
                    before,
                    working,
                    to_drop,
                )

        if config.drop_empty_rows:
            before = working
            working = working.dropna(how="all")
            removed = len(before) - len(working)
            if removed:
                log("drop_empty_rows", f"Removed {removed} fully empty row(s).", before, working)

        if config.drop_rows_missing_pct is not None and working.shape[1] > 0:
            before = working
            threshold = config.drop_rows_missing_pct
            row_missing_pct = working.isna().mean(axis=1) * 100
            working = working.loc[row_missing_pct < threshold].copy()
            removed = len(before) - len(working)
            if removed:
                log(
                    "drop_rows_missing_pct",
                    f"Removed {removed} row(s) with missing_pct >= {threshold}.",
                    before,
                    working,
                )

        if config.drop_duplicates:
            before = working
            working = working.drop_duplicates()
            removed = len(before) - len(working)
            duplicate_rows_removed = removed
            if removed:
                log("drop_duplicates", f"Removed {removed} duplicate row(s).", before, working)

        if config.fill_numeric_strategy != "none":
            before = working
            affected = []
            for col in list(working.columns):
                col_name = str(col)
                col_type = inferred.get(col_name, "")
                if col_type not in {"numeric", "integer", "float"} and not pd.api.types.is_numeric_dtype(working[col]):
                    continue
                if working[col].isna().sum() == 0:
                    continue
                strategy = config.fill_numeric_strategy
                if strategy == "mean":
                    fill_value: Any = working[col].mean()
                elif strategy == "median":
                    fill_value = working[col].median()
                else:
                    fill_value = 0
                working[col] = working[col].fillna(fill_value)
                affected.append(col_name)
            if affected:
                log(
                    "fill_numeric",
                    f"Filled numeric nulls using '{config.fill_numeric_strategy}' in {len(affected)} column(s).",
                    before,
                    working,
                    affected,
                )

        if config.fill_categorical_strategy != "none":
            before = working
            affected = []
            for col in list(working.columns):
                col_name = str(col)
                col_type = inferred.get(col_name, "")
                is_cat_like = col_type in {"categorical", "text", "boolean", "other"} or pd.api.types.is_object_dtype(working[col])
                if not is_cat_like:
                    continue
                if working[col].isna().sum() == 0:
                    continue
                strategy = config.fill_categorical_strategy
                if strategy == "mode":
                    mode = working[col].mode(dropna=True)
                    if mode.empty:
                        continue
                    fill_value = mode.iloc[0]
                else:
                    fill_value = config.fill_constant
                working[col] = working[col].fillna(fill_value)
                affected.append(col_name)
            if affected:
                log(
                    "fill_categorical",
                    f"Filled categorical nulls using '{config.fill_categorical_strategy}' in {len(affected)} column(s).",
                    before,
                    working,
                    affected,
                )

        if not logs:
            notes.append("No cleaning operations changed the dataset with the current config.")

        missing_after = int(working.isna().sum().sum())
        summary = CleaningChangeSummary(
            operations_applied=len(logs),
            rows_before=rows_before,
            rows_after=len(working),
            rows_removed=rows_before - len(working),
            columns_before=len(columns_before),
            columns_after=working.shape[1],
            columns_removed=columns_removed,
            columns_renamed=columns_renamed,
            missing_cells_before=missing_before,
            missing_cells_after=missing_after,
            duplicate_rows_removed=duplicate_rows_removed,
            notes=notes,
        )
        return working.reset_index(drop=True), logs, summary

    @staticmethod
    def _normalize_column_name(name: str) -> str:
        cleaned = name.strip().lower()
        cleaned = re.sub(r"[^\w]+", "_", cleaned, flags=re.UNICODE)
        cleaned = re.sub(r"_+", "_", cleaned).strip("_")
        return cleaned or "column"

    @staticmethod
    def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
        serialized: dict[str, Any] = {}
        for key, value in row.items():
            if hasattr(value, "item"):
                try:
                    value = value.item()
                except Exception:
                    value = str(value)
            if hasattr(value, "isoformat"):
                try:
                    value = value.isoformat()
                except Exception:
                    value = str(value)
            serialized[str(key)] = value
        return serialized


cleaning_agent = CleaningAgent()
