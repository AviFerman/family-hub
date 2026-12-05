"""Worker job: parse an uploaded file, store its rows, delete the file (always)."""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.ingest.base import ParseError
from app.ingest.registry import detect, parse_file
from app.ingest.service import ingest
from app.jobs.finance import after_ingest
from app.models.finance import Upload

log = logging.getLogger(__name__)


def _find_file(upload_id: int) -> Path | None:
    matches = sorted(Path(get_settings().upload_dir).glob(f"{upload_id}.*"))
    return matches[0] if matches else None


async def process_upload_in(db: AsyncSession, upload_id: int) -> Upload | None:
    upload = await db.get(Upload, upload_id)
    if upload is None or upload.status not in ("queued", "processing"):
        return upload
    path = _find_file(upload_id)
    try:
        if path is None:
            raise ParseError("file missing")
        upload.status = "processing"
        parser = detect(path)
        upload.detected_source = parser.__name__.rsplit(".", 1)[-1] if parser else None
        await db.commit()
        result = parse_file(path)
        stats = await ingest(db, upload.user_id, result, upload_id=upload.id)
        upload.rows_imported, upload.rows_skipped = stats.imported, stats.skipped
        upload.status, upload.error = "done", None
        await db.commit()
    except ParseError as exc:
        await db.rollback()
        upload.status, upload.error = "failed", str(exc)[:500]
        await db.commit()
        return upload
    except Exception:
        # Never put exception text from unexpected errors in the DB/UI: it may echo file content.
        log.exception("upload %s failed", upload_id)
        await db.rollback()
        upload.status, upload.error = "failed", "שגיאה פנימית בעיבוד הקובץ"
        await db.commit()
        return upload
    finally:
        if path is not None:
            path.unlink(missing_ok=True)

    # The rows are stored; categorizing/alerting problems must not mark the upload as failed.
    try:
        await after_ingest(db, upload.user_id, stats.new_transaction_ids)
    except Exception:
        log.exception("after_ingest failed for upload %s", upload_id)
        await db.rollback()
    return upload


async def process_upload(ctx: dict, upload_id: int) -> str:
    from app.db import SessionLocal

    async with SessionLocal() as db:
        upload = await process_upload_in(db, upload_id)
    return upload.status if upload else "missing"
