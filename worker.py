"""worker.py - background jobs, in a process separate from the API:   python worker.py

All state is in PostgreSQL, so restarts lose nothing. Jobs are claimed with FOR UPDATE SKIP LOCKED, so running
several workers is safe and spreads the load.
"""

import logging
import os
import signal
import smtplib
import socket
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert

import ai_service
import database as db
import mailer
import planner
import reminders
from config import get_settings
from models import EmailJob, Medicine, OneTimeToken, RateLimit, RefreshSession, WorkerHeartbeat

log = logging.getLogger("healix.worker")
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
EMAIL_ATTEMPTS = 5
REVIEW_ATTEMPTS = 4


# ---------------------------------------------------------------- jobs: each returns how much it did

def plan():
    with db.session() as s:
        return planner.plan_batch(s)


def enqueue():
    with db.session() as s:
        return reminders.enqueue_due(s)


def expire():
    with db.session() as s:
        planner.expire_missed(s)
    return 0


def deliver(pool, stop=None):
    """Keeps every sender busy until the queue is empty; one slow message never holds up the rest."""
    threads, running, count = get_settings().reminder_threads, set(), 0
    while True:
        if len(running) <= threads and not (stop and stop.is_set()):
            with db.session() as s:
                ids = reminders.claim(s, threads * 2 - len(running))
            running |= {pool.submit(reminders.deliver, i) for i in ids}
            count += len(ids)
        if not running:
            return count
        done, running = wait(running, return_when=FIRST_COMPLETED)
        for job in done:
            if e := job.exception():     # one bad row must not stop the others; its lock expires to 'unknown'
                log.error("reminder delivery error: %s", type(e).__name__)


def send_emails(limit=20):
    now = db.utcnow()
    with db.session() as s:
        jobs = s.scalars(select(EmailJob).where(
            or_(EmailJob.status == "queued", (EmailJob.status == "sending") & (EmailJob.locked_until < now)),
            EmailJob.send_after <= now).order_by(EmailJob.send_after).limit(limit)
            .with_for_update(skip_locked=True)).all()
        for j in jobs:
            j.status, j.locked_until, j.attempts = "sending", now + timedelta(seconds=120), j.attempts + 1
    for j in jobs:
        values = {"status": "sent", "sent_at": db.utcnow(), "body": None, "last_error": None, "locked_until": None}
        try:
            mailer.send_now(j.recipient, j.subject, j.body or "")
        except (OSError, smtplib.SMTPException) as e:
            log.warning("email %s failed: %s", j.id, type(e).__name__)
            values = {"last_error": type(e).__name__, "locked_until": None, "status": "queued",
                      "send_after": db.utcnow() + timedelta(seconds=30 * 2 ** j.attempts)}
            if j.attempts >= EMAIL_ATTEMPTS:
                values.update(status="failed", body=None)
        with db.session() as s:
            s.execute(update(EmailJob).where(EmailJob.id == j.id).values(**values))
    return len(jobs)


def _review(medicine_id, attempts):
    values = {"review_status": "done"}
    try:
        if not ai_service.review_medicine(medicine_id):
            values = {"review_status": "failed"}
    except ai_service.AIError:
        values = {"review_status": "failed"} if attempts >= REVIEW_ATTEMPTS else {
            "review_status": "queued", "review_next_at": db.utcnow() + timedelta(seconds=60 * 2 ** attempts)}
    with db.session() as s:           # an edit during the review queued it again: leave that alone
        s.execute(update(Medicine).where(Medicine.id == medicine_id, Medicine.review_status == "working")
                  .values(**values))


def review(pool):
    now = db.utcnow()
    with db.session() as s:
        meds = s.scalars(select(Medicine).where(
            Medicine.review_status.in_(("queued", "working")), Medicine.review_next_at <= now)
            .order_by(Medicine.review_next_at).limit(4).with_for_update(skip_locked=True)).all()
        for m in meds:                # 'working' rows become claimable again if the worker dies
            m.review_status, m.review_attempts = "working", m.review_attempts + 1
            m.review_next_at = now + timedelta(minutes=5)
    for job in [pool.submit(_review, m.id, m.review_attempts) for m in meds]:
        try:
            job.result()
        except Exception as e:  # noqa: BLE001
            log.error("medicine review error: %s", type(e).__name__)
    return len(meds)


def heartbeat():
    now = db.utcnow()
    with db.session() as s:
        s.execute(insert(WorkerHeartbeat).values(worker_id=WORKER_ID, beat_at=now)
                  .on_conflict_do_update(index_elements=["worker_id"], set_={"beat_at": now}))
    return 0


def cleanup():
    now = db.utcnow()
    with db.session() as s:
        s.execute(delete(RateLimit).where(RateLimit.window_start < now - timedelta(days=2)))
        s.execute(delete(OneTimeToken).where(OneTimeToken.expires_at < now - timedelta(days=1)))
        s.execute(delete(RefreshSession).where(RefreshSession.expires_at < now))
        s.execute(delete(EmailJob).where(EmailJob.created_at < now - timedelta(days=30)))
        s.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.beat_at < now - timedelta(days=1)))
    return 0


# ---------------------------------------------------------------- loop

def _loop(stop, name, job, every):
    while not stop.is_set():
        did = 0
        try:
            did = job()
        except Exception as e:  # noqa: BLE001  (e.g. the database restarting) try again next round
            log.error("%s: %s", name, type(e).__name__)
        if not did:                   # keep going without a pause while there is work
            stop.wait(every)


def start(stop):
    cfg = get_settings()
    senders = ThreadPoolExecutor(cfg.reminder_threads, "sender")
    reviewers = ThreadPoolExecutor(4, "reviewer")
    jobs = [("plan", plan, 20), ("enqueue", enqueue, 2), ("deliver", lambda: deliver(senders, stop), 1),
            ("expire", expire, 20), ("email", send_emails, 2), ("review", lambda: review(reviewers), 2),
            ("heartbeat", heartbeat, 15), ("cleanup", cleanup, 3600)]
    threads = [threading.Thread(target=_loop, args=(stop, *j), name=j[0], daemon=True) for j in jobs]
    for t in threads:
        t.start()
    return threads


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    for name in ("httpx", "httpx2", "google_genai"):     # request URLs and per-call notes are noise here
        logging.getLogger(name).setLevel(logging.WARNING)
    cfg = get_settings()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    threads = start(stop)
    log.info("worker %s started (email: %s, WhatsApp: %s, AI: %s)", WORKER_ID, cfg.email_backend,
             "configured" if cfg.whatsapp_ready else "not configured", "configured" if cfg.gemini_key else "not configured")
    while not stop.is_set():
        time.sleep(0.5)
    log.info("stopping")
    for t in threads:
        t.join(30)


if __name__ == "__main__":
    main()
