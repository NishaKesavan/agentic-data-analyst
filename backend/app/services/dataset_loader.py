from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi import HTTPException, status

from app.core.config import settings
from app.utils.files import detect_encoding


def resolve_upload_path(file_id: str) -> Path:
    upload_dir = settings.upload_path
    for extension in (".csv", ".xlsx", ".xls"):
        candidate = upload_dir / f"{file_id}{extension}"
        if candidate.exists():
            return candidate

    matches = sorted(upload_dir.glob(f"{file_id}.*"))
    if not matches:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No uploaded file found for file_id '{file_id}'.",
        )
    return matches[0]


def load_dataframe(file_id: str) -> tuple[pd.DataFrame, Path, str | None]:
    path = resolve_upload_path(file_id)
    extension = path.suffix.lower()

    if extension == ".csv":
        raw = path.read_bytes()
        encoding = detect_encoding(raw)
        dataframe = pd.read_csv(path, encoding=encoding, skipinitialspace=True)
        return dataframe, path, encoding

    if extension == ".xlsx":
        dataframe = pd.read_excel(path, engine="openpyxl")
        return dataframe, path, None

    if extension == ".xls":
        dataframe = pd.read_excel(path)
        return dataframe, path, None

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unsupported stored file type '{extension}'.",
    )


def save_dataframe(dataframe: pd.DataFrame, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    extension = destination.suffix.lower()
    if extension == ".csv":
        dataframe.to_csv(destination, index=False)
        return
    if extension in {".xlsx", ".xls"}:
        dataframe.to_excel(destination, index=False, engine="openpyxl")
        return
    raise ValueError(f"Unsupported destination type '{extension}'.")
