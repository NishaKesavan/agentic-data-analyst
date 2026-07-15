from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.feature_selection import mutual_info_regression

from app.models.outliers import FeatureRelationshipResult, MutualInfoPair
from app.services.dataset_loader import load_dataframe
from app.services.inspector import dataset_inspector
from app.utils.columns import analysis_target, partition_columns, primary_measure


class FeatureRelationshipService:
    """Compute correlation matrix candidates and mutual information vs a target measure."""

    def analyze_file(self, file_id: str) -> FeatureRelationshipResult:
        dataframe, _path, _encoding = load_dataframe(file_id)
        profile = dataset_inspector.profile_dataframe(dataframe, file_id, file_id)
        parts = partition_columns(profile)
        measure_cols = parts["measures"][:8]
        # Include binary outcome in MI feature set when present
        for outcome in parts.get("outcomes") or []:
            if outcome not in measure_cols:
                measure_cols = [outcome, *measure_cols][:9]
        target = analysis_target(parts) or primary_measure(parts)

        top_corrs: list[dict[str, Any]] = []
        if len(measure_cols) >= 2:
            numeric = dataframe[measure_cols].apply(pd.to_numeric, errors="coerce")
            corr = numeric.corr(method="pearson")
            pairs: list[tuple[str, str, float]] = []
            for i, a in enumerate(measure_cols):
                for b in measure_cols[i + 1 :]:
                    value = corr.loc[a, b]
                    if pd.notna(value):
                        pairs.append((a, b, float(value)))
            pairs.sort(key=lambda item: abs(item[2]), reverse=True)
            top_corrs = [
                {"column_a": a, "column_b": b, "pearson": round(coef, 4)}
                for a, b, coef in pairs[:8]
            ]

        mi_pairs: list[MutualInfoPair] = []
        notes: list[str] = []
        if target and target in dataframe.columns:
            y = pd.to_numeric(dataframe[target], errors="coerce")
            feature_frame = pd.DataFrame(index=dataframe.index)
            for col in measure_cols:
                if col == target:
                    continue
                feature_frame[col] = pd.to_numeric(dataframe[col], errors="coerce")
            for col in parts["dimensions"][:6]:
                codes, _ = pd.factorize(dataframe[col].astype(str))
                feature_frame[col] = codes.astype(float)

            feature_frame = feature_frame.replace([np.inf, -np.inf], np.nan)
            valid = feature_frame.join(y.rename("__target")).dropna()
            if len(valid) >= 50 and valid.shape[1] > 1:
                x = valid.drop(columns=["__target"])
                y_clean = valid["__target"]
                try:
                    scores = mutual_info_regression(x, y_clean, random_state=42)
                    ranked = sorted(
                        zip(x.columns.tolist(), scores),
                        key=lambda item: item[1],
                        reverse=True,
                    )
                    mi_pairs = [
                        MutualInfoPair(feature=name, target=target, score=round(float(score), 4))
                        for name, score in ranked[:8]
                    ]
                except Exception as exc:  # noqa: BLE001
                    notes.append(f"Mutual information skipped: {exc}")
            else:
                notes.append("Not enough complete rows for mutual information.")
        else:
            notes.append("No clear target measure found for mutual information.")

        return FeatureRelationshipResult(
            file_id=file_id,
            correlation_heatmap_columns=measure_cols,
            top_numeric_correlations=top_corrs,
            mutual_information=mi_pairs,
            notes=notes,
        )


feature_relationship_service = FeatureRelationshipService()
