from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

from conftest import MED
from sqlalchemy import func, select, text

import catalog
import database as db
import planner
from models import DoseEvent, Medicine

UTC = timezone.utc


def sched(t, frequency="daily", days=None, interval=None):
    return SimpleNamespace(time_of_day=time.fromisoformat(t), frequency=frequency, days_of_week=days, interval_days=interval)


def due_now(event_minutes=1, user_id=1):
    """Make this user's next pending dose due `event_minutes` ago; returns its id."""
    with db.session() as s:
        i = s.scalar(select(DoseEvent.id).where(DoseEvent.user_id == user_id, DoseEvent.status == "pending",
                                                DoseEvent.due_at > func.now()).order_by(DoseEvent.due_at).limit(1))
        s.execute(text("UPDATE dose_events SET due_at = now() - make_interval(mins => :m) WHERE id = :i"),
                  {"m": event_minutes, "i": i})
    return i


def test_occurrences_daily_weekly_interval():
    start = datetime(2026, 12, 21, 0, 0, tzinfo=UTC)               # a Monday
    end = start + timedelta(days=7)
    baghdad = planner.occurrences([sched("08:00")], "Asia/Baghdad", date(2026, 12, 1), None, start, end)
    assert len(baghdad) == 7 and baghdad[0] == datetime(2026, 12, 21, 5, 0, tzinfo=UTC)        # UTC+3
    weekly = planner.occurrences([sched("08:00", "weekly", [0, 4])], "Asia/Baghdad", date(2026, 12, 1), None, start, end)
    assert [d.weekday() for d in weekly] == [0, 4]
    every3 = planner.occurrences([sched("08:00", "interval", interval=3)], "UTC", date(2026, 12, 21), None, start, end)
    assert [d.day for d in every3] == [21, 24, 27]
    bounded = planner.occurrences([sched("08:00")], "UTC", date(2026, 12, 23), date(2026, 12, 24), start, end)
    assert [d.day for d in bounded] == [23, 24]


def test_occurrences_follow_daylight_saving():
    start = datetime(2026, 3, 28, tzinfo=UTC)
    days = planner.occurrences([sched("08:00")], "Europe/London", date(2026, 1, 1), None, start, start + timedelta(days=3))
    assert [d.hour for d in days] == [8, 7, 7]                     # still 08:00 on the wall clock
    tokyo = planner.occurrences([sched("00:30")], "Asia/Tokyo", date(2026, 3, 29), None, start, start + timedelta(days=1))
    assert tokyo == [datetime(2026, 3, 28, 15, 30, tzinfo=UTC)]


def test_crud(signup):
    u = signup()
    m = u("POST", "/medicines", {**MED, "instructions": "After food", "start_date": None}, 201)
    assert m["times"] == ["08:00", "20:00"] and m["instructions"] == "After food" and m["review_status"] == "queued"
    assert len(u("GET", "/doses/upcoming?limit=500")) in (13, 14, 15)
    edited = u("PUT", f"/medicines/{m['id']}", {**MED, "dose": "2 tablets", "times": None, "schedules": [
        {"time": "09:30", "frequency": "weekly", "days_of_week": [6, 1, 1]}]})
    assert edited["dose"] == "2 tablets" and edited["schedules"][0]["days_of_week"] == [1, 6]
    upcoming = u("GET", "/doses/upcoming")
    assert len(upcoming) == 2 and all(e["dose"] == "2 tablets" for e in upcoming)
    assert u("GET", "/medicines")[0]["id"] == m["id"]
    u("DELETE", f"/medicines/{m['id']}")
    assert u("GET", "/medicines") == [] and u("GET", "/doses/upcoming") == []
    u("DELETE", f"/medicines/{m['id']}", expect=404)


def test_edit_keeps_history(signup):
    u = signup()
    m = u("POST", "/medicines", MED, 201)
    u("POST", f"/doses/{due_now()}/status", {"status": "taken"})
    u("PUT", f"/medicines/{m['id']}", {**MED, "times": ["10:00"]})
    assert [h["status"] for h in u("GET", "/history")["items"]] == ["taken"]


def test_validation(signup):
    u = signup()
    for bad in ({"times": ["25:99"]}, {"times": []}, {"name": "  "}, {"dose": ""}, {"quantity": -1}, {"quantity": 1.5},
                {"times": ["08:00", "08:00"]}, {"name": "x" * 201}, {"name": "a\x00b"}, {"times": ["08:00:30"]},
                {"start_date": "2026-05-02", "end_date": "2026-05-01"}, {"end_date": "2001-01-01"},
                {"schedules": [{"time": "08:00", "frequency": "weekly"}]},
                {"schedules": [{"time": "08:00", "frequency": "interval", "interval_days": 1}]}, {"unknown": 1},
                {"schedules": [{"time": "08:00"}, {"time": "08:00", "frequency": "weekly", "days_of_week": [0]}]},
                {"schedules": [{"time": "08:00", "frequency": "weekly", "days_of_week": d} for d in ([0, 1], [1, 2])]}):
        u("POST", "/medicines", {**MED, **bad}, 422)
    u("PUT", "/patient", {"age": 200}, 422)
    u("PUT", "/patient", {"sex": "Z"}, 422)
    assert u("GET", "/medicines") == []


def test_injection_strings_are_plain_data(signup):
    u = signup()
    for name in ("'; DROP TABLE users; --", "<script>alert(1)</script>", "%_%"):
        assert u("POST", "/medicines", {**MED, "name": name}, 201)["name"] == name
    assert len(u("GET", "/medicines")) == 3
    catalog.upsert_drugs([("1", "Aspirin", "IN"), ("2", "Acetaminophen", "IN"), ("3", "10% Solution", "IN")])
    assert [d["name"] for d in u("GET", "/drugs/search?q=ASP")] == ["Aspirin"]
    assert u("GET", "/drugs/search?q=%25") == [] and [d["name"] for d in u("GET", "/drugs/search?q=10%25")] == ["10% Solution"]
    assert u("GET", "/drugs/count") == {"count": 3}


def test_take_missed_skip_and_stock(signup):
    u = signup()
    m = u("POST", "/medicines", {**MED, "quantity": 7}, 201)
    e = due_now()
    assert [a["kind"] for a in u("GET", "/alerts")] == ["dose"]
    assert u("POST", f"/doses/{e}/status", {"status": "taken"})["remaining"] == 6
    assert u("POST", f"/doses/{e}/status", {"status": "taken"})["remaining"] == 6        # repeat: no change
    assert u("POST", f"/doses/{e}/status", {"status": "missed"})["remaining"] == 7       # corrected: stock returned
    assert u("GET", "/alerts") == []
    assert u("POST", f"/doses/{due_now()}/status", {"status": "taken"})["remaining"] == 6
    assert u("POST", f"/doses/{due_now()}/status", {"status": "taken"})["remaining"] == 5
    notice = [a for a in u("GET", "/alerts") if a["kind"] == "info"]
    assert len(notice) == 1 and "Vitamin D" in notice[0]["text"]
    u("POST", f"/alerts/{notice[0]['id']}/dismiss")
    assert u("GET", "/alerts") == []
    summary = u("GET", "/adherence")["summary"]
    assert (summary["taken"], summary["missed"], summary["rate"]) == (2, 1, 67)
    assert u("PUT", f"/medicines/{m['id']}/quantity", {"quantity": 30})["quantity"] == 30
    future = u("GET", "/doses/upcoming")[-1]["id"]
    u("POST", f"/doses/{future}/status", {"status": "taken"}, 409)


def test_double_click_counts_one_dose(signup):
    u = signup()
    m = u("POST", "/medicines", {**MED, "quantity": 20}, 201)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: u("POST", f"/medicines/{m['id']}/take"), range(8)))
    assert u("GET", f"/medicines/{m['id']}")["quantity"] == 19 and len(u("GET", "/history")["items"]) == 1
    e = due_now()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: u("POST", f"/doses/{e}/status", {"status": "taken"}), range(8)))
    assert u("GET", f"/medicines/{m['id']}")["quantity"] == 18


def test_missed_after_grace_and_snooze(signup):
    u = signup()
    u("POST", "/medicines", MED, 201)
    e = due_now(20)
    with db.session() as s:
        assert planner.expire_missed(s) == 0
    u("POST", f"/alerts/d{e}/snooze", {"minutes": 10})
    assert u("GET", "/alerts") == []
    now = db.utcnow()
    with db.session() as s:
        assert planner.expire_missed(s, now + timedelta(minutes=30)) == 0      # counted from the snooze
        assert planner.expire_missed(s, now + timedelta(minutes=41)) == 1
    assert u("GET", "/history?status=missed")["items"][0]["id"] == e
    u("POST", f"/doses/{e}/status", {"status": "taken"})                        # late confirmation is allowed
    assert u("GET", "/history?status=missed")["items"] == []


def test_history_pagination(signup):
    u = signup()
    m = u("POST", "/medicines", MED, 201)
    with db.session() as s:
        s.execute(text("DELETE FROM dose_events"))
        s.execute(text("INSERT INTO dose_events (user_id, medicine_id, due_at, status) SELECT 1, :m, "
                       "now() - n * interval '1 hour', 'taken' FROM generate_series(1, 125) n"), {"m": m["id"]})
    seen, before = [], ""
    while before is not None:
        page = u("GET", f"/history?limit=50{before}")
        seen += [x["id"] for x in page["items"]]
        before = f"&before={page['next']}" if page["next"] else None
    assert len(seen) == len(set(seen)) == 125
    u("GET", "/history?limit=1000", expect=422)


def test_planning_is_repeatable_and_shared_by_workers(signup):
    u = signup()
    u("POST", "/medicines", MED, 201)
    count = lambda: len(u("GET", "/doses/upcoming?limit=500"))  # noqa: E731
    before = count()
    with db.session() as s:
        s.execute(text("UPDATE medicines SET planned_until = NULL"))

    def plan(_):
        with db.session() as s:
            return planner.plan_batch(s)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(plan, range(4)))
    assert count() == before
    with db.session() as s:
        planner.plan_batch(s, db.utcnow() + timedelta(days=5))
        assert s.scalar(select(func.max(DoseEvent.due_at))) > db.utcnow() + timedelta(days=11)
        assert s.scalar(select(func.count()).select_from(Medicine)) == 1


def test_timezone_change_moves_reminders(signup):
    u = signup()
    u("POST", "/medicines", {**MED, "times": ["08:00"]}, 201)
    hour = lambda: datetime.fromisoformat(u("GET", "/doses/upcoming")[-1]["due_at"]).astimezone(UTC).hour  # noqa: E731
    assert hour() == 5
    u("PATCH", "/auth/me", {"timezone": "Asia/Tokyo"})
    assert hour() == 23
    u("PATCH", "/auth/me", {"timezone": "Nowhere/Land"}, 422)


def test_sqlite_import(signup, tmp_path):
    import sqlite3

    import pytest

    import import_sqlite
    path = tmp_path / "old.db"
    c = sqlite3.connect(path)
    c.executescript("""
      CREATE TABLE drugs (id INTEGER PRIMARY KEY, rxcui TEXT, name TEXT, tty TEXT);
      CREATE TABLE medicines (id INTEGER PRIMARY KEY, name TEXT, dose TEXT, times TEXT, quantity INT, low_threshold INT, drug_id INT);
      CREATE TABLE dose_events (id INTEGER PRIMARY KEY, medicine_id INT, due_at TEXT, status TEXT, responded_at TEXT);
      CREATE TABLE dose_log (id INTEGER PRIMARY KEY, medicine_id INT, taken_at TEXT);
      CREATE TABLE ai_reviews (id INTEGER PRIMARY KEY, medicine_id INT, usage_text TEXT, benefits TEXT, warnings TEXT, advice TEXT, severity TEXT, reviewed_at TEXT);
      CREATE TABLE patient_profile (id INTEGER PRIMARY KEY, age INT, sex TEXT, weight_kg REAL, conditions TEXT, allergies TEXT, other_meds TEXT, ai_consent INT);
      INSERT INTO drugs VALUES (1, '161', 'Paracetamol', 'IN');
      INSERT INTO medicines VALUES (7, 'Paracetamol', '500mg', '8:00, 20:00', 12, 5, 1), (8, 'Zinc', '1 tablet', '1:00', 9, 5, NULL);
      INSERT INTO dose_events VALUES (1, 7, '2026-10-20T08:00:00', 'taken', '2026-10-20T08:05:00'), (2, 7, '2026-10-20T20:00:00', 'missed', NULL),
        (3, 7, '2026-10-20T08:00:00', 'taken', '2026-10-20T08:05:00');
      INSERT INTO dose_log VALUES (1, 7, '2026-10-20T08:05:10'), (2, 7, '2026-10-19T09:00:00');
      INSERT INTO ai_reviews VALUES (1, 7, 'use', 'benefit', '["w"]', 'tip', 'info', '2026-10-20T07:00:00'),
        (2, 8, '', '', '[]', '429 RESOURCE_EXHAUSTED', 'unknown', '2026-10-20T07:00:00');
      INSERT INTO patient_profile VALUES (1, 30, 'F', 60, 'asthma', 'penicillin', '', 1);
    """)
    c.commit()
    c.close()
    original = path.read_bytes()
    u = signup()
    assert import_sqlite.run(path, u.email, False)["preview"]["medicines"] == 2 and u("GET", "/medicines") == []
    done = import_sqlite.run(path, u.email, True)["imported"]
    assert done["log_only_doses"] == 1 and done["repeated_doses_merged"] == 1
    m, zinc = u("GET", "/medicines")
    assert zinc["times"] == ["01:00"] and zinc["review"] is None and zinc["review_status"] == "queued"
    assert m["quantity"] == 12 and m["times"] == ["08:00", "20:00"] and m["review"]["warnings"] == ["w"] and m["drug_id"]
    history = u("GET", "/history")["items"]
    assert [h["status"] for h in history] == ["missed", "taken", "taken"]
    assert datetime.fromisoformat(history[1]["due_at"]) == datetime(2026, 10, 20, 5, 0, tzinfo=UTC)
    assert u("GET", "/patient")["age"] == 30 and u("GET", "/patient")["ai_consent"] is False
    with pytest.raises(SystemExit):
        import_sqlite.run(path, u.email, True)
    assert path.read_bytes() == original
