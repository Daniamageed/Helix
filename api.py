"""api.py - HTTP API (FastAPI).      uvicorn api:app --port 8000

Every health endpoint takes the user from the access token (never from the request) and passes user.id into the
query. A row that belongs to someone else is answered exactly like a row that does not exist: 404.
"""

import asyncio
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout

import ai_service
import auth
import catalog
import chat_service
import database as db
import devices
import doses
import mailer
import planner
import push
import whatsapp
from config import get_settings
from models import (CareLink, ChatMessage, Conversation, DoseEvent, Medicine, Notice, NotificationPreference,
                    PatientProfile, Reminder, Schedule, User, WorkerHeartbeat)
from schemas import (CareLinkIn, ChatIn, CodeIn, DoseStatusIn, MedicineIn, NotificationSettingsIn, PatientIn,
                     PhoneIn, QuantityIn, SnoozeIn)
from security import CurrentUser, burst_limit, client_ip, current_user, hash_code, hit, require_role

log = logging.getLogger("healix.api")
MAX_BODY = 256 * 1024
MAX_MEDICINES = 100
_ai_slots = None


@asynccontextmanager
async def lifespan(_app):
    global _ai_slots
    if not logging.getLogger("healix").handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        logging.getLogger("healix").addHandler(handler)
        logging.getLogger("healix").setLevel(logging.INFO)
    _ai_slots = asyncio.Semaphore(get_settings().gemini_max_concurrency)
    yield
    db.get_engine().dispose()


cfg = get_settings()
app = FastAPI(title="Healix API", version="2.0", lifespan=lifespan,
              docs_url=None if cfg.production else "/docs", redoc_url=None,
              openapi_url=None if cfg.production else "/openapi.json")


# ---------------------------------------------------------------- middleware and errors

class Guard:
    """Body size limit, per-IP ceiling, security headers and an access log without personal data."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started, status, size = time.perf_counter(), 500, 0
        docs = scope["path"] in ("/docs", "/openapi.json")

        async def limited_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                raise HTTPException(413, "Request is too large")
            return message

        async def guarded_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                           (b"referrer-policy", b"no-referrer"), (b"cache-control", b"no-store"),
                           (b"cross-origin-resource-policy", b"same-origin"),
                           (b"permissions-policy", b"camera=(), microphone=(), geolocation=()")]
                if not docs:
                    headers.append((b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"))
                if get_settings().production:
                    headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                message = {**message, "headers": [*message.get("headers", []), *headers]}
            await send(message)

        sent = dict(scope["headers"])
        length, secret = sent.get(b"content-length", b"0"), get_settings().proxy_secret
        try:
            if secret and scope["path"] != "/api/health":         # the host's own health check has no secret
                if not secrets.compare_digest(sent.get(b"x-healix-proxy", b""), secret.encode()):
                    return await JSONResponse({"detail": "Please use the website address"}, 403)(scope, receive, guarded_send)
                visitor = sent.get(b"x-vercel-forwarded-for") or sent.get(b"x-forwarded-for") or b"unknown"
                scope = {**scope, "client": (visitor.decode("latin-1").split(",")[0].strip()[:64], 0)}
            if length.isdigit() and int(length) > MAX_BODY:
                return await JSONResponse({"detail": "Request is too large"}, 413)(scope, receive, guarded_send)
            await self.app(scope, limited_receive, guarded_send)
        finally:
            route = getattr(scope.get("route"), "path", "-")       # the template, so ids are not logged
            ms = (time.perf_counter() - started) * 1000
            if status >= 500 or ms > 2000:
                log.warning("%s %s %s %.0fms", scope["method"], route, status, ms)


app.add_middleware(Guard)
app.add_middleware(CORSMiddleware, allow_origins=cfg.allowed_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, exc):
    """Readable messages, without echoing the submitted values (they may be passwords or health data)."""
    return JSONResponse({"detail": [{"field": ".".join(str(p) for p in e["loc"][1:]),
                                     "msg": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]}, 422)


@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeout)
async def database_busy(_request, exc):
    log.error("database unavailable: %s", type(exc).__name__)
    return JSONResponse({"detail": "The service is busy. Please try again."}, 503, headers={"Retry-After": "2"})


@app.exception_handler(Exception)
async def unexpected(_request, exc):
    log.error("unhandled %s", type(exc).__name__)
    return JSONResponse({"detail": "Something went wrong"}, 500)


app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(push.router)


# ---------------------------------------------------------------- health

@app.get("/api/health")
def health(request: Request):
    burst_limit(f"ip:{client_ip(request)}")
    with db.session() as s:
        beat = s.scalar(select(func.max(WorkerHeartbeat.beat_at)))
    return {"ok": True, "worker": bool(beat and db.utcnow() - beat < timedelta(seconds=60))}


# ---------------------------------------------------------------- output helpers

def _review_out(r):
    return r and {"usage_text": r.usage_text or "", "benefits": r.benefits or "", "warnings": r.warnings,
                  "advice": r.advice or "", "severity": r.severity, "source": r.source, "reviewed_at": r.reviewed_at}


def _medicine_out(m):
    return {"id": m.id, "name": m.name, "dose": m.dose, "instructions": m.instructions, "quantity": m.quantity,
            "low_threshold": m.low_threshold, "start_date": m.start_date, "end_date": m.end_date,
            "drug_id": m.drug_id, "times": sorted({x.time_of_day.strftime("%H:%M") for x in m.schedules}),
            "schedules": [{"time": x.time_of_day.strftime("%H:%M"), "frequency": x.frequency,
                           "days_of_week": x.days_of_week, "interval_days": x.interval_days} for x in m.schedules],
            "review": _review_out(m.review), "review_status": "queued" if m.review_status == "working" else m.review_status}


def _event_out(e, name, dose):
    return {"id": e.id, "medicine_id": e.medicine_id, "name": name, "dose": dose, "due_at": e.due_at,
            "status": e.status, "responded_at": e.responded_at, "snoozed_until": e.snoozed_until}


def _own_medicine(s, user, medicine_id, lock=False):
    q = select(Medicine).where(Medicine.id == medicine_id, Medicine.user_id == user.id)
    med = s.scalar(q.with_for_update() if lock else q)
    if med is None:
        raise HTTPException(404, "Medicine not found")
    return med


def _events(s, user_id, *where, order, limit):
    rows = s.execute(select(DoseEvent, Medicine.name, Medicine.dose)
                     .join(Medicine, (Medicine.id == DoseEvent.medicine_id) & (Medicine.user_id == DoseEvent.user_id))
                     .where(DoseEvent.user_id == user_id, *where).order_by(*order).limit(limit)).all()
    return [_event_out(*r) for r in rows]


def _event_page(s, user_id, limit, before, *where):
    """Keyset pagination: stays fast however long the history gets."""
    if before is not None:
        edge = s.scalar(select(DoseEvent.due_at).where(DoseEvent.id == before, DoseEvent.user_id == user_id))
        if edge is None:
            raise HTTPException(404, "Page not found")
        where = (*where, (DoseEvent.due_at < edge) | ((DoseEvent.due_at == edge) & (DoseEvent.id < before)))
    items = _events(s, user_id, *where, order=(DoseEvent.due_at.desc(), DoseEvent.id.desc()), limit=limit + 1)
    more = len(items) > limit
    return {"items": items[:limit], "next": items[limit - 1]["id"] if more else None}


# ---------------------------------------------------------------- health profile

def _patient_out(p):
    return {"age": p and p.age, "sex": p and p.sex, "weight_kg": p and p.weight_kg,
            "conditions": (p and p.conditions) or "", "allergies": (p and p.allergies) or "",
            "other_meds": (p and p.other_meds) or "", "ai_consent": bool(p and p.ai_consent)}


@app.get("/api/patient")
def get_patient(user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        return _patient_out(s.get(PatientProfile, user.id))


@app.put("/api/patient")
def put_patient(body: PatientIn, user: CurrentUser = Depends(current_user)):
    values = {**body.model_dump(), "updated_at": func.now()}
    with db.session() as s:
        s.execute(insert(PatientProfile).values(user_id=user.id, **values)
                  .on_conflict_do_update(index_elements=["user_id"], set_=values))
        return _patient_out(s.get(PatientProfile, user.id))


# ---------------------------------------------------------------- medicines

def _local_today(user):
    return datetime.now(ZoneInfo(user.timezone)).date()


def _apply(s, med, body, user):
    med.name, med.dose, med.instructions = body.name, body.dose, body.instructions
    med.quantity, med.low_threshold = body.quantity, body.low_threshold
    med.start_date = body.start_date or med.start_date or _local_today(user)
    med.end_date = body.end_date
    if med.end_date and med.end_date < med.start_date:
        raise HTTPException(422, "The end date is before the start date")
    med.drug_id = catalog.find_drug_id(s, body.name)
    med.updated_at = db.utcnow()


def _set_schedules(s, med, body):
    s.execute(delete(Schedule).where(Schedule.medicine_id == med.id, Schedule.user_id == med.user_id))
    s.add_all(Schedule(user_id=med.user_id, medicine_id=med.id, time_of_day=x.time, frequency=x.frequency,
                       days_of_week=x.days_of_week, interval_days=x.interval_days) for x in body.schedules)
    s.flush()
    s.refresh(med, ["schedules"])


def _queue_review(s, med, user):
    med.review_status, med.review_attempts, med.review_next_at = "queued", 0, db.utcnow()
    ai_service.rule_check(s, med, s.get(PatientProfile, user.id), user.language)


@app.get("/api/medicines")
def list_medicines(user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        return [_medicine_out(m) for m in s.scalars(select(Medicine).where(Medicine.user_id == user.id)
                                                    .order_by(Medicine.name, Medicine.id).limit(MAX_MEDICINES))]


@app.post("/api/medicines", status_code=201)
def create_medicine(body: MedicineIn, user: CurrentUser = Depends(current_user)):
    """Saves and schedules at once; the AI review follows in the background (review_status)."""
    with db.session() as s:
        s.execute(select(User.id).where(User.id == user.id).with_for_update())     # makes the limit race-free
        if s.scalar(select(func.count()).select_from(Medicine).where(Medicine.user_id == user.id)) >= MAX_MEDICINES:
            raise HTTPException(409, f"You can keep up to {MAX_MEDICINES} medicines")
        med = Medicine(user_id=user.id)
        _apply(s, med, body, user)
        s.add(med)
        s.flush()
        _set_schedules(s, med, body)
        planner.plan_medicine(s, med, user.timezone)
        _queue_review(s, med, user)
        s.flush()
        s.refresh(med, ["review"])
        return _medicine_out(med)


@app.get("/api/medicines/{medicine_id}")
def get_medicine(medicine_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        return _medicine_out(_own_medicine(s, user, medicine_id))


@app.put("/api/medicines/{medicine_id}")
def edit_medicine(medicine_id: int, body: MedicineIn, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        med = _own_medicine(s, user, medicine_id, lock=True)
        changed = (med.name, med.dose, med.instructions) != (body.name, body.dose, body.instructions)
        _apply(s, med, body, user)
        _set_schedules(s, med, body)
        planner.replan_medicine(s, med, user.timezone)
        if changed:
            _queue_review(s, med, user)
        s.flush()
        s.refresh(med, ["review"])
        return _medicine_out(med)


@app.delete("/api/medicines/{medicine_id}")
def delete_medicine(medicine_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if not s.execute(delete(Medicine).where(Medicine.id == medicine_id, Medicine.user_id == user.id)).rowcount:
            raise HTTPException(404, "Medicine not found")
    return {"deleted": True}


@app.put("/api/medicines/{medicine_id}/quantity")
def set_quantity(medicine_id: int, body: QuantityIn, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        med = _own_medicine(s, user, medicine_id, lock=True)
        med.quantity = body.quantity
        if med.quantity > med.low_threshold:
            s.execute(update(Notice).where(Notice.medicine_id == med.id, Notice.user_id == user.id,
                                           Notice.dismissed_at.is_(None)).values(dismissed_at=func.now()))
        return _medicine_out(med)


@app.post("/api/medicines/{medicine_id}/review")
def recheck_medicine(medicine_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        _own_medicine(s, user, medicine_id)
    hit(f"review:{user.id}", 20, 3600)
    with db.session() as s:
        med = _own_medicine(s, user, medicine_id, lock=True)
        _queue_review(s, med, user)
        return _medicine_out(med)


@app.post("/api/medicines/{medicine_id}/take")
def take_medicine(medicine_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        med = doses.take_medicine(s, user.id, medicine_id)
        if med is None:
            raise HTTPException(404, "Medicine not found")
        return {"remaining": med.quantity}


# ---------------------------------------------------------------- doses

@app.get("/api/doses/today")
def doses_today(user: CurrentUser = Depends(current_user)):
    tz = ZoneInfo(user.timezone)
    today = _local_today(user)
    start = datetime.combine(today, datetime.min.time(), tz)
    end = datetime.combine(today + timedelta(days=1), datetime.min.time(), tz)
    with db.session() as s:
        return _events(s, user.id, DoseEvent.due_at >= start, DoseEvent.due_at < end,
                       order=(DoseEvent.due_at, DoseEvent.id), limit=500)


@app.get("/api/doses/upcoming")
def doses_upcoming(days: int = Query(7, ge=1, le=7), limit: int = Query(100, ge=1, le=500),
                   user: CurrentUser = Depends(current_user)):
    now = db.utcnow()
    with db.session() as s:
        return _events(s, user.id, DoseEvent.status == "pending", DoseEvent.due_at > now,
                       DoseEvent.due_at <= now + timedelta(days=days),
                       order=(DoseEvent.due_at, DoseEvent.id), limit=limit)


@app.get("/api/history")
def history(limit: int = Query(50, ge=1, le=200), before: int | None = None,
            status: str | None = Query(None, pattern="^(taken|missed|skipped)$"), medicine_id: int | None = None,
            user: CurrentUser = Depends(current_user)):
    where = [DoseEvent.status == status if status else DoseEvent.status != "pending"]
    if medicine_id is not None:
        where.append(DoseEvent.medicine_id == medicine_id)
    with db.session() as s:
        return _event_page(s, user.id, limit, before, *where)


@app.post("/api/doses/{event_id}/status")
def set_dose_status(event_id: int, body: DoseStatusIn, user: CurrentUser = Depends(current_user)):
    try:
        with db.session() as s:
            result = doses.set_status(s, user.id, event_id, body.status)
            if result is None:
                raise HTTPException(404, "Dose not found")
            event, med = result
            return {"dose": _event_out(event, med.name, med.dose), "remaining": med.quantity}
    except ValueError as e:
        raise HTTPException(409, str(e)) from None


def _adherence(s, user_id, days):
    now = db.utcnow()
    since = now - timedelta(days=days)
    result = doses.adherence_summary(s, user_id, since, now)
    result["summary"]["days"] = days
    result["events"] = _event_page(s, user_id, 50, None, DoseEvent.due_at >= since, DoseEvent.due_at <= now)["items"]
    return result


@app.get("/api/adherence")
def adherence(days: int = Query(7, ge=1, le=90), user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        return _adherence(s, user.id, days)


# ---------------------------------------------------------------- in-app alerts

@app.get("/api/alerts")
def alerts(user: CurrentUser = Depends(current_user)):
    now = db.utcnow()
    with db.session() as s:
        rows = s.execute(select(DoseEvent, Medicine)
                         .join(Medicine, (Medicine.id == DoseEvent.medicine_id) & (Medicine.user_id == DoseEvent.user_id))
                         .where(DoseEvent.user_id == user.id, DoseEvent.status == "pending", DoseEvent.due_at <= now,
                                (DoseEvent.snoozed_until.is_(None)) | (DoseEvent.snoozed_until <= now))
                         .order_by(DoseEvent.due_at).limit(20)).all()
        notices = s.scalars(select(Notice).where(Notice.user_id == user.id, Notice.dismissed_at.is_(None))
                            .order_by(Notice.id).limit(20)).all()
        out = []
        for e, m in rows:
            severity = m.review.severity if m.review else "unknown"
            out.append({"id": f"d{e.id}", "kind": "dose", "medicine_id": m.id, "name": m.name, "dose": m.dose,
                        "title": m.name, "text": f"{m.name} ({m.dose})", "instructions": m.instructions,
                        "due_at": e.due_at, "created_at": e.snoozed_until or e.due_at, "severity": severity,
                        "benefits": (m.review.benefits or m.review.usage_text or "") if m.review else "",
                        "warnings": m.review.warnings[:3] if m.review and severity in ("caution", "serious") else []})
        out += [{"id": f"n{n.id}", "kind": "info", "medicine_id": n.medicine_id, "title": n.title, "text": n.text,
                 "created_at": n.created_at} for n in notices]
    return out


def _alert_id(alert_id, kind):
    if alert_id[:1] != kind or not alert_id[1:].isdecimal() or len(alert_id) > 19:
        raise HTTPException(404, "Alert not found")
    return int(alert_id[1:])


@app.post("/api/alerts/{alert_id}/taken")
def alert_taken(alert_id: str, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if doses.set_status(s, user.id, _alert_id(alert_id, "d"), "taken") is None:
            raise HTTPException(404, "Alert not found")
    return {"ok": True}


@app.post("/api/alerts/{alert_id}/snooze")
def alert_snooze(alert_id: str, body: SnoozeIn = SnoozeIn(), user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if not doses.snooze(s, user.id, _alert_id(alert_id, "d"), body.minutes):
            raise HTTPException(404, "Alert not found")
    return {"ok": True}


@app.post("/api/alerts/{alert_id}/dismiss")
def alert_dismiss(alert_id: str, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if not s.execute(update(Notice).where(Notice.id == _alert_id(alert_id, "n"), Notice.user_id == user.id)
                         .values(dismissed_at=func.now())).rowcount:
            raise HTTPException(404, "Alert not found")
    return {"ok": True}


# ---------------------------------------------------------------- assistant

@app.post("/api/chat")
async def chat(body: ChatIn, user: CurrentUser = Depends(current_user)):
    """No database connection is held while waiting for Gemini."""
    try:
        meds, focus, past, profile = await run_in_threadpool(
            chat_service.begin, user.id, body.message, body.conversation_id, body.medicine_id)
        if chat_service.is_emergency(body.message):        # always answered, whatever the limits say
            reply = chat_service.emergency_reply(body.message)
        else:
            await run_in_threadpool(hit, f"ai:{user.id}", cfg.ai_per_minute, 60)
            await run_in_threadpool(hit, f"ai-day:{user.id}", cfg.ai_per_day, 86400)
            try:
                labels = await run_in_threadpool(chat_service.fetch_labels, focus)
                async with asyncio.timeout(cfg.gemini_timeout):       # all attempts together: a person is waiting
                    async with _ai_slots:
                        reply = await chat_service.ai_reply(body.message, meds, focus, past, profile, labels)
            except (ai_service.AIError, TimeoutError) as e:
                log.warning("assistant fell back: %s", e if isinstance(e, ai_service.AIError) else "timeout")
                reply = chat_service.offline_reply(body.message, focus)
        conversation_id = await run_in_threadpool(
            chat_service.store, user.id, body.conversation_id, body.message, reply)
    except LookupError as e:
        raise HTTPException(404, str(e.args[0])) from None
    return {**reply, "conversation_id": conversation_id}


@app.get("/api/conversations")
def conversations(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=10_000),
                  user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        rows = s.scalars(select(Conversation).where(Conversation.user_id == user.id)
                         .order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(limit).offset(offset))
        return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if not s.scalar(select(Conversation.id).where(Conversation.id == conversation_id, Conversation.user_id == user.id)):
            raise HTTPException(404, "Conversation not found")
        rows = s.scalars(select(ChatMessage).where(ChatMessage.conversation_id == conversation_id,
                                                   ChatMessage.user_id == user.id)
                         .order_by(ChatMessage.id.desc()).limit(200)).all()[::-1]
        return {"id": conversation_id, "messages": [
            {"role": m.role, "text": m.text, "created_at": m.created_at, **(m.meta or {})} for m in rows]}


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if not s.execute(delete(Conversation).where(Conversation.id == conversation_id,
                                                    Conversation.user_id == user.id)).rowcount:
            raise HTTPException(404, "Conversation not found")
    return {"deleted": True}


# ---------------------------------------------------------------- notification settings

def _pref(s, user, lock=False):
    s.execute(insert(NotificationPreference).values(user_id=user.id).on_conflict_do_nothing())
    q = select(NotificationPreference).where(NotificationPreference.user_id == user.id)
    return s.scalar(q.with_for_update() if lock else q)


def _pref_out(s, p):
    return {"whatsapp_number": p.whatsapp_number, "whatsapp_verified": p.whatsapp_verified_at is not None,
            "whatsapp_consent_at": p.whatsapp_consent_at, "whatsapp_enabled": p.whatsapp_enabled,
            "whatsapp_available": cfg.whatsapp_route is not None, "whatsapp_test": cfg.whatsapp_route == "test",
            "whatsapp_replies": cfg.whatsapp_route == "meta", "email_enabled": p.email_enabled,
            "push_browsers": push.count(s, p.user_id),
            "followup_minutes": p.followup_minutes, "code_pending": bool(p.otp_expires_at and p.otp_expires_at > db.utcnow())}


@app.get("/api/notifications/settings")
def notification_settings(user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        return _pref_out(s, _pref(s, user))


@app.patch("/api/notifications/settings")
def update_notification_settings(body: NotificationSettingsIn, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        p = _pref(s, user, lock=True)
        if body.whatsapp_enabled and not (p.whatsapp_verified_at and p.whatsapp_consent_at):
            raise HTTPException(409, "Verify your WhatsApp number first")
        for key, value in body.model_dump(exclude_none=True).items():
            setattr(p, key, value)
        p.updated_at = db.utcnow()
        return _pref_out(s, p)


@app.post("/api/notifications/test")
def test_message(user: CurrentUser = Depends(current_user)):
    """A message right now on the ways that are on, so nobody has to wait for a dose to see that it works.
    WhatsApp is left out: each of its messages is counted or paid for."""
    hit(f"test-message:{user.id}", 6, 3600)
    with db.session() as s:
        email = _pref(s, user).email_enabled
        if email:
            mailer.queue(s, user.email, "test", user.language, cfg.frontend_url)
    title, text = (("رسالة تجريبية من Healix", "الإشعارات تعمل على هذا الجهاز.") if user.language == "ar" else
                   ("Healix test message", "Notifications work on this device."))
    sent = push.notify(user.id, title, text, "test", 300)
    if sent is None and not email:
        raise HTTPException(409, "Turn on phone notifications or email first")
    if sent and sent.outcome != "accepted":
        log.warning("test notification %s: %s", sent.outcome, sent.code)
        if not email:
            raise HTTPException(502, "The notification could not be sent. Turn it off and on again.")
    return {"push": bool(sent and sent.outcome == "accepted"), "email": email}


@app.post("/api/notifications/whatsapp/start", status_code=202)
def whatsapp_start(body: PhoneIn, user: CurrentUser = Depends(current_user)):
    """Records consent and sends a one-time code to prove ownership of the number."""
    try:
        number = whatsapp.normalize_number(body.phone)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    if not cfg.whatsapp_route:
        raise HTTPException(503, "WhatsApp is not configured on this server yet")
    hit(f"otp:{user.id}", 5, 3600)
    hit(f"otp-number:{number}", 5, 3600)       # nobody can flood someone else's phone
    code = f"{secrets.randbelow(10 ** 6):06d}"
    with db.session() as s:
        p = _pref(s, user, lock=True)
        p.otp_number, p.otp_hash, p.otp_attempts = number, hash_code(user.id, number, code), 0
        p.otp_expires_at = db.utcnow() + timedelta(minutes=10)
    result = whatsapp.send_code(number, user.language, code)
    if result.code == "test_number_only":
        raise HTTPException(409, "WhatsApp is in test mode and reaches only the phone that asked for the test key")
    if result.code == "test_limit_reached":
        raise HTTPException(409, "The 25 WhatsApp test messages are used up")
    if result.outcome in ("failed", "retry"):
        log.warning("WhatsApp code not sent: %s", result.code)
        raise HTTPException(502, "WhatsApp could not send the code. Check the number and try again.")
    return {"ok": True, "number": number}


@app.post("/api/notifications/whatsapp/verify")
def whatsapp_verify(body: CodeIn, user: CurrentUser = Depends(current_user)):
    hit(f"otp-verify:{user.id}", 20, 3600)
    with db.session() as s:
        p = _pref(s, user, lock=True)
        now = db.utcnow()
        live = p.otp_hash and p.otp_expires_at > now and p.otp_attempts < 5
        ok = live and secrets.compare_digest(p.otp_hash, hash_code(user.id, p.otp_number, body.code))
        if live and not ok:
            p.otp_attempts += 1
        if ok:
            p.whatsapp_number, p.whatsapp_verified_at, p.whatsapp_consent_at = p.otp_number, now, now
            p.whatsapp_consent_version, p.whatsapp_enabled = whatsapp.CONSENT_VERSION, True
            p.otp_hash = p.otp_number = p.otp_expires_at = None
        out = _pref_out(s, p)
    if not ok:
        raise HTTPException(400, "The code is wrong or has expired")
    return out


@app.delete("/api/notifications/whatsapp")
def whatsapp_remove(user: CurrentUser = Depends(current_user)):
    """Withdraws consent and forgets the number."""
    with db.session() as s:
        p = _pref(s, user, lock=True)
        p.whatsapp_enabled = False
        p.whatsapp_number = p.whatsapp_verified_at = p.whatsapp_consent_at = p.whatsapp_consent_version = None
        p.otp_hash = p.otp_number = p.otp_expires_at = None
        return _pref_out(s, p)


@app.get("/api/notifications/log")
def notification_log(limit: int = Query(30, ge=1, le=100), before: int | None = None,
                     user: CurrentUser = Depends(current_user)):
    q = (select(Reminder, DoseEvent.due_at, Medicine.name)
         .join(DoseEvent, (DoseEvent.id == Reminder.dose_event_id) & (DoseEvent.user_id == Reminder.user_id))
         .join(Medicine, Medicine.id == DoseEvent.medicine_id).where(Reminder.user_id == user.id))
    if before is not None:
        q = q.where(Reminder.id < before)
    with db.session() as s:
        rows = s.execute(q.order_by(Reminder.id.desc()).limit(limit + 1)).all()
    items = [{"id": r.id, "name": name, "due_at": due, "channel": r.channel, "kind": r.kind, "status": r.status,
              "attempts": r.attempts, "error_code": r.error_code, "created_at": r.created_at, "sent_at": r.sent_at,
              "delivered_at": r.delivered_at, "read_at": r.read_at} for r, due, name in rows[:limit]]
    return {"items": items, "next": items[-1]["id"] if len(rows) > limit else None}


# ---------------------------------------------------------------- WhatsApp webhook (called by Meta)

@app.get("/api/webhooks/whatsapp")
def whatsapp_subscribe(request: Request):
    q = request.query_params
    if (q.get("hub.mode") == "subscribe" and cfg.wa_verify_token and
            secrets.compare_digest(q.get("hub.verify_token", "").encode(), cfg.wa_verify_token.encode())):
        return PlainTextResponse(q.get("hub.challenge", "")[:200])
    raise HTTPException(403, "Forbidden")


@app.post("/api/webhooks/whatsapp")
async def whatsapp_webhook(request: Request):
    raw = await request.body()
    if not whatsapp.valid_signature(raw, request.headers.get("x-hub-signature-256")):
        raise HTTPException(403, "Forbidden")
    try:
        payload = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON") from None

    def apply():
        with db.session() as s:
            whatsapp.handle_webhook(s, payload)
    await run_in_threadpool(apply)
    return {"ok": True}


# ---------------------------------------------------------------- care team: patients grant, clinicians read

@app.get("/api/care-links")
def care_links(user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        return [{"id": c.id, "email": c.clinician_email, "created_at": c.created_at} for c in
                s.scalars(select(CareLink).where(CareLink.patient_id == user.id).order_by(CareLink.id))]


@app.post("/api/care-links", status_code=201)
def add_care_link(body: CareLinkIn, user: CurrentUser = Depends(current_user)):
    """Does not reveal whether that clinician has an account."""
    if body.email == user.email:
        raise HTTPException(422, "Enter your doctor or nurse's email, not your own")
    with db.session() as s:
        s.execute(select(User.id).where(User.id == user.id).with_for_update())
        if s.scalar(select(func.count()).select_from(CareLink).where(CareLink.patient_id == user.id)) >= 20:
            raise HTTPException(409, "You can share with up to 20 people")
        s.execute(insert(CareLink).values(patient_id=user.id, clinician_email=body.email).on_conflict_do_nothing())
    return care_links(user)


@app.delete("/api/care-links/{link_id}")
def remove_care_link(link_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if not s.execute(delete(CareLink).where(CareLink.id == link_id, CareLink.patient_id == user.id)).rowcount:
            raise HTTPException(404, "Not found")
    return care_links(user)


clinician = require_role("clinician")


@app.get("/api/clinic/patients")
def clinic_patients(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=10_000),
                    user: CurrentUser = Depends(clinician)):
    with db.session() as s:
        rows = s.execute(select(User.id, User.full_name, User.email).join(CareLink, CareLink.patient_id == User.id)
                         .where(CareLink.clinician_email == user.email, User.is_active)
                         .order_by(User.full_name, User.id).limit(limit).offset(offset)).all()
        return [{"id": i, "name": name or email} for i, name, email in rows]


def _consenting_patient(s, user, patient_id):
    patient = s.scalar(select(User).join(CareLink, CareLink.patient_id == User.id)
                       .where(CareLink.clinician_email == user.email, User.id == patient_id, User.is_active))
    if patient is None:
        raise HTTPException(404, "Patient not found")
    return patient


@app.get("/api/clinic/patients/{patient_id}")
def clinic_patient(patient_id: int, days: int = Query(7, ge=1, le=90), user: CurrentUser = Depends(clinician)):
    with db.session() as s:
        p = _consenting_patient(s, user, patient_id)
        return {"id": p.id, "name": p.full_name or p.email, "timezone": p.timezone,
                "profile": _patient_out(s.get(PatientProfile, p.id)), "adherence": _adherence(s, p.id, days)}


@app.get("/api/clinic/patients/{patient_id}/doses")
def clinic_doses(patient_id: int, days: int = Query(7, ge=1, le=90), limit: int = Query(50, ge=1, le=200),
                 before: int | None = None, user: CurrentUser = Depends(clinician)):
    now = db.utcnow()
    with db.session() as s:
        _consenting_patient(s, user, patient_id)
        return _event_page(s, patient_id, limit, before, DoseEvent.due_at >= now - timedelta(days=days),
                           DoseEvent.due_at <= now)


# ---------------------------------------------------------------- drug catalogue

@app.get("/api/drugs/search")
def search_drugs(q: str = Query("", max_length=100), limit: int = Query(10, ge=1, le=50),
                 _user: CurrentUser = Depends(current_user)):
    return catalog.search_drugs(q, limit)


@app.get("/api/drugs/count")
def drugs_count(_user: CurrentUser = Depends(current_user)):
    return {"count": catalog.count_drugs()}


@app.post("/api/catalog/sync")
def sync_catalog(_user: CurrentUser = Depends(require_role("admin"))):
    try:
        catalog.sync_catalog()
    except Exception as e:  # noqa: BLE001
        log.error("catalogue download failed: %s", type(e).__name__)
        raise HTTPException(502, "Could not download the drug list") from None
    return {"count": catalog.count_drugs()}
