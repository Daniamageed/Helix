"""import_sqlite.py - copies data from the old single-user medicine.db into one PostgreSQL account.

    python import_sqlite.py --email you@example.com            (preview, writes nothing)
    python import_sqlite.py --email you@example.com --apply

medicine.db is opened read-only and is never changed. Register and verify the account first. Re-running is refused
if that account already has medicines. Old times are read as the account's timezone.
"""

import argparse
import json
import sqlite3
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

import catalog
import database as db
import planner
from models import AIReview, DoseEvent, Medicine, PatientProfile, Schedule, User


def _clock(value):
    """Old rows hold "08:00" and also "8:00"."""
    hour, minute = value.strip().split(":")[:2]
    return time(int(hour), int(minute))


def run(source, email, apply):
    old = sqlite3.connect(f"{Path(source).resolve().as_uri()}?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    tables = {r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def rows(table):
        return [dict(r) for r in old.execute(f"SELECT * FROM {table}")] if table in tables else []   # nosec B608 fixed names
    drugs, meds, events, logs = rows("drugs"), rows("medicines"), rows("dose_events"), rows("dose_log")
    reviews, profiles = rows("ai_reviews"), rows("patient_profile")
    old.close()
    report = {"drugs": len(drugs), "medicines": len(meds), "dose_events": len(events), "dose_log": len(logs),
              "ai_reviews": len(reviews), "health_profile": len(profiles)}

    with db.session() as s:
        user = s.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            raise SystemExit(f"No account for {email}. Register it first.")
        if s.scalar(select(func.count()).select_from(Medicine).where(Medicine.user_id == user.id)):
            raise SystemExit("This account already has medicines; import refused so nothing is duplicated.")
        tz = ZoneInfo(user.timezone)
    if not apply:
        return {"preview": report}

    catalog.upsert_drugs([(d["rxcui"], d["name"], d["tty"]) for d in drugs])

    def when(value):
        moment = datetime.fromisoformat(value)
        return moment if moment.tzinfo else moment.replace(tzinfo=tz)

    with db.session() as s:
        ids = {}
        for m in meds:
            dates = [when(e["due_at"]) for e in events if e["medicine_id"] == m["id"]]
            med = Medicine(user_id=user.id, name=m["name"], dose=m["dose"], quantity=m["quantity"],
                           low_threshold=m["low_threshold"], drug_id=catalog.find_drug_id(s, m["name"]),
                           start_date=min(dates, default=datetime.now(tz)).date(), review_status="queued")
            s.add(med)
            s.flush()
            ids[m["id"]] = med
            for t in sorted({_clock(x) for x in m["times"].split(",") if x.strip()}):
                s.add(Schedule(user_id=user.id, medicine_id=med.id, time_of_day=t))
        taken, repeated = {}, 0
        for e in events:
            med = ids[e["medicine_id"]]
            status = "missed" if e["status"] == "pending" else e["status"]
            answered = when(e["responded_at"]) if e["responded_at"] else None
            new = s.execute(insert(DoseEvent).values(user_id=user.id, medicine_id=med.id, due_at=when(e["due_at"]),
                            status=status, responded_at=answered, enqueued_at=when(e["due_at"]))
                            .on_conflict_do_nothing().returning(DoseEvent.id)).first()
            repeated += new is None      # the old app could save the same dose more than once
            if status == "taken" and answered:
                taken.setdefault(med.id, []).append(answered)
        added = 0
        for entry in logs:                    # doses that were logged but have no matching event
            med, at = ids[entry["medicine_id"]], when(entry["taken_at"])
            match = next((x for x in taken.get(med.id, []) if abs(x - at) <= timedelta(seconds=60)), None)
            if match:
                taken[med.id].remove(match)
                continue
            s.execute(insert(DoseEvent).values(user_id=user.id, medicine_id=med.id, due_at=at, status="taken",
                      responded_at=at, enqueued_at=at).on_conflict_do_nothing())
            added += 1
        report |= {"log_only_doses": added, "repeated_doses_merged": repeated}
        for r in reviews:
            if r["severity"] not in ("info", "caution", "serious"):
                continue              # the old check had failed (its error text was saved): the worker checks it again
            s.add(AIReview(medicine_id=ids[r["medicine_id"]].id, user_id=user.id, usage_text=r["usage_text"],
                           benefits=r["benefits"], warnings=json.loads(r["warnings"] or "[]"), advice=r["advice"],
                           severity=r["severity"], source="imported", reviewed_at=when(r["reviewed_at"])))
            ids[r["medicine_id"]].review_status = "done"
        for p in profiles[:1]:
            values = {k: p[k] for k in ("age", "weight_kg", "conditions", "allergies", "other_meds")}
            # The old consent covered less than the assistant now uses, so it is asked again rather than carried over.
            values |= {"sex": p["sex"] if p["sex"] in ("F", "M") else None, "ai_consent": False}
            s.execute(insert(PatientProfile).values(user_id=user.id, **values).on_conflict_do_nothing())
        s.flush()
        for med in ids.values():
            s.refresh(med, ["schedules"])
            planner.plan_medicine(s, med, user.timezone)
    return {"imported": report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--source", default=str(Path(__file__).with_name("medicine.db")))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.email, args.apply), indent=2))
