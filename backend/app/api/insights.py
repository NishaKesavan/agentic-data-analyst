from fastapi import APIRouter

from app.agents.insight import insight_agent
from app.models.insights import InsightResult

router = APIRouter(prefix="/datasets")


@router.post("/{file_id}/insights", response_model=InsightResult)
async def generate_insights(file_id: str) -> InsightResult:
    """Transform statistical outputs into concise business-focused observations."""
    return insight_agent.generate_for_file(file_id)
