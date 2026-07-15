from __future__ import annotations

import time
from typing import Any, Literal, TypedDict

from app.agents.cleaning import cleaning_agent
from app.agents.code_generator import code_generator
from app.agents.correlation import correlation_agent
from app.agents.insight import insight_agent
from app.agents.outlier import outlier_agent
from app.agents.report import report_agent
from app.agents.supervisor import supervisor_agent
from app.agents.visualization_planner import visualization_planner
from app.core.tracing import get_traceable
from app.models.cleaning import CleaningConfig
from app.models.execution import CodeExecutionRequest
from app.models.report import AnalysisBundle, ReportRequest
from app.models.visualization import CodeGenerationRequest
from app.services.code_runner import secure_code_runner
from app.services.eda import eda_service
from app.services.feature_relationships import feature_relationship_service
from app.services.inspector import dataset_inspector

traceable = get_traceable()

StageName = Literal[
    "inspect",
    "supervisor",
    "clean",
    "eda",
    "correlation",
    "outliers",
    "visualization_plan",
    "generate_code",
    "run_code",
    "insights",
    "report",
]


class AnalysisState(TypedDict, total=False):
    """Shared LangGraph state for the full analysis pipeline."""

    file_id: str
    active_file_id: str
    job_id: str
    current_stage: str
    errors: list[str]
    warnings: list[str]
    stage_timings: dict[str, float]
    stage_status: dict[str, str]

    profile: dict[str, Any]
    supervisor: dict[str, Any]
    cleaning: dict[str, Any]
    cleaned_file_id: str
    eda: dict[str, Any]
    correlations: dict[str, Any]
    outliers: dict[str, Any]
    feature_relationships: dict[str, Any]
    visualization_plan: dict[str, Any]
    code_generation: dict[str, Any]
    execution: dict[str, Any]
    insights: dict[str, Any]
    report: dict[str, Any]

    viz_retries: int
    max_viz_retries: int
    include_charts: bool
    report_formats: list[str]


PIPELINE_STAGES: list[str] = [
    "inspect",
    "supervisor",
    "clean",
    "eda",
    "correlation",
    "outliers",
    "visualization_plan",
    "generate_code",
    "run_code",
    "insights",
    "report",
]


def _mark_start(state: AnalysisState, stage: str) -> AnalysisState:
    status = dict(state.get("stage_status") or {})
    status[stage] = "running"
    return {
        **state,
        "current_stage": stage,
        "stage_status": status,
    }


def _mark_done(state: AnalysisState, stage: str, started: float) -> AnalysisState:
    timings = dict(state.get("stage_timings") or {})
    timings[stage] = round(time.perf_counter() - started, 4)
    status = dict(state.get("stage_status") or {})
    status[stage] = "completed"
    return {
        **state,
        "stage_timings": timings,
        "stage_status": status,
        "current_stage": stage,
    }


def _mark_failed(state: AnalysisState, stage: str, started: float, error: str) -> AnalysisState:
    timings = dict(state.get("stage_timings") or {})
    timings[stage] = round(time.perf_counter() - started, 4)
    status = dict(state.get("stage_status") or {})
    status[stage] = "failed"
    errors = list(state.get("errors") or [])
    errors.append(f"{stage}: {error}")
    return {
        **state,
        "stage_timings": timings,
        "stage_status": status,
        "errors": errors,
        "current_stage": stage,
    }


@traceable(name="inspect_node", run_type="chain")
def inspect_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "inspect")
    try:
        file_id = state["file_id"]
        profile = dataset_inspector.profile_file(file_id)
        return _mark_done(
            {
                **state,
                "active_file_id": file_id,
                "profile": profile.model_dump(),
            },
            "inspect",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "inspect", started, str(exc))


@traceable(name="supervisor_node", run_type="chain")
def supervisor_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "supervisor")
    try:
        from app.models.dataset import DatasetProfile

        profile = DatasetProfile.model_validate(state["profile"])
        plan = supervisor_agent.plan_from_profile(profile)
        warnings = list(state.get("warnings") or [])
        warnings.append(f"Supervisor: {plan.rationale}")
        return _mark_done(
            {
                **state,
                "supervisor": plan.model_dump(),
                "warnings": warnings,
            },
            "supervisor",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        warnings = list(state.get("warnings") or [])
        warnings.append(f"Supervisor fell back to full pipeline: {exc}")
        failed = _mark_failed(state, "supervisor", started, str(exc))
        return {
            **failed,
            "warnings": warnings,
            "supervisor": {
                "focus": "mixed",
                "run_cleaning": True,
                "run_outliers": True,
                "run_charts": True,
                "max_charts": 6,
                "skip_stages": [],
                "rationale": "Supervisor unavailable; running full pipeline.",
                "next_actions": ["clean", "eda", "correlation", "outliers", "visualization", "insights", "report"],
                "generator": "rules",
            },
            "stage_status": {**(failed.get("stage_status") or {}), "supervisor": "skipped"},
        }


@traceable(name="clean_node", run_type="chain")
def clean_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "clean")
    supervisor = state.get("supervisor") or {}
    if not supervisor.get("run_cleaning", True):
        return _mark_done(
            {
                **state,
                "warnings": list(state.get("warnings") or [])
                + ["Supervisor skipped cleaning (data already clean enough)."],
                "active_file_id": state.get("active_file_id") or state["file_id"],
                "stage_status": {**(state.get("stage_status") or {}), "clean": "skipped"},
            },
            "clean",
            started,
        )
    try:
        file_id = state["file_id"]
        result = cleaning_agent.clean_file(file_id, config=CleaningConfig())
        return _mark_done(
            {
                **state,
                "cleaning": result.model_dump(),
                "cleaned_file_id": result.cleaned_file_id,
                "active_file_id": result.cleaned_file_id,
            },
            "clean",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        warnings = list(state.get("warnings") or [])
        warnings.append(f"Cleaning skipped due to error: {exc}")
        failed = _mark_failed(state, "clean", started, str(exc))
        return {
            **failed,
            "warnings": warnings,
            "active_file_id": state.get("active_file_id") or state["file_id"],
            "stage_status": {**(failed.get("stage_status") or {}), "clean": "skipped"},
        }


@traceable(name="eda_node", run_type="chain")
def eda_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "eda")
    try:
        active_id = state.get("active_file_id") or state["file_id"]
        eda = eda_service.analyze_file(active_id)
        return _mark_done({**state, "eda": eda.model_dump()}, "eda", started)
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "eda", started, str(exc))


@traceable(name="correlation_node", run_type="chain")
def correlation_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "correlation")
    try:
        active_id = state.get("active_file_id") or state["file_id"]
        correlations = correlation_agent.analyze_file(active_id)
        return _mark_done(
            {**state, "correlations": correlations.model_dump()},
            "correlation",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "correlation", started, str(exc))


@traceable(name="outliers_node", run_type="chain")
def outliers_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "outliers")
    supervisor = state.get("supervisor") or {}
    if not supervisor.get("run_outliers", True):
        active_id = state.get("active_file_id") or state["file_id"]
        return _mark_done(
            {
                **state,
                "outliers": {"file_id": active_id, "columns": [], "summary": {"skipped": True}},
                "feature_relationships": {
                    "file_id": active_id,
                    "correlation_heatmap_columns": [],
                    "top_numeric_correlations": [],
                    "mutual_information": [],
                    "notes": ["Supervisor skipped outlier analysis."],
                },
                "warnings": list(state.get("warnings") or [])
                + ["Supervisor skipped outlier detection (no continuous measures)."],
                "stage_status": {**(state.get("stage_status") or {}), "outliers": "skipped"},
            },
            "outliers",
            started,
        )
    try:
        active_id = state.get("active_file_id") or state["file_id"]
        outliers = outlier_agent.analyze_file(active_id)
        relationships = feature_relationship_service.analyze_file(active_id)
        return _mark_done(
            {
                **state,
                "outliers": outliers.model_dump(),
                "feature_relationships": relationships.model_dump(),
            },
            "outliers",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        warnings = list(state.get("warnings") or [])
        warnings.append(f"Outlier / feature-relationship stage failed: {exc}")
        failed = _mark_failed(state, "outliers", started, str(exc))
        return {
            **failed,
            "warnings": warnings,
            "outliers": {"file_id": state.get("active_file_id") or state["file_id"], "columns": [], "summary": {}},
            "feature_relationships": {
                "file_id": state.get("active_file_id") or state["file_id"],
                "correlation_heatmap_columns": [],
                "top_numeric_correlations": [],
                "mutual_information": [],
                "notes": [str(exc)],
            },
            "stage_status": {**(failed.get("stage_status") or {}), "outliers": "skipped"},
        }


@traceable(name="visualization_plan_node", run_type="chain")
def visualization_plan_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "visualization_plan")
    try:
        supervisor = state.get("supervisor") or {}
        if not supervisor.get("run_charts", True) or not state.get("include_charts", True):
            return _mark_done(
                {
                    **state,
                    "visualization_plan": {
                        "file_id": state.get("active_file_id") or state["file_id"],
                        "charts": [],
                        "planner": "supervisor_skip",
                        "notes": ["Supervisor skipped chart generation for this run."],
                    },
                    "stage_status": {
                        **(state.get("stage_status") or {}),
                        "visualization_plan": "skipped",
                        "generate_code": "skipped",
                        "run_code": "skipped",
                    },
                },
                "visualization_plan",
                started,
            )

        active_id = state.get("active_file_id") or state["file_id"]
        max_charts = int(supervisor.get("max_charts") or 6)
        plan = visualization_planner.plan_file(active_id, max_charts=max_charts)
        # Prefer dimensions/outcome suggested by supervisor when present
        return _mark_done(
            {**state, "visualization_plan": plan.model_dump()},
            "visualization_plan",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "visualization_plan", started, str(exc))


@traceable(name="generate_code_node", run_type="chain")
def generate_code_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "generate_code")
    try:
        active_id = state.get("active_file_id") or state["file_id"]
        from app.models.visualization import VisualizationPlan

        plan_data = state.get("visualization_plan")
        plan = VisualizationPlan.model_validate(plan_data) if plan_data else None
        # Keep chart generation bounded for reliable run-code performance
        if plan and len(plan.charts) > 6:
            ranked = sorted(plan.charts, key=lambda c: c.priority)
            plan = plan.model_copy(update={"charts": ranked[:6]})
        generated = code_generator.generate_for_file(
            active_id,
            CodeGenerationRequest(plan=plan, output_format="both"),
        )
        return _mark_done(
            {**state, "code_generation": generated.model_dump()},
            "generate_code",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "generate_code", started, str(exc))


@traceable(name="run_code_node", run_type="chain")
def run_code_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "run_code")
    try:
        active_id = state.get("active_file_id") or state["file_id"]
        include_charts = state.get("include_charts", True)
        if not include_charts:
            return _mark_done(
                {
                    **state,
                    "execution": {
                        "file_id": active_id,
                        "success": True,
                        "charts": [],
                        "output_files": [],
                        "summary": {"skipped": True},
                    },
                },
                "run_code",
                started,
            )

        codes = None
        combined_script = None
        code_gen = state.get("code_generation") or {}
        if code_gen.get("codes"):
            codes = code_gen["codes"]
        if code_gen.get("combined_script"):
            combined_script = code_gen["combined_script"]

        execution = secure_code_runner.execute_file(
            active_id,
            CodeExecutionRequest(
                codes=codes,
                combined_script=combined_script,
                generate_if_missing=codes is None,
                max_retries=1,
                timeout_seconds=180,
                output_format="both",
            ),
        )
        return _mark_done(
            {**state, "execution": execution.model_dump()},
            "run_code",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "run_code", started, str(exc))


@traceable(name="insights_node", run_type="chain")
def insights_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "insights")
    try:
        active_id = state.get("active_file_id") or state["file_id"]
        warnings = list(state.get("warnings") or [])
        execution = state.get("execution") or {}
        if execution and not execution.get("success"):
            retries = int(state.get("viz_retries") or 0)
            warnings.append(
                f"Visualization execution did not fully succeed after {retries} retries; "
                "insights still generated from statistical stages."
            )

        from app.models.correlation import CorrelationResult
        from app.models.dataset import DatasetProfile
        from app.models.eda import EDAResult
        from app.models.outliers import FeatureRelationshipResult, OutlierResult

        profile = DatasetProfile.model_validate(state["profile"]) if state.get("profile") else None
        eda = EDAResult.model_validate(state["eda"]) if state.get("eda") else None
        correlations = (
            CorrelationResult.model_validate(state["correlations"])
            if state.get("correlations")
            else None
        )
        outliers = OutlierResult.model_validate(state["outliers"]) if state.get("outliers") else None
        relationships = (
            FeatureRelationshipResult.model_validate(state["feature_relationships"])
            if state.get("feature_relationships")
            else None
        )

        if profile is not None and eda is not None and correlations is not None:
            insights = insight_agent.generate(
                file_id=active_id,
                profile=profile,
                eda=eda,
                correlations=correlations,
                outliers=outliers,
                relationships=relationships,
            )
        else:
            insights = insight_agent.generate_for_file(active_id)

        return _mark_done(
            {**state, "insights": insights.model_dump(), "warnings": warnings},
            "insights",
            started,
        )
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "insights", started, str(exc))


@traceable(name="report_node", run_type="chain")
def report_node(state: AnalysisState) -> AnalysisState:
    started = time.perf_counter()
    state = _mark_start(state, "report")
    try:
        active_id = state.get("active_file_id") or state["file_id"]
        from app.models.cleaning import CleaningResult
        from app.models.correlation import CorrelationResult
        from app.models.dataset import DatasetProfile
        from app.models.eda import EDAResult
        from app.models.execution import CodeExecutionResult
        from app.models.insights import InsightResult
        from app.models.outliers import FeatureRelationshipResult, OutlierResult
        from app.models.visualization import VisualizationPlan

        cleaning_summary = None
        if state.get("cleaning"):
            cleaning_summary = CleaningResult.model_validate(state["cleaning"]).change_summary

        bundle = AnalysisBundle(
            profile=DatasetProfile.model_validate(state["profile"]) if state.get("profile") else None,
            cleaning=cleaning_summary,
            eda=EDAResult.model_validate(state["eda"]) if state.get("eda") else None,
            correlations=(
                CorrelationResult.model_validate(state["correlations"])
                if state.get("correlations")
                else None
            ),
            visualization_plan=(
                VisualizationPlan.model_validate(state["visualization_plan"])
                if state.get("visualization_plan")
                else None
            ),
            execution=(
                CodeExecutionResult.model_validate(state["execution"])
                if state.get("execution")
                else None
            ),
            insights=InsightResult.model_validate(state["insights"]) if state.get("insights") else None,
            outliers=OutlierResult.model_validate(state["outliers"]) if state.get("outliers") else None,
            feature_relationships=(
                FeatureRelationshipResult.model_validate(state["feature_relationships"])
                if state.get("feature_relationships")
                else None
            ),
        )

        formats = state.get("report_formats") or ["markdown", "html", "pdf"]
        report = report_agent.generate_for_file(
            active_id,
            request=ReportRequest(
                formats=formats,  # type: ignore[arg-type]
                include_charts=False,  # already executed in graph
                run_pipeline=False,
                title=f"Analysis Report — {state['file_id'][:8]}",
                cleaning=cleaning_summary,
            ),
            bundle=bundle,
        )
        return _mark_done({**state, "report": report.model_dump()}, "report", started)
    except Exception as exc:  # noqa: BLE001
        return _mark_failed(state, "report", started, str(exc))


def route_after_run_code(state: AnalysisState) -> str:
    """Conditional edge: retry visualization code generation on failure."""
    execution = state.get("execution") or {}
    success = bool(execution.get("success"))
    retries = int(state.get("viz_retries") or 0)
    max_retries = int(state.get("max_viz_retries") or 2)

    if success:
        return "insights"
    if retries < max_retries:
        return "retry_generate_code"
    return "insights"


@traceable(name="increment_viz_retry_node", run_type="chain")
def increment_viz_retry_node(state: AnalysisState) -> AnalysisState:
    retries = int(state.get("viz_retries") or 0) + 1
    warnings = list(state.get("warnings") or [])
    warnings.append(f"Retrying visualization code generation (attempt {retries}).")
    return {
        **state,
        "viz_retries": retries,
        "warnings": warnings,
        "current_stage": "generate_code",
    }
