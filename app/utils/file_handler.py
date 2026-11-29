from io import BytesIO

import pandas as pd
from fastapi import HTTPException, UploadFile

from app.core.config import settings

ALLOWED_EXTENSIONS = (".csv", ".xlsx")


def read_dataset(filename: str, content: bytes) -> pd.DataFrame:
    if filename.lower().endswith(".csv"):
        return pd.read_csv(BytesIO(content))
    if filename.lower().endswith(".xlsx"):
        return pd.read_excel(BytesIO(content), engine="openpyxl")
    raise ValueError("Format file harus CSV atau XLSX")


def read_upload(file: UploadFile) -> pd.DataFrame:
    """Validasi ekstensi & ukuran file upload lalu baca menjadi DataFrame."""
    if not file.filename or not file.filename.lower().endswith(ALLOWED_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Format file harus CSV atau XLSX")
    limit = settings.max_upload_mb * 1024 * 1024
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(status_code=413, detail=f"Ukuran file melebihi batas {settings.max_upload_mb} MB")
    try:
        return read_dataset(file.filename, content)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="File gagal dibaca. Pastikan format CSV/XLSX valid.") from exc
