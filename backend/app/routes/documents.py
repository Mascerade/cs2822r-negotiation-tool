from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, UploadFile

from .. import config
from ..documents import UnsupportedDocumentError, extract_document
from ..schemas import ExtractedDocument

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("", response_model=list[ExtractedDocument])
async def upload_documents(files: list[UploadFile]) -> list[ExtractedDocument]:
    results: list[ExtractedDocument] = []
    for upload in files:
        name = upload.filename or "untitled"
        data = await upload.read(config.MAX_UPLOAD_BYTES + 1)
        if len(data) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"{name} is larger than {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
        try:
            results.append(await asyncio.to_thread(extract_document, name, data))
        except UnsupportedDocumentError as exc:
            raise HTTPException(415, f"{name}: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 - corrupt files etc.
            raise HTTPException(422, f"Could not read {name}: {exc}") from exc
    return results
