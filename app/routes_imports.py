from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import get_db
from app.deps import current_user
from app.errors import AppError
from app.models import ImportJob, User
from app.worker import ImportProblem, parse_csv

router = APIRouter(prefix="/imports", tags=["imports"])

MAX_BYTES = 1_000_000

def job_out(job: ImportJob) -> dict:
    return {
        "id": job.id,
        "status": job.status,
        "rows": job.rows_total,
        "attempts": job.attempts,
        "error": job.error,
    }

@router.post("", status_code=202)
def start_import(
    file: UploadFile,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise AppError(413, "file_too_big", "the file has to be under 1 MB", "file")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AppError(422, "invalid_csv", "the file has to be utf-8 text", "file")
    if "\x00" in text:
        raise AppError(422, "invalid_csv", "that doesn't look like a csv file", "file")

    # we only check the format here and the slow part happens in the worker
    try:
        rows = parse_csv(text)
    except ImportProblem as problem:
        raise AppError(422, "invalid_csv", problem.message, "file")

    job = ImportJob(user_id=user.id, status="queued", csv_text=text, rows_total=len(rows))
    db.add(job)
    db.commit()
    return job_out(job)

@router.get("/{job_id}")
def get_import(
    job_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    job = db.scalar(
        select(ImportJob).where(ImportJob.id == job_id, ImportJob.user_id == user.id)
    )
    # same deal as supplies. somebody else's job looks like it doesn't exist
    if job is None:
        raise AppError(404, "import_not_found", "no import with that id")
    return job_out(job)
