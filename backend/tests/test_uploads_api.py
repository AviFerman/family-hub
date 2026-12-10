import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.jobs.uploads import process_upload_in
from app.models.finance import Transaction, Upload

pytestmark = pytest.mark.usefixtures("finance_on")

FIXTURES = Path(__file__).parent / "fixtures" / "ingest"


async def test_requires_login(api) -> None:
    r = await api.post("/api/uploads", files={"file": ("a.xlsx", b"x")})
    assert r.status_code == 401
    assert (await api.get("/api/uploads")).status_code == 401


async def test_rejects_other_types_and_big_files(logged_in, monkeypatch) -> None:
    r = await logged_in.post("/api/uploads", files={"file": ("a.csv", b"a,b")})
    assert r.status_code == 415
    monkeypatch.setattr(get_settings(), "upload_max_bytes", 10)
    r = await logged_in.post("/api/uploads", files={"file": ("a.xlsx", b"x" * 100)})
    assert r.status_code == 413
    assert list(Path(get_settings().upload_dir).iterdir()) == []


async def test_upload_parse_and_delete(logged_in, db) -> None:
    data = (FIXTURES / "isracard.xlsx").read_bytes()
    r = await logged_in.post("/api/uploads", files={"file": ("../../etc/isracard.xlsx", data)})
    assert r.status_code == 202
    up = r.json()
    assert up["status"] == "queued" and up["filename"] == "isracard.xlsx"
    assert logged_in.queue.jobs == [("process_upload", up["id"])]
    stored = Path(get_settings().upload_dir) / f"{up['id']}.xlsx"
    assert stored.exists() and (stored.stat().st_mode & 0o777) == 0o600

    upload = await process_upload_in(db, up["id"])
    assert upload.status == "done" and upload.detected_source == "isracard" and upload.rows_imported == 8
    assert not stored.exists()
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 8

    listed = (await logged_in.get("/api/uploads")).json()
    assert listed[0]["rows_imported"] == 8


async def test_bad_file_fails_cleanly(logged_in, db) -> None:
    r = await logged_in.post("/api/uploads", files={"file": ("x.xlsx", b"not really excel")})
    upload = await process_upload_in(db, r.json()["id"])
    assert upload.status == "failed" and upload.error
    assert list(Path(get_settings().upload_dir).iterdir()) == []


async def test_missing_file(logged_in, db, user) -> None:
    u = Upload(user_id=user.id, filename="gone.pdf", sha256="0" * 64)
    db.add(u)
    await db.commit()
    upload = await process_upload_in(db, u.id)
    assert upload.status == "failed" and upload.error == "file missing"
    assert await process_upload_in(db, 999) is None


async def test_pdf_upload(logged_in, db, tmp_path) -> None:
    src = tmp_path / "hapoalim.pdf"
    shutil.copy(FIXTURES / "hapoalim.pdf", src)
    r = await logged_in.post("/api/uploads", files={"file": ("bank.pdf", src.read_bytes())})
    upload = await process_upload_in(db, r.json()["id"])
    assert upload.status == "done" and upload.rows_imported == 12
