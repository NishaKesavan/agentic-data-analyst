from fastapi import APIRouter, File, UploadFile

from app.models.upload import UploadMetadata
from app.services.upload import upload_service

router = APIRouter()


@router.post("/upload", response_model=UploadMetadata)
async def upload_dataset(file: UploadFile = File(...)) -> UploadMetadata:
    """Accept a CSV or Excel file, store it temporarily, and return dataset metadata."""
    return await upload_service.save_and_inspect(file)
