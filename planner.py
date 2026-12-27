"""planner.py - turns recurring schedules into concrete dose events (stored in PostgreSQL).

Schedules are wall-clock times in the user's own timezone; events are stored in UTC, so daylight-saving
changes and travel are handled by re-planning, never by adding 24 hours.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from config import get_settings
from database import utcnow
from models import DoseEvent, Medicine, User


def runs_on(schedule, day, start_date):
    if schedule.frequency == "weekly":
        return day.weekday() in (schedule.days_of_week or [])
    if schedule.frequency == "interval":
        return (day - start_date).days % schedule.interval_days == 0
    return True


def occurrences(schedules, tz_name, start_date, end_date, after, until):
    """UTC datetimes in [after, until) for every schedule."""
    tz = ZoneInfo(tz_name)
    found = set()
    day = max(after.astimezone(tz).date() - timedelta(days=1), start_date)
    last = until.astimezone(tz).date()
    if end_date:
        last = min(last, end_date)
    while day <= last:
        for s in schedules:
            if runs_on(s, day, start_date):
                due = datetime.combine(day, s.time_of_day, tzinfo=tz).astimezone(timezone.utc)
                if after <= due < until:
                    found.add(due)
        day += timedelta(days=1)
    return sorted(found)


def plan_medicine(s, med, tz_name, now=None):
    """Plan the next PLAN_DAYS days. Caller holds a row lock on `med`. Safe to repeat."""
    now = now or utcnow()
    until = now + timedelta(days=get_settings().plan_days)
    after = med.planned_until or now.replace(second=0, microsecond=0)
    if after < until:
        due = occurrences(med.schedules, tz_name, med.start_date, med.end_date, after, until)
        if due:
            s.execute(insert(DoseEvent).values(
                [{"user_id": med.user_id, "medicine_id": med.id, "due_at": d} for d in due]
            ).on_conflict_do_nothing(index_elements=["medicine_id", "due_at"]))
        med.planned_until = until


def replan_medicine(s, med, tz_name, now=None):
    """After an edit: drop future unanswered doses (their reminders cascade) and plan again."""
    now = now or utcnow()
    s.execute(delete(DoseEvent).where(
        DoseEvent.medicine_id == med.id, DoseEvent.user_id == med.user_id,
        DoseEvent.status == "pending", DoseEvent.due_at > now))
    med.planned_until = None
    s.flush()
    plan_medicine(s, med, tz_name, now)


def replan_user(s, user_id, tz_name):
    for med in s.scalars(select(Medicine).where(Medicine.user_id == user_id)
                         .order_by(Medicine.id).with_for_update()):
        replan_medicine(s, med, tz_name)


def plan_batch(s, now=None, limit=100):
    """Used by the worker. SKIP LOCKED lets several workers share the work."""
    now = now or utcnow()
    horizon = now + timedelta(days=get_settings().plan_days - 1)
    rows = s.execute(
        select(Medicine, User.timezone).join(User, User.id == Medicine.user_id)
        .where((Medicine.planned_until.is_(None)) | (Medicine.planned_until < horizon))
        .order_by(Medicine.planned_until).limit(limit)
        .with_for_update(of=Medicine, skip_locked=True)).all()
    for med, tz_name in rows:
        plan_medicine(s, med, tz_name, now)
    return len(rows)


def expire_missed(s, now=None):
    """Unanswered doses become missed after the grace period (counted from the snooze, if any)."""
    now = now or utcnow()
    cutoff = now - timedelta(minutes=get_settings().grace_minutes)
    return s.execute(update(DoseEvent).where(
        DoseEvent.status == "pending", DoseEvent.due_at < cutoff,
        (DoseEvent.snoozed_until.is_(None)) | (DoseEvent.snoozed_until < cutoff),
    ).values(status="missed").execution_options(synchronize_session=False)).rowcount
