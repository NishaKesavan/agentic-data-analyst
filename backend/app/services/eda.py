from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from app.models.eda import (
    CategoricalEDA,
    CategoryFrequency,
    DistributionBin,
    EDAResult,
    NumericEDA,
)
from app.services.dataset_loader import load_dataframe
from app.services.inspector import dataset_inspector
from app.utils.columns import is_identifier_column, is_noise_column
from app.models.dataset import ColumnProfile


class EDAService:
    """Compute descriptive statistics for numeric and categorical columns."""

    MAX_CATEGORY_LEVELS = 30
    HISTOGRAM_BINS = 20

    def analyze_file(self, file_id: str) -> EDAResult:
        dataframe, _path, _encoding = load_dataframe(file_id)
        profile = dataset_inspector.profile_dataframe(dataframe, file_id, file_id)
        return self.analyze_dataframe(dataframe, file_id=file_id, profile_types=self._type_map(profile))

    def analyze_dataframe(
        self,
        dataframe: pd.DataFrame,
        file_id: str,
        profile_types: dict[str, str] | None = None,
    ) -> EDAResult:
        working = self._prepare(dataframe)
        type_map = profile_types or {}

        numeric_results: list[NumericEDA] = []
        categorical_results: list[CategoricalEDA] = []

        for column in working.columns:
            series = working[column]
            inferred = type_map.get(str(column), self._fallback_type(series))
            unique_count = int(series.nunique(dropna=True))
            if is_identifier_column(
                str(column),
                unique_count=unique_count,
                rows=len(working),
            ):
                continue
            stub = ColumnProfile(
                name=str(column),
                dtype=str(series.dtype),
                inferred_type=inferred,  # type: ignore[arg-type]
                non_null_count=int(series.notna().sum()),
                missing_count=int(series.isna().sum()),
                missing_pct=0.0,
                unique_count=unique_count,
                sample_values=[],
            )
            if is_noise_column(stub, len(working)):
                continue

            if inferred in {"numeric", "integer", "float"} or pd.api.types.is_numeric_dtype(series):
                numeric = pd.to_numeric(series, errors="coerce")
                numeric_results.append(self._numeric_eda(str(column), numeric))
            elif inferred in {"categorical", "text", "boolean"} or pd.api.types.is_object_dtype(series):
                categorical_results.append(self._categorical_eda(str(column), series))
            elif inferred == "datetime" or pd.api.types.is_datetime64_any_dtype(series):
                # Datetime summarized via derived ordinal for distribution context
                categorical_results.append(
                    self._categorical_eda(str(column), series.astype(str))
                )

        return EDAResult(
            file_id=file_id,
            rows=len(working),
            columns=working.shape[1],
            numeric=numeric_results,
            categorical=categorical_results,
            summary={
                "numeric_column_count": len(numeric_results),
                "categorical_column_count": len(categorical_results),
                "skewed_columns": [
                    item.column
                    for item in numeric_results
                    if item.skewness is not None and abs(item.skewness) >= 1
                ],
                "high_cardinality_categoricals": [
                    item.column
                    for item in categorical_results
                    if item.unique_count > 20
                ],
            },
        )

    def _numeric_eda(self, column: str, series: pd.Series) -> NumericEDA:
        clean = series.dropna()
        count = int(clean.shape[0])
        if count == 0:
            return NumericEDA(
                column=column,
                count=0,
                mean=None,
                median=None,
                std=None,
                variance=None,
                min=None,
                max=None,
                q25=None,
                q75=None,
                skewness=None,
                kurtosis=None,
                distribution=[],
            )

        values = clean.astype(float)
        skewness = float(stats.skew(values, bias=False)) if count > 2 else None
        kurtosis = float(stats.kurtosis(values, bias=False, fisher=True)) if count > 3 else None

        return NumericEDA(
            column=column,
            count=count,
            mean=self._f(values.mean()),
            median=self._f(values.median()),
            std=self._f(values.std(ddof=1)) if count > 1 else None,
            variance=self._f(values.var(ddof=1)) if count > 1 else None,
            min=self._f(values.min()),
            max=self._f(values.max()),
            q25=self._f(values.quantile(0.25)),
            q75=self._f(values.quantile(0.75)),
            skewness=self._f(skewness) if skewness is not None and math.isfinite(skewness) else None,
            kurtosis=self._f(kurtosis) if kurtosis is not None and math.isfinite(kurtosis) else None,
            distribution=self._histogram(values),
        )

    def _categorical_eda(self, column: str, series: pd.Series) -> CategoricalEDA:
        clean = series.dropna().astype(str)
        count = int(clean.shape[0])
        if count == 0:
            return CategoricalEDA(
                column=column,
                count=0,
                unique_count=0,
                mode=None,
                mode_frequency=None,
                frequencies=[],
            )

        value_counts = clean.value_counts().head(self.MAX_CATEGORY_LEVELS)
        frequencies = [
            CategoryFrequency(
                value=str(index),
                count=int(value),
                percentage=round((int(value) / count) * 100, 2),
            )
            for index, value in value_counts.items()
        ]
        mode_value = str(value_counts.index[0])
        mode_frequency = int(value_counts.iloc[0])

        return CategoricalEDA(
            column=column,
            count=count,
            unique_count=int(clean.nunique()),
            mode=mode_value,
            mode_frequency=mode_frequency,
            frequencies=frequencies,
        )

    def _histogram(self, values: pd.Series) -> list[DistributionBin]:
        if values.nunique() <= 1:
            value = float(values.iloc[0])
            return [
                DistributionBin(bin_start=value, bin_end=value, count=int(len(values)), density=1.0)
            ]

        counts, edges = np.histogram(values, bins=min(self.HISTOGRAM_BINS, max(values.nunique(), 2)))
        total = max(int(counts.sum()), 1)
        bins: list[DistributionBin] = []
        for idx, count in enumerate(counts):
            bins.append(
                DistributionBin(
                    bin_start=self._f(float(edges[idx])) or 0.0,
                    bin_end=self._f(float(edges[idx + 1])) or 0.0,
                    count=int(count),
                    density=round(int(count) / total, 4),
                )
            )
        return bins

    @staticmethod
    def _prepare(dataframe: pd.DataFrame) -> pd.DataFrame:
        working = dataframe.copy()
        for column in working.columns:
            if pd.api.types.is_object_dtype(working[column]) or pd.api.types.is_string_dtype(working[column]):
                working[column] = working[column].replace(r"^\s*$", pd.NA, regex=True)
        return working

    @staticmethod
    def _type_map(profile: Any) -> dict[str, str]:
        return {col.name: col.inferred_type for col in profile.column_profiles}

    @staticmethod
    def _fallback_type(series: pd.Series) -> str:
        if pd.api.types.is_numeric_dtype(series):
            return "numeric"
        if pd.api.types.is_bool_dtype(series):
            return "boolean"
        if pd.api.types.is_datetime64_any_dtype(series):
            return "datetime"
        return "categorical"

    @staticmethod
    def _f(value: Any) -> float | None:
        if value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(number):
            return None
        return round(number, 6)


eda_service = EDAService()
