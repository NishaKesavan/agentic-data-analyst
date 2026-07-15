from __future__ import annotations

import json

from app.models.dataset import DatasetProfile
from app.models.visualization import ChartSpec, VisualizationPlan
from app.prompts.visualization import VISUALIZATION_PLANNER_SYSTEM
from app.services.dataset_loader import load_dataframe
from app.services.inspector import dataset_inspector
from app.utils.columns import (
    analysis_target,
    is_rate_target,
    partition_columns,
    primary_measure,
    primary_outcome,
)
from app.utils.llm import complete_json


class VisualizationPlannerAgent:
    """
    Recommend charts that answer the main decision question.

    Prefers outcome rates (e.g. survival by sex/class) when an outcome exists;
    otherwise measure-by-dimension business charts. Skips IDs and noisy text.
    """

    def plan_file(self, file_id: str, max_charts: int = 8) -> VisualizationPlan:
        dataframe, _path, _encoding = load_dataframe(file_id)
        profile = dataset_inspector.profile_dataframe(dataframe, file_id, file_id)
        return self.plan_from_profile(profile, max_charts=max_charts)

    def plan_from_profile(self, profile: DatasetProfile, max_charts: int = 8) -> VisualizationPlan:
        parts = partition_columns(profile)
        llm_plan = self._try_llm_plan(profile, parts, max_charts=max_charts)
        if llm_plan is not None:
            cleaned = self._drop_skip_charts(llm_plan, parts)
            if cleaned.charts:
                return cleaned
        return self._rule_based_plan(profile, parts, max_charts=max_charts)

    def _try_llm_plan(
        self,
        profile: DatasetProfile,
        parts: dict[str, list[str]],
        max_charts: int,
    ) -> VisualizationPlan | None:
        outcome = primary_outcome(parts)
        measure = primary_measure(parts)
        payload = {
            "file_id": profile.file_id,
            "rows": profile.rows,
            "identifiers_to_skip": parts["identifiers"],
            "noise_to_skip": parts.get("noise") or [],
            "outcome": outcome,
            "measures": parts["measures"],
            "dimensions": parts["dimensions"],
            "datetimes": parts["datetimes"],
            "columns": [
                {
                    "name": col.name,
                    "inferred_type": col.inferred_type,
                    "unique_count": col.unique_count,
                    "missing_pct": col.missing_pct,
                    "sample_values": col.sample_values[:3],
                }
                for col in profile.column_profiles
                if col.name not in set(parts.get("skip") or [])
            ],
            "max_charts": max_charts,
            "preferred_questions": (
                [
                    f"What is the average / rate of {outcome} across key dimensions?",
                    f"Which dimensions most separate {outcome}?",
                    f"How does {measure or 'a secondary metric'} relate to {outcome}?",
                ]
                if outcome
                else [
                    "How does the primary measure vary by key dimensions?",
                    "Which factors associate with the primary measure?",
                    "Is there a time trend in the primary measure?",
                ]
            ),
        }
        result = complete_json(
            VISUALIZATION_PLANNER_SYSTEM,
            f"Create a decision-first visualization plan:\n{json.dumps(payload)}",
            require_viz_flag=True,
        )
        if not isinstance(result, dict) or "charts" not in result:
            return None

        charts: list[ChartSpec] = []
        for idx, raw in enumerate(result.get("charts", [])[:max_charts], start=1):
            try:
                chart_type = str(raw.get("chart_type", "bar"))
                charts.append(
                    ChartSpec(
                        chart_id=str(raw.get("chart_id") or f"chart_{idx}"),
                        chart_type=chart_type,  # type: ignore[arg-type]
                        title=str(raw.get("title") or f"Chart {idx}"),
                        x=raw.get("x"),
                        y=raw.get("y"),
                        color=raw.get("color"),
                        aggregation=raw.get("aggregation"),
                        rationale=str(raw.get("rationale") or "LLM-recommended chart."),
                        priority=int(raw.get("priority") or idx),
                        data_columns=list(raw.get("data_columns") or []),
                        params=dict(raw.get("params") or {}),
                    )
                )
            except Exception:
                continue

        if not charts:
            return None

        return VisualizationPlan(
            file_id=profile.file_id,
            charts=charts,
            planner="llm",
            notes=list(result.get("notes") or []),
        )

    def _drop_skip_charts(
        self,
        plan: VisualizationPlan,
        parts: dict[str, list[str]],
    ) -> VisualizationPlan:
        skip = set(parts.get("skip") or parts.get("identifiers") or [])
        filtered = []
        for chart in plan.charts:
            cols = set(chart.data_columns or [])
            cols.update([c for c in [chart.x, chart.y, chart.color] if c])
            if cols & skip:
                continue
            filtered.append(chart)
        return plan.model_copy(update={"charts": filtered})

    def _rule_based_plan(
        self,
        profile: DatasetProfile,
        parts: dict[str, list[str]],
        max_charts: int,
    ) -> VisualizationPlan:
        outcome = primary_outcome(parts)
        measure = primary_measure(parts)
        target = analysis_target(parts)
        dimensions = parts["dimensions"]
        measures = parts["measures"]
        datetimes = parts["datetimes"]
        charts: list[ChartSpec] = []
        notes = [
            "Decision-first planner skipped IDs/noise: "
            f"{', '.join(parts.get('skip') or []) or 'none'}.",
        ]
        if outcome:
            notes.append(f"Primary outcome detected: {outcome} (rate/mean charts preferred).")
        if measure:
            notes.append(f"Primary measure: {measure}.")

        # 1) Outcome rate (or measure total) by dimension
        if target and dimensions:
            agg = "mean" if is_rate_target(target, parts) else "sum"
            label = (
                f"{target.replace('_', ' ').title()} rate"
                if agg == "mean"
                else target.replace("_", " ").title()
            )
            for dim in dimensions[:3]:
                charts.append(
                    ChartSpec(
                        chart_id=f"bar_{target}_by_{dim}",
                        chart_type="bar",
                        title=f"{label} by {dim.replace('_', ' ')}",
                        x=dim,
                        y=target,
                        aggregation=agg,
                        rationale=(
                            f"Shows how {target} differs across {dim} — "
                            "the core segmentation question for this dataset."
                        ),
                        priority=1,
                        data_columns=[dim, target],
                        params={"agg": agg},
                    )
                )

        # 2) Continuous measure vs outcome (box) when both exist
        if outcome and measure and measure != outcome:
            charts.append(
                ChartSpec(
                    chart_id=f"box_{measure}_by_{outcome}",
                    chart_type="box",
                    title=f"{measure.replace('_', ' ').title()} by {outcome.replace('_', ' ')}",
                    x=outcome,
                    y=measure,
                    rationale=(
                        f"Compares the distribution of {measure} across {outcome} levels."
                    ),
                    priority=1,
                    data_columns=[outcome, measure],
                )
            )

        # 3) Primary continuous measure distribution (not binary outcomes)
        dist_col = measure if measure and measure != outcome else None
        if dist_col:
            charts.append(
                ChartSpec(
                    chart_id=f"hist_{dist_col}",
                    chart_type="histogram",
                    title=f"Distribution of {dist_col.replace('_', ' ')}",
                    x=dist_col,
                    rationale=f"Shows whether {dist_col} is concentrated or long-tailed.",
                    priority=2,
                    data_columns=[dist_col],
                    params={"nbins": 30},
                )
            )

        # 4) Relationship scatters for commercial measures
        def add_scatter(x_col: str, y_col: str, why: str) -> None:
            charts.append(
                ChartSpec(
                    chart_id=f"scatter_{x_col}_{y_col}",
                    chart_type="scatter",
                    title=f"{y_col.replace('_', ' ').title()} vs {x_col.replace('_', ' ')}",
                    x=x_col,
                    y=y_col,
                    color=dimensions[0] if dimensions else None,
                    rationale=why,
                    priority=2,
                    data_columns=[x_col, y_col] + ([dimensions[0]] if dimensions else []),
                )
            )

        lower_map = {name.lower(): name for name in measures}
        if measure and not outcome:
            for candidate, reason in [
                ("discount", f"Checks whether discounts associate with {measure}."),
                ("unit_price", f"Shows how pricing relates to {measure}."),
                ("quantity", f"Shows volume contribution to {measure}."),
                ("delivery_days", f"Links delivery performance to {measure}."),
            ]:
                if candidate in lower_map and lower_map[candidate] != measure:
                    add_scatter(lower_map[candidate], measure, reason)
                    if sum(1 for c in charts if c.chart_type == "scatter") >= 2:
                        break

        if (
            "delivery_days" in lower_map
            and "customer_rating" in lower_map
            and sum(1 for c in charts if c.chart_type == "scatter") < 2
        ):
            add_scatter(
                lower_map["delivery_days"],
                lower_map["customer_rating"],
                "Checks whether longer delivery times coincide with lower ratings.",
            )

        # 5) Time trend on continuous measure
        trend_col = measure or (target if target and not is_rate_target(target, parts) else None)
        if datetimes and trend_col:
            charts.append(
                ChartSpec(
                    chart_id=f"line_{datetimes[0]}_{trend_col}",
                    chart_type="line",
                    title=f"Monthly {trend_col.replace('_', ' ')} trend",
                    x=datetimes[0],
                    y=trend_col,
                    aggregation="sum",
                    rationale=f"Tracks how {trend_col} evolves over time.",
                    priority=1,
                    data_columns=[datetimes[0], trend_col],
                    params={"freq": "ME", "agg": "sum"},
                )
            )

        # 6) Heatmap among continuous measures (+ outcome if numeric)
        heat_cols = list(dict.fromkeys([*(measures[:5]), *([outcome] if outcome else [])]))
        if len(heat_cols) >= 3:
            charts.append(
                ChartSpec(
                    chart_id="heatmap_measures",
                    chart_type="heatmap",
                    title="Feature relationship heatmap",
                    rationale="Pairwise relationships among key numeric fields.",
                    priority=3,
                    data_columns=heat_cols[:6],
                    params={"method": "pearson"},
                )
            )

        deduped: list[ChartSpec] = []
        seen: set[str] = set()
        for chart in charts:
            if chart.chart_id in seen:
                continue
            seen.add(chart.chart_id)
            deduped.append(chart)

        return VisualizationPlan(
            file_id=profile.file_id,
            charts=deduped[:max_charts],
            planner="rules",
            notes=notes,
        )


visualization_planner = VisualizationPlannerAgent()
