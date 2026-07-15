from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.models.dataset import ColumnProfile, DatasetProfile, DtypeCategory
from app.services.dataset_loader import load_dataframe


class DatasetInspector:
    """Analyze an uploaded dataset and return a structured profile."""

    def profile_file(self, file_id: str) -> DatasetProfile:
        dataframe, path, _encoding = load_dataframe(file_id)
        return self.profile_dataframe(
            dataframe=dataframe,
            file_id=file_id,
            filename=path.name,
        )

    def profile_dataframe(
        self,
        dataframe: pd.DataFrame,
        file_id: str,
        filename: str,
    ) -> DatasetProfile:
        # Treat blank strings as missing for accurate missing-value metrics
        working = dataframe.copy()
        for column in working.columns:
            if pd.api.types.is_object_dtype(working[column]) or pd.api.types.is_string_dtype(working[column]):
                working[column] = working[column].replace(r"^\s*$", pd.NA, regex=True)

        dataframe = working
        rows, cols = dataframe.shape
        duplicate_rows = int(dataframe.duplicated().sum())
        total_cells = rows * cols if cols else 0
        total_missing = int(dataframe.isna().sum().sum())
        memory_usage = int(dataframe.memory_usage(deep=True).sum())

        column_profiles = [
            self._profile_column(dataframe[column], column)
            for column in dataframe.columns
        ]

        dtype_summary: dict[str, int] = {}
        for profile in column_profiles:
            dtype_summary[profile.inferred_type] = dtype_summary.get(profile.inferred_type, 0) + 1

        numeric_cols = [
            p.name for p in column_profiles if p.inferred_type in {"numeric", "integer", "float"}
        ]
        categorical_cols = [
            p.name for p in column_profiles if p.inferred_type in {"categorical", "text", "boolean"}
        ]

        summary: dict[str, Any] = {
            "shape": {"rows": rows, "columns": cols},
            "completeness_pct": round(100 - ((total_missing / total_cells) * 100), 2) if total_cells else 100.0,
            "has_duplicates": duplicate_rows > 0,
            "numeric_columns": numeric_cols,
            "categorical_columns": categorical_cols,
            "high_missing_columns": [
                p.name for p in column_profiles if p.missing_pct >= 50
            ],
            "constant_columns": [
                p.name for p in column_profiles if p.unique_count <= 1 and rows > 0
            ],
        }

        profile = DatasetProfile(
            file_id=file_id,
            filename=filename,
            rows=rows,
            columns=cols,
            column_names=dataframe.columns.astype(str).tolist(),
            duplicate_rows=duplicate_rows,
            duplicate_pct=round((duplicate_rows / rows) * 100, 2) if rows else 0.0,
            total_missing_cells=total_missing,
            total_missing_pct=round((total_missing / total_cells) * 100, 2) if total_cells else 0.0,
            memory_usage_bytes=memory_usage,
            column_profiles=column_profiles,
            dtype_summary=dtype_summary,
            summary=summary,
        )

        from app.utils.columns import partition_columns

        parts = partition_columns(profile)
        profile.summary["identifier_columns"] = parts["identifiers"]
        profile.summary["noise_columns"] = parts.get("noise") or []
        profile.summary["outcome_columns"] = parts.get("outcomes") or []
        profile.summary["measure_columns"] = parts["measures"]
        profile.summary["dimension_columns"] = parts["dimensions"]
        profile.summary["numeric_columns"] = [
            c for c in numeric_cols if c not in set(parts.get("skip") or [])
        ]
        return profile

    def _profile_column(self, series: pd.Series, name: str) -> ColumnProfile:
        non_null = int(series.notna().sum())
        missing = int(series.isna().sum())
        missing_pct = round((missing / len(series)) * 100, 2) if len(series) else 0.0
        unique_count = int(series.nunique(dropna=True))
        inferred = self._infer_type(series)
        samples = [
            self._json_safe(value)
            for value in series.dropna().head(5).tolist()
        ]

        return ColumnProfile(
            name=str(name),
            dtype=str(series.dtype),
            inferred_type=inferred,
            non_null_count=non_null,
            missing_count=missing,
            missing_pct=missing_pct,
            unique_count=unique_count,
            sample_values=samples,
        )

    def _infer_type(self, series: pd.Series) -> DtypeCategory:
        if pd.api.types.is_bool_dtype(series):
            return "boolean"
        if pd.api.types.is_integer_dtype(series):
            return "integer"
        if pd.api.types.is_float_dtype(series):
            return "float"
        if pd.api.types.is_numeric_dtype(series):
            return "numeric"
        if pd.api.types.is_datetime64_any_dtype(series):
            return "datetime"

        non_null = series.dropna()
        if non_null.empty:
            return "other"

        # Attempt numeric inference for object columns
        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            numeric = pd.to_numeric(non_null.astype(str).str.strip(), errors="coerce")
            if numeric.notna().mean() >= 0.8:
                if (numeric.dropna() % 1 == 0).all():
                    return "integer"
                return "float"

            parsed = pd.to_datetime(non_null.head(50), errors="coerce", utc=False, format="mixed")
            if parsed.notna().mean() >= 0.8:
                return "datetime"
            # Name heuristic for date-like text columns
            if any(token in str(series.name).lower() for token in ("date", "time", "timestamp", "month", "year")):
                parsed_full = pd.to_datetime(non_null.head(200), errors="coerce", utc=False, format="mixed")
                if parsed_full.notna().mean() >= 0.7:
                    return "datetime"

            unique_ratio = non_null.nunique() / len(non_null)
            avg_len = non_null.astype(str).str.len().mean()
            if unique_ratio <= 0.5 and avg_len <= 40:
                return "categorical"
            return "text"

        return "other"

    @staticmethod
    def _json_safe(value: Any) -> Any:
        if value is None or (isinstance(value, float) and np.isnan(value)):
            return None
        if isinstance(value, (np.integer,)):
            return int(value)
        if isinstance(value, (np.floating,)):
            return float(value)
        if isinstance(value, (np.bool_,)):
            return bool(value)
        if hasattr(value, "isoformat"):
            try:
                return value.isoformat()
            except Exception:
                return str(value)
        return value


dataset_inspector = DatasetInspector()
