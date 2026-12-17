import csv
import io
import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func, or_, and_
from sqlalchemy.dialects.postgresql import insert

from app.db import SessionLocal
from app.models import ImportJob, Supply, StockMovement

log = logging.getLogger("worker")

POLL_SECONDS = 2
LEASE = timedelta(seconds=60)
MAX_ATTEMPTS = 3
MAX_ROWS = 5000

class ImportProblem(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

# turns the csv text into (line number, supply, delta, reason) tuples
# the upload route runs this too and a bad file gets turned away before a job exists
def parse_csv(text: str):
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ImportProblem("the file is empty")
    reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
    if not {"supply", "delta", "reason"}.issubset(reader.fieldnames):
        raise ImportProblem("the first line needs these columns: supply, delta, reason")

    rows = []
    for n, row in enumerate(reader, start=2):
        name = (row.get("supply") or "").strip()
        reason = (row.get("reason") or "").strip()
        if not name or not reason:
            raise ImportProblem(f"row {n}: supply and reason can't be blank")
        try:
            delta = int((row.get("delta") or "").strip())
        except ValueError:
            raise ImportProblem(f"row {n}: delta has to be a whole number")
        if delta == 0 or abs(delta) > 1_000_000:
            raise ImportProblem(f"row {n}: delta can't be 0 or bigger than a million")
        rows.append((n, name, delta, reason[:200]))
        if len(rows) > MAX_ROWS:
            raise ImportProblem(f"too many rows (the limit is {MAX_ROWS})")

    if not rows:
        raise ImportProblem("the file has a header but no rows")
    return rows

# grabs one job that's waiting or whose worker disappeared and gives it a lease
# skip_locked means two workers asking at the same moment get different jobs
def claim_job(make_session=SessionLocal):
    db = make_session()
    try:
        now = datetime.now(timezone.utc)
        job = db.scalar(
            select(ImportJob)
            .where(
                or_(
                    ImportJob.status == "queued",
                    and_(ImportJob.status == "running", ImportJob.locked_until < now),
                )
            )
            .order_by(ImportJob.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return None

        if job.attempts >= MAX_ATTEMPTS:
            # this one keeps getting picked up and never finishes and we stop trying
            job.status = "failed"
            job.error = f"the worker kept dying on this job. gave up after {MAX_ATTEMPTS} tries"
            job.finished_at = now
            job.locked_until = None
            db.commit()
            return None

        job.status = "running"
        job.attempts += 1
        job.locked_until = now + LEASE
        db.commit()
        return job.id
    finally:
        db.close()

def mark_failed(job_id: int, message: str, make_session=SessionLocal):
    db = make_session()
    try:
        job = db.get(ImportJob, job_id)
        job.status = "failed"
        job.error = message
        job.finished_at = datetime.now(timezone.utc)
        job.locked_until = None
        db.commit()
    finally:
        db.close()

# applies a whole job in one transaction. either every row lands and the job is
# marked done in the same commit or nothing happens at all
def run_job(job_id: int, make_session=SessionLocal):
    db = make_session()
    try:
        job = db.get(ImportJob, job_id)
        rows = parse_csv(job.csv_text)

        names = {name for _, name, _, _ in rows}
        # locked in id order so two jobs can't get stuck waiting on each other
        supplies = db.scalars(
            select(Supply)
            .where(Supply.user_id == job.user_id, Supply.name.in_(names))
            .order_by(Supply.id)
            .with_for_update()
        ).all()
        by_name = {s.name: s for s in supplies}

        # stock without this job's own rows. running a job again starts from the
        # same place and lands on the same answer
        own_rows = f"import-{job.id}-row-%"
        totals = dict(
            db.execute(
                select(StockMovement.supply_id, func.sum(StockMovement.delta))
                .where(
                    StockMovement.supply_id.in_([s.id for s in supplies]),
                    StockMovement.idempotency_key.not_like(own_rows),
                )
                .group_by(StockMovement.supply_id)
            ).all()
        )

        new_rows = []
        for n, name, delta, reason in rows:
            supply = by_name.get(name)
            if supply is None:
                raise ImportProblem(f"row {n}: you don't have a supply called '{name}'")
            totals[supply.id] = int(totals.get(supply.id, 0)) + delta
            if totals[supply.id] < 0:
                raise ImportProblem(f"row {n}: that would take '{name}' below zero")
            new_rows.append(
                {
                    "user_id": job.user_id,
                    "supply_id": supply.id,
                    "delta": delta,
                    "reason": reason,
                    "idempotency_key": f"import-{job.id}-row-{n}",
                }
            )

        # a row that's already there gets skipped instead of counted again
        db.execute(
            insert(StockMovement)
            .values(new_rows)
            .on_conflict_do_nothing(index_elements=["user_id", "idempotency_key"])
        )
        job.status = "done"
        job.error = None
        job.finished_at = datetime.now(timezone.utc)
        job.locked_until = None
        db.commit()
    except ImportProblem as problem:
        # bad data won't fix itself and retrying is pointless. fail it and say why
        db.rollback()
        mark_failed(job_id, problem.message, make_session)
    except Exception:
        # something unexpected like the db dropping out. leave the job alone
        # the lease runs out and the next poll picks it up again
        db.rollback()
        log.exception("import job %s hit an error", job_id)
    finally:
        db.close()

def worker_loop(stop: threading.Event):
    while not stop.is_set():
        try:
            job_id = claim_job()
            if job_id is not None:
                run_job(job_id)
                continue
        except Exception:
            log.exception("worker hit an error")
        stop.wait(POLL_SECONDS)
