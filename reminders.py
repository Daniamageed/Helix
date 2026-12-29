"""reminders.py - the persistent notification queue.

dose event due -> reminder rows (one per channel, unique idempotency key) -> claimed with SKIP LOCKED -> sent.

Duplicate policy: a second "take your medicine" message can lead to a double dose, so when it is unclear
whether the provider accepted a message (timeout after sending, or a crash mid-send) the row becomes
'unknown' and is NOT resent. The WhatsApp webhook later resolves it.
"""

import logging
import random
import smtplib
from datetime import timedelta
from zoneinfo import ZoneInfo

import requests
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

import database as db
import mailer
import notifier
import push
import whatsapp
from config import get_settings
from models import DoseEvent, Medicine, NotificationPreference, PushSubscription, Reminder, User

log = logging.getLogger("healix.reminders")
MAX_ATTEMPTS = 5
LOCK = timedelta(seconds=90)           # longer than any provider timeout


def _too_late(when, now):
    return now - when > timedelta(minutes=get_settings().reminder_max_late_minutes)


def enqueue_due(s, now=None, limit=500):
    """Move due doses into the delivery queue. Doses missed while the worker was down are logged as expired."""
    now = now or db.utcnow()
    moment = func.coalesce(DoseEvent.snoozed_until, DoseEvent.due_at)
    first = (DoseEvent.enqueued_at.is_(None)) & (moment <= now)
    follow = DoseEvent.followup_at <= now
    has_push = select(PushSubscription.id).where(PushSubscription.user_id == DoseEvent.user_id).exists()
    rows = s.execute(
        select(DoseEvent, User.email, NotificationPreference, has_push)
        .join(User, User.id == DoseEvent.user_id)
        .outerjoin(NotificationPreference, NotificationPreference.user_id == DoseEvent.user_id)
        .where(DoseEvent.status == "pending", DoseEvent.due_at <= now, first | follow, User.is_active)
        .order_by(DoseEvent.due_at).limit(limit).with_for_update(of=DoseEvent, skip_locked=True)).all()
    queue = []
    for event, email, pref, on_phone in rows:
        kind = "due" if event.enqueued_at is None else "followup"
        when = (event.snoozed_until or event.due_at) if kind == "due" else event.followup_at
        late = _too_late(when, now)
        channels = notifier.owner_channels(email)
        if on_phone:
            channels.append("push")
        if pref and pref.whatsapp_enabled:
            channels.append("whatsapp")
        if pref and pref.email_enabled:
            channels.append("email")
        for channel in channels:
            queue.append({
                "user_id": event.user_id, "dose_event_id": event.id, "channel": channel, "kind": kind,
                "idempotency_key": f"{event.id}:{channel}:{kind}:{int(when.timestamp())}",
                "send_after": now, "status": "expired" if late else "queued",
                "error_code": "too_late" if late else None})
        event.enqueued_at = event.enqueued_at or now
        minutes = pref.followup_minutes if pref else 0
        event.followup_at = when + timedelta(minutes=minutes) if kind == "due" and minutes and not late else None
    if queue:
        s.execute(insert(Reminder).values(queue).on_conflict_do_nothing(index_elements=["idempotency_key"]))
    return len(rows)


def claim(s, limit, now=None):
    now = now or db.utcnow()
    s.execute(update(Reminder).where(Reminder.status == "sending", Reminder.locked_until < now)
              .values(status="unknown", error_code="worker_stopped_while_sending"))
    ids = s.scalars(select(Reminder.id).where(Reminder.status == "queued", Reminder.send_after <= now)
                    .order_by(Reminder.send_after).limit(limit).with_for_update(skip_locked=True)).all()
    if ids:
        s.execute(update(Reminder).where(Reminder.id.in_(ids))
                  .values(status="sending", locked_until=now + LOCK, attempts=Reminder.attempts + 1))
    return ids


def _finish(reminder_id, **values):
    """Only while still 'sending': a webhook may already have moved it further."""
    with db.session() as s:
        done = s.execute(update(Reminder).where(Reminder.id == reminder_id, Reminder.status == "sending")
                         .values(locked_until=None, **values)).rowcount
        if not done and values.get("provider_message_id"):
            s.execute(update(Reminder).where(Reminder.id == reminder_id, Reminder.provider_message_id.is_(None))
                      .values(provider_message_id=values["provider_message_id"]))


def deliver(reminder_id):
    """Send one claimed reminder. Consent and dose state are checked again at the last moment."""
    now = db.utcnow()
    with db.session() as s:
        row = s.execute(
            select(Reminder, DoseEvent, Medicine.name, Medicine.dose, User, NotificationPreference)
            .join(DoseEvent, DoseEvent.id == Reminder.dose_event_id)
            .join(Medicine, Medicine.id == DoseEvent.medicine_id)
            .join(User, User.id == Reminder.user_id)
            .outerjoin(NotificationPreference, NotificationPreference.user_id == Reminder.user_id)
            .where(Reminder.id == reminder_id, Reminder.status == "sending")).first()
    if row is None:
        return
    reminder, event, name, dose, user, pref = row
    allowed = {"whatsapp": bool(pref and pref.whatsapp_enabled and pref.whatsapp_consent_at),
               "email": bool(pref and pref.email_enabled)}.get(reminder.channel, True)
    if event.status != "pending" or not allowed or not user.is_active:
        return _finish(reminder_id, status="cancelled")
    if _too_late(reminder.created_at, now):
        return _finish(reminder_id, status="expired", error_code="too_late")

    due = event.due_at.astimezone(ZoneInfo(user.timezone)).strftime("%I:%M %p")
    if reminder.channel == "whatsapp":
        result = whatsapp.send_reminder(pref.whatsapp_number, user.language, name, due, reminder.id)
    elif reminder.channel == "push":
        # The service drops it when the phone stays offline for longer than a late reminder is still useful.
        result = push.notify(user.id, f"حان وقت {name}" if user.language == "ar" else f"Time for {name}", f"{dose} · {due}",
                             f"dose-{event.id}", get_settings().reminder_max_late_minutes * 60)
        if result is None:                   # switched off since
            return _finish(reminder_id, status="cancelled")
    else:
        result = _send_simple(reminder.channel, user, name, dose, due)

    if result.outcome == "accepted":
        _finish(reminder_id, status="sent", sent_at=db.utcnow(), provider_message_id=result.message_id,
                provider_response=result.response, error_code=None)
    elif result.outcome == "retry" and reminder.attempts < MAX_ATTEMPTS:
        delay = min(15 * 2 ** (reminder.attempts - 1), 240) * random.uniform(0.8, 1.2)
        _finish(reminder_id, status="queued", send_after=db.utcnow() + timedelta(seconds=delay),
                error_code=result.code, provider_response=result.response)
    else:
        status = "unknown" if result.outcome == "unknown" else "failed"
        _finish(reminder_id, status=status, error_code=result.code, provider_response=result.response)
        log.warning("reminder %s %s: %s", reminder_id, status, result.code)


def _send_simple(channel, user, name, dose, due):
    if user.language == "ar":
        subject = "تذكير بالدواء"
        text = f"{subject}\n\nحان وقت تناول {name} ({dose}).\nالموعد: {due}\nيرجى اتباع تعليمات طبيبك."
    else:
        subject = "Medication Reminder"
        text = (f"{subject}\n\nIt's time to take your {name} ({dose}).\nScheduled time: {due}\n"
                "Please follow your prescribed instructions.")
    try:
        if channel == "email":
            mailer.send_now(user.email, subject, text)
        else:
            notifier.send(channel, text)
        return whatsapp.Result("accepted")
    except (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused) as e:
        return whatsapp.Result("failed", code=type(e).__name__)
    except (requests.ConnectTimeout, ConnectionRefusedError) as e:
        return whatsapp.Result("retry", code=type(e).__name__)
    except requests.HTTPError as e:
        temporary = e.response.status_code == 429 or e.response.status_code >= 500
        return whatsapp.Result("retry" if temporary else "failed", code=f"http_{e.response.status_code}")
    except smtplib.SMTPException as e:
        return whatsapp.Result("failed", code=type(e).__name__)
    except (OSError, requests.RequestException) as e:
        return whatsapp.Result("unknown", code=type(e).__name__)
