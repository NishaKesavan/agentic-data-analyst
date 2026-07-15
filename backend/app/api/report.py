from fastapi import APIRouter

from app.agents.report import report_agent
from app.models.report import AnalysisBundle, ReportRequest, ReportResult

router = APIRouter(prefix="/datasets")


@router.post("/{file_id}/report", response_model=ReportResult)
async def generate_report(
    file_id: str,
    request: ReportRequest | None = None,
) -> ReportResult:
    """
    Assemble a professional analysis report and export Markdown, HTML, and/or PDF.
    """
    request = request or ReportRequest()
    bundle = AnalysisBundle(cleaning=request.cleaning) if request.cleaning else None
    return report_agent.generate_for_file(file_id, request=request, bundle=bundle)
