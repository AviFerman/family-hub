"""Manual file uploads (bank PDF, card Excel exports). The file is stored outside any web root,
parsed by the worker, and deleted right after parsing — only the parsed rows are kept."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_finance
from app.auth.sessions import current_user
from app.config import get_settings
from app.db import get_session
from app.ingest.registry import ALLOWED_SUFFIXES
from app.jobs.queue import JobQueue, get_job_queue
from app.models import User
from app.models.finance import Upload

router = APIRouter(prefix="/api/uploads", tags=["uploads"], dependencies=[Depends(require_finance)])
CHUNK = 64 * 1024


def upload_path(upload_id: int, suffix: str) -> Path:
    return Path(get_settings().upload_dir) / f"{upload_id}{suffix}"


def _out(u: Upload) -> dict:
    return {
        "id": u.id,
        "filename": u.filename,
        "source": u.detected_source,
        "status": u.status,
        "rows_imported": u.rows_imported,
        "rows_skipped": u.rows_skipped,
        "error": u.error,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


@router.post("", status_code=202)
async def create_upload(
    file: UploadFile,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
    queue: JobQueue = Depends(get_job_queue),
) -> dict:
    settings = get_settings()
    name = Path(file.filename or "upload").name[:200]
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="only .xlsx, .xls or .pdf files")

    upload = Upload(user_id=user.id, filename=name, sha256="", status="queued")
    db.add(upload)
    await db.flush()
    path = upload_path(upload.id, suffix)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    digest, size = hashlib.sha256(), 0
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > settings.upload_max_bytes:
                    raise HTTPException(status_code=413, detail="file larger than 10 MB")
                digest.update(chunk)
                out.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        await db.rollback()
        raise
    upload.sha256 = digest.hexdigest()
    await db.commit()
    await queue.enqueue_job("process_upload", upload.id)
    return _out(upload)


@router.get("")
async def list_uploads(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> list:
    rows = await db.scalars(
        select(Upload).where(Upload.user_id == user.id).order_by(Upload.id.desc()).limit(50)
    )
    return [_out(u) for u in rows]
