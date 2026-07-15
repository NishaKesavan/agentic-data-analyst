from pydantic import BaseModel, Field


class UploadMetadata(BaseModel):
    file_id: str = Field(description="Temporary storage id used to reference the file later")
    filename: str = Field(description="Original uploaded filename")
    rows: int
    columns: list[str]
    encoding: str | None = Field(
        description="Detected text encoding for CSV; null for Excel binaries",
    )
    content_type: str
    size_bytes: int
    stored_path: str = Field(description="Server-side temporary storage path")
