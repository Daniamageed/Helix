"""doses.py - recording doses, stock, alerts and adherence. Every function is scoped to one user_id."""

from datetime import timedelta

from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert

from database import utcnow
from models import DoseEvent, Medicine, Notice, Reminder

MATCH_WINDOW = timedelta(hours=6)
EARLY_WINDOW = timedelta(hours=12)


def _lock_medicine(s, user_id, medicine_id):
    return s.scalar(select(Medicine).where(Medicine.id == medicine_id, Medicine.user_id == user_id)
                    .with_for_update().execution_options(populate_existing=True))


def _cancel_reminders(s, event_id):
    s.execute(update(Reminder).where(Reminder.dose_event_id == event_id, Reminder.status == "queued")
              .values(status="cancelled"))


def _stock_changed(s, med, taken):
    if taken:
        med.quantity = max(med.quantity - 1, 0)
        if med.quantity <= med.low_threshold:
            s.execute(insert(Notice).values(
                user_id=med.user_id, medicine_id=med.id, kind="low_stock", title="Low stock",
                text=f"{med.name}: {med.quantity}",
            ).on_conflict_do_update(
                index_elements=["medicine_id", "kind"], index_where=Notice.dismissed_at.is_(None),
                set_={"text": f"{med.name}: {med.quantity}"}))
    else:
        med.quantity += 1


def set_status(s, user_id, event_id, status, now=None):
    """Returns (event, medicine), or None when this user has no such dose. Repeating a call changes nothing."""
    now = now or utcnow()
    medicine_id = s.scalar(select(DoseEvent.medicine_id).where(
        DoseEvent.id == event_id, DoseEvent.user_id == user_id))
    # The medicine row is the lock for its stock and doses, always taken first (no deadlocks).
    med = _lock_medicine(s, user_id, medicine_id) if medicine_id else None
    event = s.scalar(select(DoseEvent).where(DoseEvent.id == event_id, DoseEvent.user_id == user_id)
                     .with_for_update()) if med else None
    if event is None:
        return None
    if event.due_at > now + (timedelta(0) if status == "missed" else EARLY_WINDOW):
        raise ValueError("This dose is not due yet")
    if event.status != status:
        if status == "taken":
            _stock_changed(s, med, True)
        elif event.status == "taken":
            _stock_changed(s, med, False)
        event.status = status
        event.responded_at = now
        _cancel_reminders(s, event.id)
    return event, med


def take_medicine(s, user_id, medicine_id, now=None):
    """'Mark taken' without choosing a dose: the latest due unanswered dose, else an extra dose recorded now."""
    now = now or utcnow()
    med = _lock_medicine(s, user_id, medicine_id)
    if med is None:
        return None
    just_now = s.scalar(select(DoseEvent.id).where(
        DoseEvent.medicine_id == med.id, DoseEvent.user_id == user_id, DoseEvent.status == "taken",
        DoseEvent.responded_at > now - timedelta(seconds=10)).limit(1))
    if just_now:                                  # double click or retried request
        return med
    event_id = s.scalar(select(DoseEvent.id).where(
        DoseEvent.medicine_id == med.id, DoseEvent.user_id == user_id,
        DoseEvent.status.in_(("pending", "missed")),
        DoseEvent.due_at.between(now - MATCH_WINDOW, now)).order_by(DoseEvent.due_at.desc()).limit(1))
    if event_id:
        set_status(s, user_id, event_id, "taken", now)
    else:
        s.add(DoseEvent(user_id=user_id, medicine_id=med.id, due_at=now, status="taken",
                        responded_at=now, enqueued_at=now))
        _stock_changed(s, med, True)
    return med


def snooze(s, user_id, event_id, minutes, now=None):
    now = now or utcnow()
    n = s.execute(update(DoseEvent).where(
        DoseEvent.id == event_id, DoseEvent.user_id == user_id, DoseEvent.status == "pending",
        DoseEvent.due_at <= now,
    ).values(snoozed_until=now + timedelta(minutes=minutes), enqueued_at=None, followup_at=None)).rowcount
    if n:
        _cancel_reminders(s, event_id)
    return bool(n)


def adherence_summary(s, user_id, since, until):
    """Counts in SQL, one row per medicine."""
    def n(status):
        return func.count(case((DoseEvent.status == status, 1)))
    rows = s.execute(
        select(Medicine.id, Medicine.name, n("taken"), n("missed"), n("pending"), n("skipped"))
        .join(DoseEvent, (DoseEvent.medicine_id == Medicine.id) & (DoseEvent.user_id == Medicine.user_id))
        .where(Medicine.user_id == user_id, DoseEvent.due_at >= since, DoseEvent.due_at <= until)
        .group_by(Medicine.id, Medicine.name).order_by(Medicine.name)).all()

    def rate(taken, missed):
        return round(taken / (taken + missed) * 100) if taken + missed else None
    by_medicine = [{"medicine_id": i, "name": name, "taken": t, "missed": m, "pending": p, "skipped": k,
                    "rate": rate(t, m)} for i, name, t, m, p, k in rows]
    total = {k: sum(r[k] for r in by_medicine) for k in ("taken", "missed", "pending", "skipped")}
    return {"summary": {**total, "rate": rate(total["taken"], total["missed"])}, "by_medicine": by_medicine}
