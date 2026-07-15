from fastapi import APIRouter

from app.agents.cleaning import cleaning_agent
from app.models.cleaning import CleaningConfig, CleaningResult
from app.services.inspector import dataset_inspector

router = APIRouter(prefix="/datasets")


@router.post("/{file_id}/clean", response_model=CleaningResult)
async def clean_dataset(
    file_id: str,
    config: CleaningConfig = CleaningConfig(),
) -> CleaningResult:
    """
    Clean an uploaded dataset with configurable operations.

    Uses the Dataset Inspector profile to guide fill strategies and returns
    transformation logs plus a change summary.
    """
    profile = dataset_inspector.profile_file(file_id)
    return cleaning_agent.clean_file(file_id=file_id, config=config, profile=profile)
