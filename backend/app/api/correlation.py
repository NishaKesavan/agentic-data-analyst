from fastapi import APIRouter, Query

from app.agents.correlation import correlation_agent
from app.models.correlation import CorrelationResult

router = APIRouter(prefix="/datasets")


@router.get("/{file_id}/correlations", response_model=CorrelationResult)
async def run_correlations(
    file_id: str,
    max_pairs: int = Query(default=50, ge=1, le=200),
) -> CorrelationResult:
    """Auto-select Pearson/Spearman/Chi-square associations between columns."""
    return correlation_agent.analyze_file(file_id, max_pairs=max_pairs)
