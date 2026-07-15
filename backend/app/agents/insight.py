from __future__ import annotations

import json
from typing import Any

from app.agents.correlation import correlation_agent
from app.agents.outlier import outlier_agent
from app.models.correlation import CorrelationResult
from app.models.dataset import DatasetProfile
from app.models.eda import EDAResult
from app.models.insights import InsightItem, InsightResult
from app.models.outliers import FeatureRelationshipResult, OutlierResult
from app.prompts.insights import INSIGHT_AGENT_SYSTEM
from app.services.dataset_loader import load_dataframe
from app.services.eda import eda_service
from app.services.feature_relationships import feature_relationship_service
from app.services.inspector import dataset_inspector
from app.utils.columns import (
    analysis_target,
    partition_columns,
    primary_measure,
    primary_outcome,
)
from app.utils.llm import complete_json


class InsightAgent:
    """
    Transform statistical outputs into concise, business-focused observations.

    Uses outlier and feature-relationship context to produce tailored recommendations.
    """

    def generate_for_file(self, file_id: str) -> InsightResult:
        dataframe, _path, _encoding = load_dataframe(file_id)
        profile = dataset_inspector.profile_dataframe(dataframe, file_id, file_id)
        eda = eda_service.analyze_dataframe(
            dataframe,
            file_id=file_id,
            profile_types={col.name: col.inferred_type for col in profile.column_profiles},
        )
        correlations = correlation_agent.analyze_dataframe(
            dataframe,
            file_id=file_id,
            roles=correlation_agent._assign_roles(dataframe, profile),
        )
        outliers = outlier_agent.analyze_file(file_id)
        relationships = feature_relationship_service.analyze_file(file_id)
        return self.generate(
            file_id=file_id,
            profile=profile,
            eda=eda,
            correlations=correlations,
            outliers=outliers,
            relationships=relationships,
        )

    def generate(
        self,
        file_id: str,
        profile: DatasetProfile,
        eda: EDAResult,
        correlations: CorrelationResult,
        outliers: OutlierResult | None = None,
        relationships: FeatureRelationshipResult | None = None,
    ) -> InsightResult:
        outliers = outliers or outlier_agent.analyze_file(file_id)
        relationships = relationships or feature_relationship_service.analyze_file(file_id)
        rule_result = self._rule_based(
            file_id, profile, eda, correlations, outliers, relationships
        )
        llm_result = self._try_llm(file_id, profile, eda, correlations, outliers, relationships)

        if llm_result is None:
            return rule_result

        merged_limitations = list(dict.fromkeys(llm_result.limitations + rule_result.limitations))
        anomalies = llm_result.anomalies or rule_result.anomalies
        # Keep tailored recommendations from rules if LLM omitted them
        llm_insights = list(llm_result.insights)
        rule_recs = [item for item in rule_result.insights if item.category == "recommendation"]
        if not any(item.category == "recommendation" for item in llm_insights):
            llm_insights.extend(rule_recs)
        # Prefer rule-based finding-first overview
        rule_overview = next((i for i in rule_result.insights if i.id == "ins_overview"), None)
        if rule_overview:
            llm_insights = [i for i in llm_insights if i.id != "ins_overview" and i.category != "overview"]
            llm_insights.insert(0, rule_overview)

        summary = {
            "insight_count": len(llm_insights or rule_result.insights),
            "anomaly_count": len(anomalies),
            "outlier_columns": outliers.summary.get("columns_with_outliers"),
            "source": "llm_with_rules_fallback",
            **{k: v for k, v in rule_result.summary.items() if k in {"outcome", "measure", "headline", "exec_bullets"}},
        }

        return InsightResult(
            file_id=file_id,
            insights=llm_insights or rule_result.insights,
            anomalies=anomalies,
            limitations=merged_limitations,
            generator="hybrid",
            summary=summary,
        )

    def _try_llm(
        self,
        file_id: str,
        profile: DatasetProfile,
        eda: EDAResult,
        correlations: CorrelationResult,
        outliers: OutlierResult,
        relationships: FeatureRelationshipResult,
    ) -> InsightResult | None:
        payload = {
            "file_id": file_id,
            "profile_summary": profile.summary,
            "eda_summary": eda.summary,
            "numeric": [
                {
                    "column": item.column,
                    "mean": item.mean,
                    "median": item.median,
                    "q25": item.q25,
                    "q75": item.q75,
                    "skewness": item.skewness,
                }
                for item in eda.numeric[:8]
            ],
            "top_associations": correlations.summary.get("top_associations", [])[:8],
            "outliers": [item.model_dump() for item in outliers.columns[:5]],
            "mutual_information": [item.model_dump() for item in relationships.mutual_information[:5]],
            "top_numeric_correlations": relationships.top_numeric_correlations[:5],
        }
        result = complete_json(
            INSIGHT_AGENT_SYSTEM,
            f"Generate manager-ready insights from this analysis JSON:\n{json.dumps(payload, default=str)}",
        )
        if not isinstance(result, dict):
            return None
        insights = self._parse_insights(result.get("insights", []))
        anomalies = self._parse_insights(result.get("anomalies", []), default_category="anomaly")
        limitations = [str(item) for item in result.get("limitations", []) if item]
        if not insights:
            return None
        return InsightResult(
            file_id=file_id,
            insights=insights,
            anomalies=anomalies,
            limitations=limitations,
            generator="llm",
            summary={"insight_count": len(insights), "anomaly_count": len(anomalies)},
        )

    def _rule_based(
        self,
        file_id: str,
        profile: DatasetProfile,
        eda: EDAResult,
        correlations: CorrelationResult,
        outliers: OutlierResult,
        relationships: FeatureRelationshipResult,
    ) -> InsightResult:
        insights: list[InsightItem] = []
        anomalies: list[InsightItem] = []
        limitations = [
            "Findings describe associations in this sample and do not prove causation.",
            "Outlier fences are exploratory (IQR) and should be reviewed with domain context.",
            "Identifiers were excluded from charts and association tests to avoid noise.",
        ]
        parts = partition_columns(profile)
        measure = primary_measure(parts)
        outcome = primary_outcome(parts)
        target = analysis_target(parts)
        skip = set(parts.get("skip") or [])

        # Finding-first overview (not just row counts)
        headline = self._headline(profile, parts, correlations, outliers, target)
        insights.append(
            InsightItem(
                id="ins_overview",
                category="overview",
                severity="info",
                title="Key takeaway",
                statement=headline,
                evidence=(
                    f"outcome={outcome}, measure={measure}, "
                    f"skipped={sorted(skip)[:6]}"
                ),
                confidence="high",
            )
        )

        # Business-friendly skew narrative — only for continuous focus metrics
        focus_numeric = {c for c in [measure] if c}
        for numeric in eda.numeric:
            if numeric.column in skip:
                continue
            if numeric.column in (parts.get("outcomes") or []):
                continue
            # Skip low-cardinality numeric dimensions (e.g. pclass)
            if numeric.column in (parts.get("dimensions") or []):
                continue
            if focus_numeric and numeric.column not in focus_numeric:
                # Keep at most one extra long-tail story beyond the primary measure
                if abs(numeric.skewness or 0) < 1.5:
                    continue
            if numeric.median is None or numeric.mean is None:
                continue
            if numeric.skewness is not None and abs(numeric.skewness) >= 0.8:
                label = numeric.column.replace("_", " ")
                insights.append(
                    InsightItem(
                        id=f"ins_skew_{numeric.column}",
                        category="distribution",
                        severity="info",
                        title=f"{label.title()} has a long-tail shape",
                        statement=(
                            f"About half of all records have {label} at or below {numeric.median:,.2f}, "
                            f"while the average is higher at {numeric.mean:,.2f}. "
                            f"A relatively small set of larger values is pulling the mean upward — "
                            f"useful when setting targets or segmenting high-value cases."
                        ),
                        evidence=(
                            f"median={numeric.median}, mean={numeric.mean}, "
                            f"q25={numeric.q25}, q75={numeric.q75}, skewness={numeric.skewness}"
                        ),
                        confidence="high",
                        related_columns=[numeric.column],
                    )
                )

        # Strong relationships — prioritize pairs involving the analysis target
        ranked_pairs = sorted(
            [
                pair
                for pair in correlations.pairs
                if pair.coefficient is not None
                and abs(pair.coefficient) >= 0.35
                and pair.method in {"pearson", "spearman"}
                and pair.column_a not in skip
                and pair.column_b not in skip
            ],
            key=lambda p: (
                0
                if target and target in {p.column_a, p.column_b}
                else 1,
                -abs(p.coefficient or 0),
            ),
        )
        for pair in ranked_pairs[:6]:
            a = pair.column_a.replace("_", " ")
            b = pair.column_b.replace("_", " ")
            direction = "higher" if pair.coefficient >= 0 else "lower"
            insights.append(
                InsightItem(
                    id=f"ins_rel_{pair.column_a}_{pair.column_b}",
                    category="relationship",
                    severity="positive" if abs(pair.coefficient) >= 0.5 else "info",
                    title=f"{a.title()} moves with {b}",
                    statement=(
                        f"Records with higher {a} tend to show {direction} {b} "
                        f"({pair.strength} association, r={pair.coefficient:.2f}). "
                        f"Treat this as a signal for prioritization, not proof of cause-and-effect."
                    ),
                    evidence=f"method={pair.method}, p={pair.p_value}, n={pair.n_obs}",
                    confidence="high" if pair.significant else "medium",
                    related_columns=[pair.column_a, pair.column_b],
                )
            )

        # Mutual information highlights
        for item in relationships.mutual_information[:3]:
            if item.score <= 0:
                continue
            insights.append(
                InsightItem(
                    id=f"ins_mi_{item.feature}_{item.target}",
                    category="relationship",
                    severity="info",
                    title=f"{item.feature.replace('_', ' ').title()} informs {item.target.replace('_', ' ')}",
                    statement=(
                        f"'{item.feature}' carries useful information about '{item.target}' "
                        f"(mutual information={item.score:.3f}), suggesting it is worth including "
                        f"in segmentation or predictive workflows."
                    ),
                    evidence=f"mutual_information={item.score}",
                    confidence="medium",
                    related_columns=[item.feature, item.target],
                )
            )

        # Outliers as anomalies
        for report in outliers.columns[:4]:
            anomalies.append(
                InsightItem(
                    id=f"anom_outlier_{report.column}",
                    category="anomaly",
                    severity="anomaly",
                    title=f"Unusual {report.column.replace('_', ' ')} values",
                    statement=report.statement
                    + (
                        f" Top values include {', '.join(str(v) for v in report.top_values[:3])}."
                        if report.top_values
                        else ""
                    ),
                    evidence=(
                        f"outlier_count={report.outlier_count}, expected_range={report.expected_range}, "
                        f"fences={report.lower_bound}–{report.upper_bound}"
                    ),
                    confidence="high",
                    related_columns=[report.column],
                )
            )

        # Tailored recommendations from actual findings
        insights.extend(
            self._tailored_recommendations(target or measure, correlations, outliers, relationships)
        )

        bullets = self._exec_bullets(headline, ranked_pairs, outliers, outcome, measure)
        return InsightResult(
            file_id=file_id,
            insights=insights,
            anomalies=anomalies,
            limitations=limitations,
            generator="rules",
            summary={
                "insight_count": len(insights),
                "anomaly_count": len(anomalies),
                "outlier_columns": outliers.summary.get("columns_with_outliers"),
                "outcome": outcome,
                "measure": measure,
                "headline": headline,
                "exec_bullets": bullets,
            },
        )

    def _headline(
        self,
        profile: DatasetProfile,
        parts: dict[str, list[str]],
        correlations: CorrelationResult,
        outliers: OutlierResult,
        target: str | None,
    ) -> str:
        top = None
        for pair in correlations.pairs:
            if pair.coefficient is None or pair.method not in {"pearson", "spearman"}:
                continue
            if target and target not in {pair.column_a, pair.column_b}:
                continue
            if abs(pair.coefficient) < 0.3:
                continue
            top = pair
            break
        if top is None:
            for pair in correlations.pairs:
                if pair.coefficient is not None and abs(pair.coefficient) >= 0.45:
                    top = pair
                    break

        outcome = primary_outcome(parts)
        if top is not None:
            a, b = top.column_a, top.column_b
            other = b if target == a else a if target == b else b
            focus = target or a
            return (
                f"Strongest signal around {focus.replace('_', ' ')}: "
                f"{a} vs {b} ({top.strength}, r={top.coefficient:.2f}). "
                f"Prioritize segments defined by {other.replace('_', ' ')}."
            )
        if outliers.columns:
            col = outliers.columns[0]
            return (
                f"Notable outliers in {col.column}: {col.outlier_count} unusual values "
                f"(expected ~{col.expected_range}) across {profile.rows:,} rows."
            )
        if outcome:
            return (
                f"Dataset supports outcome analysis on '{outcome}' "
                f"({profile.rows:,} rows). Review rate charts by key dimensions."
            )
        return (
            f"Analyzed {profile.rows:,} rows × {profile.columns} columns "
            f"({profile.total_missing_pct:.1f}% missing)."
        )

    @staticmethod
    def _exec_bullets(
        headline: str,
        ranked_pairs: list,
        outliers: OutlierResult,
        outcome: str | None,
        measure: str | None,
    ) -> list[str]:
        bullets = [headline]
        if ranked_pairs:
            pair = ranked_pairs[0]
            bullets.append(
                f"Top association: {pair.column_a} ↔ {pair.column_b} "
                f"(r={pair.coefficient:.2f}, {pair.strength})."
            )
        if outliers.columns:
            col = outliers.columns[0]
            bullets.append(
                f"Anomaly: {col.outlier_count} unusual {col.column} values "
                f"(expected ~{col.expected_range})."
            )
        if outcome and measure:
            bullets.append(f"Analysis focus: outcome={outcome}, measure={measure}.")
        return bullets[:4]

    def _tailored_recommendations(
        self,
        measure: str | None,
        correlations: CorrelationResult,
        outliers: OutlierResult,
        relationships: FeatureRelationshipResult,
    ) -> list[InsightItem]:
        recs: list[InsightItem] = []
        measure_label = (measure or "the primary metric").replace("_", " ")

        strong = [
            pair
            for pair in correlations.pairs
            if pair.coefficient is not None
            and abs(pair.coefficient) >= 0.45
            and pair.method in {"pearson", "spearman"}
        ]
        for pair in strong[:3]:
            driver = pair.column_a if pair.column_b == measure else pair.column_b
            outcome = pair.column_b if pair.column_b == measure else pair.column_a
            if measure and measure not in {pair.column_a, pair.column_b}:
                driver, outcome = pair.column_a, pair.column_b
            direction = "increasing" if (pair.coefficient or 0) >= 0 else "reducing"
            if "discount" in driver.lower() and (pair.coefficient or 0) < 0:
                statement = (
                    f"Evaluate whether discounts are eroding {outcome.replace('_', ' ')} "
                    f"without a clear volume offset (association r={pair.coefficient:.2f}). "
                    f"Test targeted promotions instead of broad discounting."
                )
                title = "Revisit discount strategy"
            elif "price" in driver.lower() and (pair.coefficient or 0) > 0:
                statement = (
                    f"Focus on raising average order value through higher {driver.replace('_', ' ')} "
                    f"tiers or premium products — {driver.replace('_', ' ')} shows a strong positive "
                    f"association with {outcome.replace('_', ' ')} (r={pair.coefficient:.2f})."
                )
                title = "Grow value via premium mix"
            else:
                statement = (
                    f"Prioritize initiatives around {driver.replace('_', ' ')} when aiming to "
                    f"influence {outcome.replace('_', ' ')} ({direction} relationship, "
                    f"r={pair.coefficient:.2f}). Validate with a holdout or experiment first."
                )
                title = f"Act on {driver.replace('_', ' ')} signal"

            recs.append(
                InsightItem(
                    id=f"ins_rec_{pair.column_a}_{pair.column_b}",
                    category="recommendation",
                    severity="positive",
                    title=title,
                    statement=statement,
                    evidence=f"coefficient={pair.coefficient}, method={pair.method}",
                    confidence="medium",
                    related_columns=[pair.column_a, pair.column_b],
                )
            )

        if outliers.columns:
            top = outliers.columns[0]
            recs.append(
                InsightItem(
                    id=f"ins_rec_outlier_{top.column}",
                    category="recommendation",
                    severity="warning",
                    title=f"Investigate high {top.column.replace('_', ' ')} outliers",
                    statement=(
                        f"Review the {top.outlier_count} unusual {top.column.replace('_', ' ')} cases "
                        f"(expected around {top.expected_range}). "
                        f"These may reveal upselling, enterprise, or data-quality opportunities "
                        f"that averages hide."
                    ),
                    evidence=f"top_values={top.top_values[:3]}",
                    confidence="high",
                    related_columns=[top.column],
                )
            )

        if relationships.mutual_information:
            top_mi = relationships.mutual_information[0]
            recs.append(
                InsightItem(
                    id=f"ins_rec_mi_{top_mi.feature}",
                    category="recommendation",
                    severity="info",
                    title=f"Use {top_mi.feature.replace('_', ' ')} in targeting models",
                    statement=(
                        f"'{top_mi.feature}' is among the strongest informational predictors of "
                        f"'{top_mi.target}' in this sample. Include it in segmentation or propensity models, "
                        f"then monitor uplift over a baseline."
                    ),
                    evidence=f"mutual_information={top_mi.score}",
                    confidence="medium",
                    related_columns=[top_mi.feature, top_mi.target],
                )
            )

        if not recs:
            recs.append(
                InsightItem(
                    id="ins_rec_general",
                    category="recommendation",
                    severity="info",
                    title=f"Deepen analysis on {measure_label}",
                    statement=(
                        f"Collect more dimensional attributes around {measure_label} "
                        f"(campaign, cohort, channel) so future runs can produce sharper, "
                        f"testable recommendations."
                    ),
                    evidence="No strong actionable associations above threshold",
                    confidence="low",
                )
            )
        return recs

    def _parse_insights(self, raw_items: Any, default_category: str = "overview") -> list[InsightItem]:
        items: list[InsightItem] = []
        if not isinstance(raw_items, list):
            return items
        for idx, raw in enumerate(raw_items, start=1):
            if not isinstance(raw, dict):
                continue
            try:
                items.append(
                    InsightItem(
                        id=str(raw.get("id") or f"ins_{idx}"),
                        category=raw.get("category") or default_category,  # type: ignore[arg-type]
                        severity=raw.get("severity") or "info",  # type: ignore[arg-type]
                        title=str(raw.get("title") or f"Insight {idx}"),
                        statement=str(raw.get("statement") or ""),
                        evidence=str(raw.get("evidence") or ""),
                        confidence=raw.get("confidence") or "medium",  # type: ignore[arg-type]
                        related_columns=list(raw.get("related_columns") or []),
                    )
                )
            except Exception:
                continue
        return [item for item in items if item.statement]


insight_agent = InsightAgent()
