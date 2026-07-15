from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.core.tracing import configure_langsmith
from app.graph.jobs import AnalysisJob, AnalysisRunRequest, job_store, start_analysis_job

router = APIRouter(prefix="/analysis")


@router.get("/tracing/status")
async def tracing_status() -> dict:
    """Return LangSmith tracing configuration status."""
    return configure_langsmith()


@router.post("/run", response_model=AnalysisJob, status_code=status.HTTP_202_ACCEPTED)
async def run_analysis(request: AnalysisRunRequest) -> AnalysisJob:
    """Start the LangGraph analysis workflow for an uploaded file."""
    return start_analysis_job(request)


@router.get("/{job_id}", response_model=AnalysisJob)
async def get_analysis_job(job_id: str) -> AnalysisJob:
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job
