from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response

from app.core.config import settings

router = APIRouter(prefix="/datasets")

_MEDIA_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".json": "application/json",
}


def _resolve_figure_path(file_id: str, filename: str) -> Path:
    safe_name = Path(filename).name
    candidates = [
        settings.figures_path / file_id / safe_name,
        settings.figures_path / f"{file_id}_cleaned" / safe_name,
    ]
    # If caller passes cleaned id, also try without suffix
    if file_id.endswith("_cleaned"):
        candidates.append(settings.figures_path / file_id[: -len("_cleaned")] / safe_name)
    for path in candidates:
        if path.exists():
            return path
    raise HTTPException(status_code=404, detail="Figure not found.")


@router.get("/{file_id}/figures/{filename}")
async def get_figure(file_id: str, filename: str) -> Response:
    """
    Serve a chart for in-page preview (inline).

    Important: do NOT use Content-Disposition: attachment — that makes every
    chart download as a separate file in the browser.
    """
    path = _resolve_figure_path(file_id, filename)
    media = _MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    # Inline preview only — never force a download for gallery charts.
    return FileResponse(
        path,
        media_type=media,
        content_disposition_type="inline",
        filename=path.name,
    )


@router.get("/{file_id}/report/download")
async def download_report(
    file_id: str,
    format: str = Query(default="html", pattern="^(markdown|html|pdf)$"),
) -> FileResponse:
    """Download the single assembled report (charts are already embedded)."""
    suffix = {"markdown": "md", "html": "html", "pdf": "pdf"}[format]
    candidates = [
        settings.reports_path / file_id / f"report.{suffix}",
        settings.reports_path / f"{file_id}_cleaned" / f"report.{suffix}",
    ]
    if file_id.endswith("_cleaned"):
        candidates.append(settings.reports_path / file_id[: -len("_cleaned")] / f"report.{suffix}")
    path = next((candidate for candidate in candidates if candidate.exists()), None)
    if path is None:
        raise HTTPException(status_code=404, detail="Report not found. Run analysis first.")
    media_types = {
        "md": "text/markdown; charset=utf-8",
        "html": "text/html; charset=utf-8",
        "pdf": "application/pdf",
    }
    return FileResponse(
        path,
        media_type=media_types[suffix],
        filename=f"report.{suffix}",
        content_disposition_type="attachment",
    )
