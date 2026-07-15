from __future__ import annotations

from itertools import combinations
from typing import Literal

import numpy as np
import pandas as pd
from scipy import stats

from app.models.correlation import CorrelationPair, CorrelationResult, VariableRole
from app.services.dataset_loader import load_dataframe
from app.services.inspector import dataset_inspector
from app.utils.columns import is_identifier_column

VariableRoleName = VariableRole


class CorrelationAgent:
    """
    Select and run appropriate association tests:
    - numeric vs numeric -> Pearson
    - numeric vs ordinal -> Spearman
    - categorical pairs (or categorical vs anything non-numeric) -> Chi-square (+ Cramer's V)
    """

    ALPHA = 0.05
    ORDINAL_MAX_UNIQUE = 12

    def analyze_file(self, file_id: str, max_pairs: int = 50) -> CorrelationResult:
        dataframe, _path, _encoding = load_dataframe(file_id)
        profile = dataset_inspector.profile_dataframe(dataframe, file_id, file_id)
        roles = self._assign_roles(dataframe, profile)
        return self.analyze_dataframe(dataframe, file_id=file_id, roles=roles, max_pairs=max_pairs)

    def analyze_dataframe(
        self,
        dataframe: pd.DataFrame,
        file_id: str,
        roles: dict[str, VariableRoleName],
        max_pairs: int = 50,
    ) -> CorrelationResult:
        columns = [str(col) for col in dataframe.columns if str(col) in roles]
        pairs: list[CorrelationPair] = []

        for col_a, col_b in combinations(columns, 2):
            pair = self._analyze_pair(dataframe, col_a, col_b, roles[col_a], roles[col_b])
            if pair is not None:
                pairs.append(pair)

        # Prefer continuous associations, then significance, then effect size
        pairs.sort(
            key=lambda item: (
                0 if item.method in {"pearson", "spearman"} else 1,
                0 if item.significant else 1,
                -abs(item.coefficient or 0.0),
            )
        )
        pairs = pairs[:max_pairs]

        matrix = self._build_matrix(dataframe, roles)
        significant = [pair for pair in pairs if pair.significant]

        return CorrelationResult(
            file_id=file_id,
            pairs=pairs,
            matrix=matrix,
            summary={
                "pair_count": len(pairs),
                "significant_count": len(significant),
                "methods_used": sorted({pair.method for pair in pairs}),
                "top_associations": [
                    {
                        "columns": [pair.column_a, pair.column_b],
                        "method": pair.method,
                        "coefficient": pair.coefficient,
                        "explanation": pair.explanation,
                    }
                    for pair in pairs[:5]
                ],
                "variable_roles": roles,
            },
        )

    def _analyze_pair(
        self,
        dataframe: pd.DataFrame,
        col_a: str,
        col_b: str,
        role_a: VariableRoleName,
        role_b: VariableRoleName,
    ) -> CorrelationPair | None:
        method = self._select_method(role_a, role_b)

        if method == "pearson":
            return self._pearson(dataframe, col_a, col_b, role_a, role_b)
        if method == "spearman":
            return self._spearman(dataframe, col_a, col_b, role_a, role_b)
        return self._chi_square(dataframe, col_a, col_b, role_a, role_b)

    @staticmethod
    def _select_method(role_a: VariableRoleName, role_b: VariableRoleName) -> Literal["pearson", "spearman", "chi_square"]:
        roles = {role_a, role_b}
        if roles == {"numeric"}:
            return "pearson"
        if "categorical" in roles and "numeric" not in roles and "ordinal" not in roles:
            return "chi_square"
        if roles == {"categorical"}:
            return "chi_square"
        if "categorical" in roles:
            # categorical vs numeric/ordinal -> chi-square on binned / as-is categories
            return "chi_square"
        # numeric vs ordinal, ordinal vs ordinal
        return "spearman"

    def _pearson(
        self,
        dataframe: pd.DataFrame,
        col_a: str,
        col_b: str,
        role_a: VariableRoleName,
        role_b: VariableRoleName,
    ) -> CorrelationPair | None:
        x = pd.to_numeric(dataframe[col_a], errors="coerce")
        y = pd.to_numeric(dataframe[col_b], errors="coerce")
        valid = pd.concat([x, y], axis=1).dropna()
        if len(valid) < 3:
            return None
        if valid.iloc[:, 0].nunique() < 2 or valid.iloc[:, 1].nunique() < 2:
            return None

        coef, p_value = stats.pearsonr(valid.iloc[:, 0], valid.iloc[:, 1])
        strength = self._strength(abs(coef))
        significant = bool(p_value < self.ALPHA)
        direction = "positive" if coef >= 0 else "negative"
        explanation = (
            f"Pearson correlation between numeric columns '{col_a}' and '{col_b}' is "
            f"{coef:.3f} ({strength} {direction}). "
            f"{'Statistically significant' if significant else 'Not statistically significant'} "
            f"at alpha={self.ALPHA} (p={p_value:.4g})."
        )
        return CorrelationPair(
            column_a=col_a,
            column_b=col_b,
            type_a=role_a,
            type_b=role_b,
            method="pearson",
            coefficient=round(float(coef), 6),
            p_value=float(p_value),
            statistic=round(float(coef), 6),
            n_obs=len(valid),
            significant=significant,
            strength=strength,
            explanation=explanation,
        )

    def _spearman(
        self,
        dataframe: pd.DataFrame,
        col_a: str,
        col_b: str,
        role_a: VariableRoleName,
        role_b: VariableRoleName,
    ) -> CorrelationPair | None:
        x = self._to_ranked_series(dataframe[col_a], role_a)
        y = self._to_ranked_series(dataframe[col_b], role_b)
        valid = pd.concat([x, y], axis=1).dropna()
        if len(valid) < 3:
            return None
        if valid.iloc[:, 0].nunique() < 2 or valid.iloc[:, 1].nunique() < 2:
            return None

        coef, p_value = stats.spearmanr(valid.iloc[:, 0], valid.iloc[:, 1])
        if np.isnan(coef) or np.isnan(p_value):
            return None

        strength = self._strength(abs(coef))
        significant = bool(p_value < self.ALPHA)
        direction = "positive" if coef >= 0 else "negative"
        explanation = (
            f"Spearman rank correlation between '{col_a}' ({role_a}) and '{col_b}' ({role_b}) is "
            f"{coef:.3f} ({strength} {direction} monotonic association). "
            f"{'Significant' if significant else 'Not significant'} at alpha={self.ALPHA} (p={p_value:.4g})."
        )
        return CorrelationPair(
            column_a=col_a,
            column_b=col_b,
            type_a=role_a,
            type_b=role_b,
            method="spearman",
            coefficient=round(float(coef), 6),
            p_value=float(p_value),
            statistic=round(float(coef), 6),
            n_obs=len(valid),
            significant=significant,
            strength=strength,
            explanation=explanation,
        )

    def _chi_square(
        self,
        dataframe: pd.DataFrame,
        col_a: str,
        col_b: str,
        role_a: VariableRoleName,
        role_b: VariableRoleName,
    ) -> CorrelationPair | None:
        a = self._to_category_series(dataframe[col_a], role_a)
        b = self._to_category_series(dataframe[col_b], role_b)
        valid = pd.concat([a, b], axis=1).dropna()
        if len(valid) < 5:
            return None

        contingency = pd.crosstab(valid.iloc[:, 0], valid.iloc[:, 1])
        if contingency.shape[0] < 2 or contingency.shape[1] < 2:
            return None

        chi2, p_value, dof, _expected = stats.chi2_contingency(contingency)
        cramers_v = self._cramers_v(chi2, contingency)
        strength = self._strength(cramers_v)
        significant = bool(p_value < self.ALPHA)
        explanation = (
            f"Chi-square test of independence for '{col_a}' and '{col_b}' yields "
            f"chi2={chi2:.3f} (df={dof}), Cramer's V={cramers_v:.3f} ({strength} association). "
            f"{'Variables appear dependent' if significant else 'No significant dependence detected'} "
            f"at alpha={self.ALPHA} (p={p_value:.4g})."
        )
        return CorrelationPair(
            column_a=col_a,
            column_b=col_b,
            type_a=role_a,
            type_b=role_b,
            method="chi_square",
            coefficient=round(float(cramers_v), 6),
            p_value=float(p_value),
            statistic=round(float(chi2), 6),
            degrees_of_freedom=int(dof),
            n_obs=len(valid),
            significant=significant,
            strength=strength,
            explanation=explanation,
        )

    def _build_matrix(
        self,
        dataframe: pd.DataFrame,
        roles: dict[str, VariableRoleName],
    ) -> dict[str, dict[str, float | None]]:
        ordered_cols = [
            col for col, role in roles.items() if role in {"numeric", "ordinal"}
        ]
        matrix: dict[str, dict[str, float | None]] = {col: {} for col in ordered_cols}
        for col_a in ordered_cols:
            for col_b in ordered_cols:
                if col_a == col_b:
                    matrix[col_a][col_b] = 1.0
                    continue
                role_a, role_b = roles[col_a], roles[col_b]
                method = self._select_method(role_a, role_b)
                if method == "pearson":
                    pair = self._pearson(dataframe, col_a, col_b, role_a, role_b)
                elif method == "spearman":
                    pair = self._spearman(dataframe, col_a, col_b, role_a, role_b)
                else:
                    pair = None
                matrix[col_a][col_b] = pair.coefficient if pair else None
        return matrix

    def _assign_roles(self, dataframe: pd.DataFrame, profile: object) -> dict[str, VariableRoleName]:
        type_map = {col.name: col.inferred_type for col in profile.column_profiles}  # type: ignore[attr-defined]
        unique_map = {col.name: col.unique_count for col in profile.column_profiles}  # type: ignore[attr-defined]
        roles: dict[str, VariableRoleName] = {}
        n_rows = max(len(dataframe), 1)

        for column in dataframe.columns:
            name = str(column)
            inferred = type_map.get(name, "other")
            unique_count = int(unique_map.get(name, dataframe[column].nunique(dropna=True)))

            # Skip identifier columns — they produce meaningless associations.
            if is_identifier_column(name, unique_count=unique_count, rows=n_rows):
                continue

            is_numeric_like = inferred in {"numeric", "integer", "float"} or pd.api.types.is_numeric_dtype(
                dataframe[column]
            )
            if is_numeric_like:
                # Low-cardinality integers behave like ordinals; continuous numerics stay numeric
                if (
                    inferred == "integer"
                    and 2 <= unique_count <= self.ORDINAL_MAX_UNIQUE
                    and unique_count <= max(4, int(n_rows * 0.35))
                ):
                    roles[name] = "ordinal"
                else:
                    roles[name] = "numeric"
            elif inferred in {"categorical", "boolean"}:
                roles[name] = "categorical"
            elif inferred == "text" and unique_count <= self.ORDINAL_MAX_UNIQUE:
                roles[name] = "categorical"
            elif inferred == "datetime":
                roles[name] = "ordinal"
        return roles

    def _to_ranked_series(self, series: pd.Series, role: VariableRoleName) -> pd.Series:
        if role == "numeric" or pd.api.types.is_numeric_dtype(series):
            return pd.to_numeric(series, errors="coerce")
        if pd.api.types.is_datetime64_any_dtype(series):
            return series.astype("int64", errors="ignore")
        as_str = series.astype(str)
        codes, _uniques = pd.factorize(as_str, sort=True)
        ranked = pd.Series(codes, index=series.index).astype(float)
        ranked = ranked.mask(series.isna())
        return ranked

    def _to_category_series(self, series: pd.Series, role: VariableRoleName) -> pd.Series:
        if role == "numeric" or pd.api.types.is_numeric_dtype(series):
            numeric = pd.to_numeric(series, errors="coerce")
            # Always bin continuous numerics for chi-square pairing with categoricals
            if numeric.nunique(dropna=True) > 5:
                try:
                    return pd.qcut(numeric, q=min(4, numeric.nunique(dropna=True)), duplicates="drop").astype(str)
                except ValueError:
                    return numeric.round(2).astype(str)
            return numeric.astype(str)
        return series.astype(str)

    @staticmethod
    def _cramers_v(chi2: float, contingency: pd.DataFrame) -> float:
        n = contingency.to_numpy().sum()
        if n == 0:
            return 0.0
        min_dim = min(contingency.shape[0] - 1, contingency.shape[1] - 1)
        if min_dim <= 0:
            return 0.0
        return float(np.sqrt((chi2 / n) / min_dim))

    @staticmethod
    def _strength(abs_coef: float) -> str:
        value = abs(abs_coef)
        if value < 0.1:
            return "negligible"
        if value < 0.3:
            return "weak"
        if value < 0.5:
            return "moderate"
        if value < 0.7:
            return "strong"
        return "very strong"


correlation_agent = CorrelationAgent()
