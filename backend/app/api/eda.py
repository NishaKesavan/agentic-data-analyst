from fastapi import APIRouter

from app.models.eda import EDAResult
from app.services.eda import eda_service

router = APIRouter(prefix="/datasets")


@router.get("/{file_id}/eda", response_model=EDAResult)
async def run_eda(file_id: str) -> EDAResult:
    """Compute descriptive statistics for numeric and categorical columns."""
    return eda_service.analyze_file(file_id)
