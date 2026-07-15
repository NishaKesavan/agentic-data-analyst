from fastapi import APIRouter

from app.models.dataset import DatasetProfile
from app.services.inspector import dataset_inspector

router = APIRouter(prefix="/datasets")


@router.get("/{file_id}/profile", response_model=DatasetProfile)
async def get_dataset_profile(file_id: str) -> DatasetProfile:
    """Inspect an uploaded dataset and return structured column/summary metadata."""
    return dataset_inspector.profile_file(file_id)
