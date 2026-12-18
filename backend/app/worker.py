"""Job worker on a Postgres queue (SELECT ... FOR UPDATE SKIP LOCKED; no Redis).
Runs as a thread inside the API (WORKER_ENABLED=true) or standalone: python -m app.worker"""
import logging
import threading
import time
import traceback

from sqlalchemy import select, update

from . import services
from .config import get_settings
from .db import SessionLocal, is_outage, retry_on_outage, wait_for_db
from .models import Job
from .storage import LocalStorage

log = logging.getLogger('worker')
MAX_ATTEMPTS = 3


def claim(db) -> Job | None:
    def attempt() -> Job | None:
        job = db.scalar(select(Job).where(Job.status == 'queued').order_by(Job.id).limit(1).with_for_update(skip_locked=True))
        if job:
            job.status, job.attempts = 'running', job.attempts + 1
            db.commit()
        return job
    return retry_on_outage(db, attempt)


def run_one() -> bool:
    settings = get_settings()
    storage = LocalStorage(settings.resolved_storage())
    with SessionLocal() as db:
        job = claim(db)
        if job is None:
            return False
        job_id, kind, payload = job.id, job.kind, dict(job.payload)
    log.info('job %s %s %s', job_id, kind, payload)
    outage = False
    try:
        with SessionLocal() as db:
            if kind == 'extract':
                services.process_upload(db, settings, storage, payload['upload_id'])
            elif kind == 'match':
                services.run_matching(db, settings, payload['receipt_id'])
            else:
                raise ValueError(f'unknown job kind {kind}')
        status, error = 'done', None
    except Exception as e:
        log.error('job %s failed: %s', job_id, e)
        outage = is_outage(e)
        error = ''.join(traceback.format_exception(e))[-4000:]
        status = 'failed'

    def finish() -> None:
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if outage:  # the database failed, not the job: it goes back without using up a try
                job.status, job.attempts = 'queued', job.attempts - 1
            else:
                if status == 'failed' and job.attempts < MAX_ATTEMPTS and kind == 'match':
                    job.status = 'queued'   # transient LLM errors; extraction failures are shown to the user instead
                else:
                    job.status = status
                job.error = error
            db.commit()
    if outage:
        wait_for_db()
    with SessionLocal() as db:
        retry_on_outage(db, finish)
    return True


def recover_stale():
    """Jobs left 'running' by a crashed process go back to the queue."""
    with SessionLocal() as db:
        db.execute(update(Job).where(Job.status == 'running').values(status='queued'))
        db.commit()


def loop(stop: threading.Event | None = None):
    poll = get_settings().worker_poll_seconds
    recover_stale()
    while not (stop and stop.is_set()):
        try:
            if not run_one():
                time.sleep(poll)
        except Exception:   # DB hiccup: keep the worker alive
            log.exception('worker loop error')
            time.sleep(poll * 5)


def drain(max_jobs: int = 1000) -> int:
    """Process queued jobs until the queue is empty (tests, CLI)."""
    n = 0
    while n < max_jobs and run_one():
        n += 1
    return n


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(message)s')
    loop()
