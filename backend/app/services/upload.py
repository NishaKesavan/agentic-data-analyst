from __future__ import annotations

import io
import uuid
from pathlib import Path

import pandas as pd
from fastapi import HTTPException, UploadFile, status

from app.core.config import settings
from app.models.upload import UploadMetadata
from app.utils.files import (
    detect_encoding,
    ensure_within_size_limit,
    validate_upload_file,
)


class UploadService:
    def __init__(self) -> None:
        self.upload_dir = settings.upload_path
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    async def save_and_inspect(self, file: UploadFile) -> UploadMetadata:
        extension = validate_upload_file(file)
        raw = await file.read()
        ensure_within_size_limit(len(raw), settings.max_upload_bytes)

        file_id = str(uuid.uuid4())
        original_name = Path(file.filename or f"upload{extension}").name
        stored_name = f"{file_id}{extension}"
        stored_path = self.upload_dir / stored_name

        stored_path.write_bytes(raw)

        try:
            rows, columns, encoding = self._inspect(raw, extension)
        except Exception as exc:
            stored_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unable to parse file: {exc}",
            ) from exc

        return UploadMetadata(
            file_id=file_id,
            filename=original_name,
            rows=rows,
            columns=columns,
            encoding=encoding,
            content_type=file.content_type or "application/octet-stream",
            size_bytes=len(raw),
            stored_path=str(stored_path),
        )

    def _inspect(
        self,
        raw: bytes,
        extension: str,
    ) -> tuple[int, list[str], str | None]:
        if extension == ".csv":
            encoding = detect_encoding(raw)
            dataframe = pd.read_csv(io.BytesIO(raw), encoding=encoding, skipinitialspace=True)
            return len(dataframe), dataframe.columns.astype(str).tolist(), encoding

        if extension == ".xlsx":
            dataframe = pd.read_excel(io.BytesIO(raw), engine="openpyxl")
            return len(dataframe), dataframe.columns.astype(str).tolist(), None

        # Legacy .xls support via pandas default engine when available
        dataframe = pd.read_excel(io.BytesIO(raw))
        return len(dataframe), dataframe.columns.astype(str).tolist(), None


upload_service = UploadService()
