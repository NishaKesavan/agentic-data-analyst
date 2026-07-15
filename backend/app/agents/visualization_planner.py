from __future__ import annotations

import json

from app.models.dataset import DatasetProfile
from app.models.visualization import ChartSpec, VisualizationPlan
from app.prompts.visualization import VISUALIZATION_PLANNER_SYSTEM
from app.services.dataset_loader import load_dataframe
from app.services.inspector import dataset_inspector
from app.utils.columns import partition_columns, primary_measure
from app.utils.llm import complete_json


class VisualizationPlannerAgent:
    """
    Recommend charts that answer business questions.

    Skips identifier columns and prioritizes measure-by-dimension views,
    relationship scatters, trends, and correlation heatmaps.
    """

    def plan_file(self, file_id: str, max_charts: int = 8) -> VisualizationPlan:
        dataframe, _path, _encoding = load_dataframe(file_id)
        profile = dataset_inspector.profile_dataframe(dataframe, file_id, file_id)
        return self.plan_from_profile(profile, max_charts=max_charts)

    def plan_from_profile(self, profile: DatasetProfile, max_charts: int = 8) -> VisualizationPlan:
        parts = partition_columns(profile)
        llm_plan = self._try_llm_plan(profile, parts, max_charts=max_charts)
        if llm_plan is not None:
            cleaned = self._drop_identifier_charts(llm_plan, parts)
            if cleaned.charts:
                return cleaned
        return self._rule_based_plan(profile, parts, max_charts=max_charts)

    def _try_llm_plan(
        self,
        profile: DatasetProfile,
        parts: dict[str, list[str]],
        max_charts: int,
    ) -> VisualizationPlan | None:
        payload = {
            "file_id": profile.file_id,
            "rows": profile.rows,
            "identifiers_to_skip": parts["identifiers"],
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
                if col.name not in parts["identifiers"]
            ],
            "max_charts": max_charts,
            "preferred_questions": [
                "How does the primary measure vary by key dimensions?",
                "Which factors associate with the primary measure?",
                "Is there a time trend in the primary measure?",
                "Where are outliers or unusual distributions in the primary measure?",
            ],
        }
        result = complete_json(
            VISUALIZATION_PLANNER_SYSTEM,
            f"Create a business-first visualization plan:\n{json.dumps(payload)}",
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

    def _drop_identifier_charts(
        self,
        plan: VisualizationPlan,
        parts: dict[str, list[str]],
    ) -> VisualizationPlan:
        identifiers = set(parts["identifiers"])
        filtered = []
        for chart in plan.charts:
            cols = set(chart.data_columns or [])
            cols.update([c for c in [chart.x, chart.y, chart.color] if c])
            if cols & identifiers:
                continue
            filtered.append(chart)
        return plan.model_copy(update={"charts": filtered})

    def _rule_based_plan(
        self,
        profile: DatasetProfile,
        parts: dict[str, list[str]],
        max_charts: int,
    ) -> VisualizationPlan:
        measure = primary_measure(parts)
        dimensions = parts["dimensions"]
        measures = parts["measures"]
        datetimes = parts["datetimes"]
        charts: list[ChartSpec] = []
        notes = [
            "Business-first planner: skipped identifier columns "
            f"({', '.join(parts['identifiers']) or 'none'}).",
        ]

        # 1) Measure by each key dimension (the charts managers actually use)
        if measure and dimensions:
            for dim in dimensions[:3]:
                charts.append(
                    ChartSpec(
                        chart_id=f"bar_{measure}_by_{dim}",
                        chart_type="bar",
                        title=f"{measure.replace('_', ' ').title()} by {dim.replace('_', ' ')}",
                        x=dim,
                        y=measure,
                        aggregation="sum",
                        rationale=(
                            f"Answers: how does total {measure} differ across {dim}? "
                            "This is typically more actionable than plotting IDs."
                        ),
                        priority=1,
                        data_columns=[dim, measure],
                        params={"agg": "sum"},
                    )
                )

        # 2) Key measure distribution (once)
        if measure:
            charts.append(
                ChartSpec(
                    chart_id=f"hist_{measure}",
                    chart_type="histogram",
                    title=f"Distribution of {measure.replace('_', ' ')}",
                    x=measure,
                    rationale=(
                        f"Shows whether {measure} is concentrated or long-tailed — "
                        "useful for pricing and AOV decisions."
                    ),
                    priority=2,
                    data_columns=[measure],
                    params={"nbins": 30},
                )
            )

        # 3) Important pairwise relationships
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
                    priority=1,
                    data_columns=[x_col, y_col] + ([dimensions[0]] if dimensions else []),
                )
            )

        lower_map = {name.lower(): name for name in measures}
        if measure:
            for candidate, reason in [
                ("discount", f"Checks whether discounts are associated with lower or higher {measure}."),
                ("unit_price", f"Shows how pricing relates to {measure}."),
                ("quantity", f"Shows volume contribution to {measure}."),
                ("delivery_days", f"Links delivery performance to {measure}."),
            ]:
                if candidate in lower_map and lower_map[candidate] != measure:
                    add_scatter(lower_map[candidate], measure, reason)
                    if sum(1 for c in charts if c.chart_type == "scatter") >= 2:
                        break

        # Prefer delivery vs rating as the second relationship chart when present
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
        elif "delivery_days" in lower_map and "customer_rating" in lower_map:
            # Replace the weaker second scatter with delivery vs rating
            scatters = [c for c in charts if c.chart_type == "scatter"]
            if len(scatters) >= 2 and not any(
                c.y == lower_map["customer_rating"] for c in scatters
            ):
                charts = [c for c in charts if c.chart_id != scatters[-1].chart_id]
                add_scatter(
                    lower_map["delivery_days"],
                    lower_map["customer_rating"],
                    "Checks whether longer delivery times coincide with lower ratings.",
                )

        # 4) Time trend
        if datetimes and measure:
            charts.append(
                ChartSpec(
                    chart_id=f"line_{datetimes[0]}_{measure}",
                    chart_type="line",
                    title=f"Monthly {measure.replace('_', ' ')} trend",
                    x=datetimes[0],
                    y=measure,
                    aggregation="sum",
                    rationale=f"Tracks how {measure} evolves over time for planning and seasonality checks.",
                    priority=1,
                    data_columns=[datetimes[0], measure],
                    params={"freq": "ME", "agg": "sum"},
                )
            )
        else:
            # order_date may still be typed as text — try name heuristics
            for col in profile.column_profiles:
                lowered = col.name.lower()
                if "date" in lowered or "time" in lowered:
                    if measure and col.name not in parts["identifiers"]:
                        charts.append(
                            ChartSpec(
                                chart_id=f"line_{col.name}_{measure}",
                                chart_type="line",
                                title=f"Monthly {measure.replace('_', ' ')} trend",
                                x=col.name,
                                y=measure,
                                aggregation="sum",
                                rationale=f"Uses '{col.name}' as a time axis for {measure} trend analysis.",
                                priority=1,
                                data_columns=[col.name, measure],
                                params={"freq": "ME", "agg": "sum"},
                            )
                        )
                        break

        # 5) Correlation heatmap among measures
        if len(measures) >= 3:
            charts.append(
                ChartSpec(
                    chart_id="heatmap_measures",
                    chart_type="heatmap",
                    title="Feature relationship heatmap",
                    rationale="Summarizes pairwise relationships among business measures (IDs excluded).",
                    priority=2,
                    data_columns=measures[:6],
                    params={"method": "pearson"},
                )
            )

        # Deduplicate and cap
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
