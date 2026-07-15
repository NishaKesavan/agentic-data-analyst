from __future__ import annotations

import json

from app.models.dataset import DatasetProfile
from app.models.supervisor import SupervisorPlan
from app.utils.columns import (
    analysis_target,
    partition_columns,
    primary_measure,
    primary_outcome,
)
from app.utils.llm import complete_json

SUPERVISOR_SYSTEM = """
You are the supervisor agent for an automated data analysis pipeline.
Given a dataset profile summary, decide the analytical focus and which stages to run.

Return ONLY JSON:
{
  "focus": "outcome|measure|mixed",
  "outcome_column": "string or null",
  "measure_column": "string or null",
  "run_cleaning": true,
  "run_outliers": true,
  "run_charts": true,
  "max_charts": 6,
  "rationale": "short explanation for stakeholders",
  "next_actions": ["clean", "eda", "correlation", "outliers", "visualization", "insights", "report"]
}

Rules:
- Prefer focus=outcome when a binary/target column exists (survived, churn, converted, …).
- Prefer focus=measure for commercial KPIs (revenue, sales, fare, amount).
- Set run_cleaning=false only when missingness is near-zero and there are no duplicates.
- Set run_outliers=false when there are no continuous measure columns.
- Keep max_charts between 3 and 8.
""".strip()


class SupervisorAgent:
    """
    Decide analysis strategy before specialist agents run.

    Produces a plan (focus columns, stages to run) consumed by the LangGraph workflow.
    """

    def plan_from_profile(self, profile: DatasetProfile) -> SupervisorPlan:
        parts = partition_columns(profile)
        rule_plan = self._rule_based(profile, parts)
        llm_plan = self._try_llm(profile, parts)
        if llm_plan is None:
            return rule_plan
        # Merge: keep rule safety rails, allow LLM rationale/focus refinements
        return SupervisorPlan(
            focus=llm_plan.focus if llm_plan.focus in {"outcome", "measure", "mixed"} else rule_plan.focus,
            outcome_column=llm_plan.outcome_column or rule_plan.outcome_column,
            measure_column=llm_plan.measure_column or rule_plan.measure_column,
            dimension_columns=llm_plan.dimension_columns or rule_plan.dimension_columns,
            run_cleaning=rule_plan.run_cleaning and llm_plan.run_cleaning,
            run_outliers=rule_plan.run_outliers and llm_plan.run_outliers,
            run_charts=rule_plan.run_charts and llm_plan.run_charts,
            max_charts=min(max(llm_plan.max_charts or rule_plan.max_charts, 3), 8),
            skip_stages=sorted(set(rule_plan.skip_stages) | set(llm_plan.skip_stages)),
            rationale=llm_plan.rationale or rule_plan.rationale,
            next_actions=llm_plan.next_actions or rule_plan.next_actions,
            generator="hybrid",
            metadata={**rule_plan.metadata, "llm": True},
        )

    def _rule_based(self, profile: DatasetProfile, parts: dict[str, list[str]]) -> SupervisorPlan:
        outcome = primary_outcome(parts)
        measure = primary_measure(parts)
        target = analysis_target(parts)
        focus: str = "mixed"
        if outcome:
            focus = "outcome"
        elif measure:
            focus = "measure"

        run_cleaning = profile.total_missing_pct > 0.5 or profile.duplicate_rows > 0
        run_outliers = bool(parts.get("measures"))
        run_charts = bool(target or parts.get("dimensions") or parts.get("measures"))

        skip_stages: list[str] = []
        if not run_cleaning:
            skip_stages.append("clean")
        if not run_outliers:
            skip_stages.append("outliers")
        if not run_charts:
            skip_stages.append("visualization_plan")
            skip_stages.append("generate_code")
            skip_stages.append("run_code")

        next_actions = ["eda", "correlation", "insights", "report"]
        if run_cleaning:
            next_actions.insert(0, "clean")
        if run_outliers:
            next_actions.insert(-2, "outliers")
        if run_charts:
            next_actions.insert(-2, "visualization")

        rationale_bits = [
            f"Detected focus={focus}",
            f"outcome={outcome or 'none'}",
            f"measure={measure or 'none'}",
            f"dimensions={', '.join((parts.get('dimensions') or [])[:4]) or 'none'}",
        ]
        if parts.get("skip"):
            rationale_bits.append(f"skipping noise/ids={', '.join(parts['skip'][:5])}")

        return SupervisorPlan(
            focus=focus,  # type: ignore[arg-type]
            outcome_column=outcome,
            measure_column=measure,
            dimension_columns=(parts.get("dimensions") or [])[:6],
            run_cleaning=run_cleaning,
            run_outliers=run_outliers,
            run_charts=run_charts,
            max_charts=6 if focus == "outcome" else 5,
            skip_stages=skip_stages,
            rationale="; ".join(rationale_bits) + ".",
            next_actions=next_actions,
            generator="rules",
            metadata={
                "rows": profile.rows,
                "columns": profile.columns,
                "missing_pct": profile.total_missing_pct,
            },
        )

    def _try_llm(self, profile: DatasetProfile, parts: dict[str, list[str]]) -> SupervisorPlan | None:
        payload = {
            "rows": profile.rows,
            "columns": profile.columns,
            "missing_pct": profile.total_missing_pct,
            "duplicates": profile.duplicate_rows,
            "outcomes": parts.get("outcomes") or [],
            "measures": parts.get("measures") or [],
            "dimensions": parts.get("dimensions") or [],
            "identifiers": parts.get("identifiers") or [],
            "noise": parts.get("noise") or [],
            "dtype_summary": profile.dtype_summary,
        }
        result = complete_json(
            SUPERVISOR_SYSTEM,
            f"Create a supervisor plan:\n{json.dumps(payload)}",
        )
        if not isinstance(result, dict):
            return None
        try:
            return SupervisorPlan(
                focus=str(result.get("focus") or "mixed"),  # type: ignore[arg-type]
                outcome_column=result.get("outcome_column"),
                measure_column=result.get("measure_column"),
                dimension_columns=list(result.get("dimension_columns") or parts.get("dimensions") or [])[:6],
                run_cleaning=bool(result.get("run_cleaning", True)),
                run_outliers=bool(result.get("run_outliers", True)),
                run_charts=bool(result.get("run_charts", True)),
                max_charts=int(result.get("max_charts") or 6),
                rationale=str(result.get("rationale") or ""),
                next_actions=list(result.get("next_actions") or []),
                generator="llm",
            )
        except Exception:
            return None


supervisor_agent = SupervisorAgent()
