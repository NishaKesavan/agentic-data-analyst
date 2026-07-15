from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.core.config import settings

router = APIRouter(prefix="/datasets")


@router.get("/{file_id}/figures/{filename}")
async def get_figure(file_id: str, filename: str) -> FileResponse:
    """Serve a generated chart HTML/PNG file."""
    safe_name = Path(filename).name
    path = settings.figures_path / file_id / safe_name
    # Also support cleaned active id directories
    if not path.exists():
        alt = settings.figures_path / f"{file_id}_cleaned" / safe_name
        path = alt if alt.exists() else path
    if not path.exists():
        raise HTTPException(status_code=404, detail="Figure not found.")
    media = "text/html" if path.suffix.lower() == ".html" else "application/octet-stream"
    return FileResponse(path, media_type=media, filename=safe_name)


@router.get("/{file_id}/report/download")
async def download_report(
    file_id: str,
    format: str = Query(default="html", pattern="^(markdown|html|pdf)$"),
) -> FileResponse:
    """Download a generated report artifact."""
    suffix = {"markdown": "md", "html": "html", "pdf": "pdf"}[format]
    candidates = [
        settings.reports_path / file_id / f"report.{suffix}",
        settings.reports_path / f"{file_id}_cleaned" / f"report.{suffix}",
    ]
    path = next((candidate for candidate in candidates if candidate.exists()), None)
    if path is None:
        raise HTTPException(status_code=404, detail="Report not found. Run analysis first.")
    media_types = {
        "md": "text/markdown",
        "html": "text/html",
        "pdf": "application/pdf",
    }
    return FileResponse(path, media_type=media_types[suffix], filename=f"report.{suffix}")
