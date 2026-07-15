from __future__ import annotations

import numpy as np
import pandas as pd

from app.models.outliers import OutlierColumnReport, OutlierResult
from app.services.dataset_loader import load_dataframe
from app.services.inspector import dataset_inspector
from app.utils.columns import is_identifier_column, partition_columns


class OutlierAgent:
    """Detect unusually high/low values in measure columns using IQR fences."""

    IQR_MULTIPLIER = 1.5

    def analyze_file(self, file_id: str) -> OutlierResult:
        dataframe, _path, _encoding = load_dataframe(file_id)
        profile = dataset_inspector.profile_dataframe(dataframe, file_id, file_id)
        parts = partition_columns(profile)
        measure_cols = [
            col
            for col in parts["measures"]
            if not is_identifier_column(
                col,
                unique_count=int(dataframe[col].nunique(dropna=True)),
                rows=len(dataframe),
            )
        ]
        reports: list[OutlierColumnReport] = []

        for column in measure_cols:
            numeric = pd.to_numeric(dataframe[column], errors="coerce").dropna()
            if len(numeric) < 20:
                continue
            q1 = float(numeric.quantile(0.25))
            q3 = float(numeric.quantile(0.75))
            iqr = q3 - q1
            if iqr <= 0:
                continue
            lower = q1 - self.IQR_MULTIPLIER * iqr
            upper = q3 + self.IQR_MULTIPLIER * iqr
            mask = (numeric < lower) | (numeric > upper)
            outliers = numeric[mask]
            if outliers.empty:
                continue
            high = outliers[outliers > upper].sort_values(ascending=False)
            low = outliers[outliers < lower].sort_values()
            count = int(outliers.shape[0])
            pct = round(100 * count / len(numeric), 2)
            statement = (
                f"Detected {count} unusual '{column}' values "
                f"({pct}% of rows). Expected range is roughly "
                f"{q1:.2f}–{q3:.2f} (IQR fences {lower:.2f}–{upper:.2f})."
            )
            if not high.empty:
                statement += f" Top high value: {float(high.iloc[0]):.2f}."
            reports.append(
                OutlierColumnReport(
                    column=column,
                    outlier_count=count,
                    outlier_pct=pct,
                    lower_bound=round(lower, 4),
                    upper_bound=round(upper, 4),
                    expected_range=f"{q1:.2f}–{q3:.2f}",
                    top_values=[round(float(v), 4) for v in high.head(5).tolist()],
                    bottom_values=[round(float(v), 4) for v in low.head(3).tolist()],
                    statement=statement,
                )
            )

        reports.sort(key=lambda item: item.outlier_count, reverse=True)
        return OutlierResult(
            file_id=file_id,
            columns=reports,
            summary={
                "columns_with_outliers": len(reports),
                "total_outlier_flags": int(sum(item.outlier_count for item in reports)),
                "top_column": reports[0].column if reports else None,
            },
        )


outlier_agent = OutlierAgent()
