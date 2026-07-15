from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.graph.state import AnalysisState, PIPELINE_STAGES

JobStatus = Literal["queued", "running", "completed", "failed"]


class AnalysisRunRequest(BaseModel):
    file_id: str
    include_charts: bool = True
    max_viz_retries: int = Field(default=2, ge=0, le=5)
    report_formats: list[Literal["markdown", "html", "pdf"]] = Field(
        default_factory=lambda: ["markdown", "html", "pdf"]
    )


class StageProgress(BaseModel):
    name: str
    status: str
    duration_seconds: float | None = None


class AnalysisJob(BaseModel):
    job_id: str
    file_id: str
    status: JobStatus
    current_stage: str | None = None
    stages: list[StageProgress] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    result: dict[str, Any] | None = None
    created_at: str
    updated_at: str
    tracing: dict[str, Any] = Field(default_factory=dict)


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, AnalysisJob] = {}
        self._lock = threading.Lock()

    def create(self, file_id: str) -> AnalysisJob:
        now = datetime.now(timezone.utc).isoformat()
        job = AnalysisJob(
            job_id=str(uuid.uuid4()),
            file_id=file_id,
            status="queued",
            current_stage="queued",
            stages=[StageProgress(name=stage, status="pending") for stage in PIPELINE_STAGES],
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._jobs[job.job_id] = job
        return job

    def get(self, job_id: str) -> AnalysisJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy(deep=True) if job else None

    def update(self, job_id: str, **kwargs: Any) -> AnalysisJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            data = job.model_dump()
            data.update(kwargs)
            data["updated_at"] = datetime.now(timezone.utc).isoformat()
            updated = AnalysisJob.model_validate(data)
            self._jobs[job_id] = updated
            return updated.model_copy(deep=True)


job_store = JobStore()


def start_analysis_job(request: AnalysisRunRequest) -> AnalysisJob:
    from app.core.tracing import configure_langsmith
    from app.graph.workflow import get_analysis_graph

    job = job_store.create(request.file_id)
    tracing = configure_langsmith()
    job_store.update(job.job_id, status="running", current_stage="inspect", tracing=tracing)

    thread = threading.Thread(
        target=_run_job_streaming,
        kwargs={"job_id": job.job_id, "request": request},
        daemon=True,
    )
    thread.start()
    return job_store.get(job.job_id) or job


def _run_job_streaming(job_id: str, request: AnalysisRunRequest) -> None:
    from app.graph.workflow import get_analysis_graph

    graph = get_analysis_graph()
    initial: AnalysisState = {
        "file_id": request.file_id,
        "active_file_id": request.file_id,
        "job_id": job_id,
        "current_stage": "inspect",
        "errors": [],
        "warnings": [],
        "stage_timings": {},
        "stage_status": {stage: "pending" for stage in PIPELINE_STAGES},
        "viz_retries": 0,
        "max_viz_retries": request.max_viz_retries,
        "include_charts": request.include_charts,
        "report_formats": list(request.report_formats),
    }

    final_state: dict[str, Any] = dict(initial)
    try:
        for event in graph.stream(
            initial,
            stream_mode="updates",
            config={
                "run_name": f"analysis:{request.file_id[:8]}",
                "tags": ["agentic-data-analyst", "pipeline"],
                "metadata": {
                    "file_id": request.file_id,
                    "job_id": job_id,
                    "include_charts": request.include_charts,
                },
            },
        ):
            for _node, delta in event.items():
                if not isinstance(delta, dict):
                    continue
                final_state.update(delta)
                stage_status = final_state.get("stage_status") or {}
                timings = final_state.get("stage_timings") or {}
                stages = [
                    StageProgress(
                        name=name,
                        status=stage_status.get(name, "pending"),
                        duration_seconds=timings.get(name),
                    )
                    for name in PIPELINE_STAGES
                ]
                job_store.update(
                    job_id,
                    status="running",
                    current_stage=final_state.get("current_stage"),
                    stages=stages,
                    errors=final_state.get("errors") or [],
                    warnings=final_state.get("warnings") or [],
                )

        stage_status = final_state.get("stage_status") or {}
        timings = final_state.get("stage_timings") or {}
        stages = [
            StageProgress(
                name=name,
                status=stage_status.get(name, "pending"),
                duration_seconds=timings.get(name),
            )
            for name in PIPELINE_STAGES
        ]
        hard_fail = stage_status.get("inspect") == "failed"
        job_store.update(
            job_id,
            status="failed" if hard_fail else "completed",
            current_stage=final_state.get("current_stage"),
            stages=stages,
            errors=final_state.get("errors") or [],
            warnings=final_state.get("warnings") or [],
            result=_public_result(final_state),
        )
    except Exception as exc:  # noqa: BLE001
        job_store.update(
            job_id,
            status="failed",
            errors=[str(exc)],
            current_stage="failed",
        )


def _prefer_png_files(paths: list[str]) -> list[str]:
    """Sort chart outputs so PNG previews come before interactive HTML."""
    pngs = [p for p in paths if str(p).lower().endswith(".png")]
    htmls = [p for p in paths if str(p).lower().endswith((".html", ".htm"))]
    other = [p for p in paths if p not in pngs and p not in htmls]
    return pngs + other + htmls


def _public_result(state: dict[str, Any]) -> dict[str, Any]:
    report = state.get("report") or {}
    execution = state.get("execution") or {}
    insights = state.get("insights") or {}
    profile = state.get("profile") or {}
    cleaning = state.get("cleaning") or {}
    viz_plan = state.get("visualization_plan") or {}

    return {
        "file_id": state.get("file_id"),
        "active_file_id": state.get("active_file_id"),
        "profile": {
            "rows": profile.get("rows"),
            "columns": profile.get("columns"),
            "column_names": profile.get("column_names"),
            "duplicate_rows": profile.get("duplicate_rows"),
            "total_missing_pct": profile.get("total_missing_pct"),
            "summary": profile.get("summary"),
        },
        "cleaning": {
            "cleaned_file_id": cleaning.get("cleaned_file_id"),
            "change_summary": cleaning.get("change_summary"),
            "preview": cleaning.get("preview"),
        },
        "eda_summary": (state.get("eda") or {}).get("summary"),
        "correlation_summary": (state.get("correlations") or {}).get("summary"),
        "supervisor": state.get("supervisor"),
        "outliers": state.get("outliers"),
        "feature_relationships": state.get("feature_relationships"),
        "visualization_plan": viz_plan,
        "execution": {
            "success": execution.get("success"),
            "summary": execution.get("summary"),
            "output_files": execution.get("output_files") or [],
            "charts": [
                {
                    "chart_id": chart.get("chart_id"),
                    "title": chart.get("title"),
                    "success": chart.get("success"),
                    # Prefer PNG first so the UI never loads multi‑MB Plotly HTML as downloads.
                    "output_files": _prefer_png_files(chart.get("output_files") or []),
                }
                for chart in execution.get("charts") or []
            ],
        },
        "insights": insights,
        "report": {
            "title": report.get("title"),
            "sections": report.get("sections"),
            "artifacts": report.get("artifacts"),
            "chart_paths": report.get("chart_paths"),
        },
        "stage_timings": state.get("stage_timings"),
        "viz_retries": state.get("viz_retries"),
    }
