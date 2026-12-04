"""database.py - قاعدة بيانات تذكير الأدوية

تشتغل مع:
  - SQLite  (الافتراضي، ملف medicine.db بنفس المجلد)
  - PostgreSQL (إذا حددتي متغير البيئة DATABASE_URL)

مثال PostgreSQL:
  export DATABASE_URL="postgresql://user:password@localhost:5432/medicine"

الجداول:
  drugs     : كتالوج الأدوية الحقيقي (من RxNorm) + معلومات openFDA المخزنة
  medicines : أدوية المستخدم (الجرعة، الأوقات، الكمية)
  dose_log  : سجل الجرعات المأخوذة
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

DEFAULT_SQLITE_PATH = Path(__file__).with_name("medicine.db")


# ---------------------------------------------------------------- الاتصال

def _url():
    return os.environ.get("DATABASE_URL") or f"sqlite:///{DEFAULT_SQLITE_PATH}"


def _is_pg():
    return _url().startswith(("postgresql://", "postgres://"))


@contextmanager
def connect():
    if _is_pg():
        import psycopg2
        from psycopg2.extras import RealDictCursor

        conn = psycopg2.connect(_url(), cursor_factory=RealDictCursor)
    else:
        conn = sqlite3.connect(_url().replace("sqlite:///", "", 1))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _exec(conn, sql, params=()):
    if _is_pg():
        cur = conn.cursor()
        cur.execute(sql.replace("?", "%s"), params)
        return cur
    return conn.execute(sql, params)


def _insert(conn, sql, params):
    """ينفذ INSERT ويرجع id الصف الجديد."""
    if _is_pg():
        cur = _exec(conn, sql + " RETURNING id", params)
        return cur.fetchone()["id"]
    return _exec(conn, sql, params).lastrowid


def _many(conn, sql, rows):
    if _is_pg():
        from psycopg2.extras import execute_batch

        cur = conn.cursor()
        execute_batch(cur, sql.replace("?", "%s"), rows, page_size=1000)
    else:
        conn.executemany(sql, rows)


def _all(cur):
    return [dict(r) for r in cur.fetchall()]


def _one(cur):
    row = cur.fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------- إنشاء الجداول

def init_db():
    pk = "SERIAL PRIMARY KEY" if _is_pg() else "INTEGER PRIMARY KEY AUTOINCREMENT"
    statements = [
        f"""
        CREATE TABLE IF NOT EXISTS drugs (
            id              {pk},
            rxcui           TEXT NOT NULL UNIQUE,
            name            TEXT NOT NULL,
            tty             TEXT,
            uses            TEXT,
            warnings        TEXT,
            info_source     TEXT,
            info_fetched_at TEXT
        )""",
        "CREATE INDEX IF NOT EXISTS idx_drugs_name ON drugs (LOWER(name))",
        f"""
        CREATE TABLE IF NOT EXISTS medicines (
            id            {pk},
            name          TEXT    NOT NULL,
            dose          TEXT    NOT NULL,
            times         TEXT    NOT NULL,
            quantity      INTEGER NOT NULL CHECK (quantity >= 0),
            low_threshold INTEGER NOT NULL DEFAULT 5,
            drug_id       INTEGER REFERENCES drugs(id) ON DELETE SET NULL
        )""",
        f"""
        CREATE TABLE IF NOT EXISTS dose_events (
            id           {pk},
            medicine_id  INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
            due_at       TEXT    NOT NULL,
            status       TEXT    NOT NULL DEFAULT 'pending',
            responded_at TEXT
        )""",
        f"""
        CREATE TABLE IF NOT EXISTS dose_log (
            id          {pk},
            medicine_id INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
            taken_at    TEXT    NOT NULL
        )""",
        """
        CREATE TABLE IF NOT EXISTS patient_profile (
            id         INTEGER PRIMARY KEY,
            age        INTEGER,
            sex        TEXT,
            weight_kg  REAL,
            conditions TEXT,
            allergies  TEXT,
            other_meds TEXT,
            ai_consent INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT
        )""",
        f"""
        CREATE TABLE IF NOT EXISTS ai_reviews (
            id          {pk},
            medicine_id INTEGER NOT NULL UNIQUE REFERENCES medicines(id) ON DELETE CASCADE,
            usage_text  TEXT,
            benefits    TEXT,
            warnings    TEXT,
            advice      TEXT,
            severity    TEXT NOT NULL DEFAULT 'info',
            reviewed_at TEXT NOT NULL
        )""",
    ]
    with connect() as conn:
        for stmt in statements:
            _exec(conn, stmt)


# ---------------------------------------------------------------- كتالوج الأدوية

def upsert_drugs(rows):
    """rows: قائمة (rxcui, name, tty). الموجود مسبقاً يُتجاهل."""
    sql = (
        "INSERT INTO drugs (rxcui, name, tty) VALUES (?, ?, ?) "
        "ON CONFLICT (rxcui) DO NOTHING"
    )
    with connect() as conn:
        _many(conn, sql, rows)


def count_drugs():
    with connect() as conn:
        return _one(_exec(conn, "SELECT COUNT(*) AS n FROM drugs"))["n"]


def search_drugs(prefix, limit=10):
    """بحث بالاسم (يبدأ بـ) للإكمال التلقائي."""
    prefix = prefix.strip().lower()
    if not prefix:
        return []
    with connect() as conn:
        return _all(
            _exec(
                conn,
                "SELECT * FROM drugs WHERE LOWER(name) LIKE ? ORDER BY name LIMIT ?",
                (prefix + "%", limit),
            )
        )


def get_drug_by_name(name):
    with connect() as conn:
        return _one(
            _exec(conn, "SELECT * FROM drugs WHERE LOWER(name) = ?", (name.strip().lower(),))
        )


def save_drug_info(drug_id, uses, warnings, source):
    with connect() as conn:
        _exec(
            conn,
            "UPDATE drugs SET uses = ?, warnings = ?, info_source = ?, "
            "info_fetched_at = ? WHERE id = ?",
            (uses, warnings, source, datetime.now().isoformat(timespec="seconds"), drug_id),
        )


# ---------------------------------------------------------------- أدوية المستخدم

def _validate_times(times):
    cleaned = []
    for t in times:
        try:
            datetime.strptime(t.strip(), "%H:%M")
        except ValueError:
            raise ValueError(f"وقت غير صحيح: {t!r} (الصيغة الصحيحة HH:MM مثل 08:00)")
        cleaned.append(t.strip())
    if not cleaned:
        raise ValueError("لازم تحددين وقت واحد على الأقل")
    return cleaned


validate_times = _validate_times


def add_medicine(name, dose, times, quantity, low_threshold=5, drug_id=None):
    """يضيف دواء ويرجع رقمه. drug_id اختياري (ربط بالكتالوج)."""
    if not name.strip():
        raise ValueError("اسم الدواء مطلوب")
    if quantity < 0:
        raise ValueError("الكمية ما تكدر تكون سالبة")
    times = _validate_times(times)
    with connect() as conn:
        return _insert(
            conn,
            "INSERT INTO medicines (name, dose, times, quantity, low_threshold, drug_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name.strip(), dose.strip(), ",".join(times), quantity, low_threshold, drug_id),
        )


def delete_medicine(medicine_id):
    with connect() as conn:
        return _exec(conn, "DELETE FROM medicines WHERE id = ?", (medicine_id,)).rowcount > 0


def get_medicine(medicine_id):
    with connect() as conn:
        return _one(_exec(conn, "SELECT * FROM medicines WHERE id = ?", (medicine_id,)))


def list_medicines():
    with connect() as conn:
        return _all(_exec(conn, "SELECT * FROM medicines ORDER BY name"))


def update_quantity(medicine_id, new_quantity):
    if new_quantity < 0:
        raise ValueError("الكمية ما تكدر تكون سالبة")
    with connect() as conn:
        return (
            _exec(
                conn,
                "UPDATE medicines SET quantity = ? WHERE id = ?",
                (new_quantity, medicine_id),
            ).rowcount
            > 0
        )


# ---------------------------------------------------------------- الجرعات

def take_dose(medicine_id):
    """يسجل جرعة وينقص الكمية. يرجع المتبقي أو None إذا الدواء مو موجود."""
    with connect() as conn:
        med = _one(_exec(conn, "SELECT quantity FROM medicines WHERE id = ?", (medicine_id,)))
        if med is None:
            return None
        _exec(
            conn,
            "INSERT INTO dose_log (medicine_id, taken_at) VALUES (?, ?)",
            (medicine_id, datetime.now().isoformat(timespec="seconds")),
        )
        _exec(
            conn,
            "UPDATE medicines SET quantity = CASE WHEN quantity > 0 "
            "THEN quantity - 1 ELSE 0 END WHERE id = ?",
            (medicine_id,),
        )
        return max(med["quantity"] - 1, 0)


def dose_history(medicine_id=None, limit=50):
    query = (
        "SELECT d.id, m.name, m.dose, d.taken_at "
        "FROM dose_log d JOIN medicines m ON m.id = d.medicine_id "
    )
    params = []
    if medicine_id is not None:
        query += "WHERE d.medicine_id = ? "
        params.append(medicine_id)
    query += "ORDER BY d.taken_at DESC LIMIT ?"
    params.append(limit)
    with connect() as conn:
        return _all(_exec(conn, query, params))


# ---------------------------------------------------------------- التنبيهات

def low_stock():
    with connect() as conn:
        return _all(
            _exec(
                conn,
                "SELECT * FROM medicines WHERE quantity <= low_threshold ORDER BY quantity",
            )
        )


def medicines_due_at(hhmm):
    """الأدوية اللي وقتها = hhmm (مثل '08:00')."""
    return [m for m in list_medicines() if hhmm in m["times"].split(",")]


# ---------------------------------------------------------------- معلومات المريض
# ملاحظة: ما نخزن اسم المريض، لأن هذي المعلومات تنرسل للـ AI.
# ai_consent = موافقة المريض على إرسال معلوماته (بدون الاسم) لخدمة الـ AI.

PROFILE_FIELDS = (
    "age", "sex", "weight_kg", "conditions", "allergies", "other_meds", "ai_consent",
)


def save_patient_profile(**fields):
    """يحفظ/يحدّث معلومات المريض (صف واحد)."""
    unknown = set(fields) - set(PROFILE_FIELDS)
    if unknown:
        raise ValueError(f"حقول غير معروفة: {unknown}")
    data = {k: fields.get(k) for k in PROFILE_FIELDS}
    data["ai_consent"] = 1 if data["ai_consent"] else 0
    now = datetime.now().isoformat(timespec="seconds")
    with connect() as conn:
        exists = _one(_exec(conn, "SELECT id FROM patient_profile WHERE id = 1"))
        if exists:
            sets = ", ".join(f"{k} = ?" for k in PROFILE_FIELDS)
            _exec(
                conn,
                f"UPDATE patient_profile SET {sets}, updated_at = ? WHERE id = 1",
                (*data.values(), now),
            )
        else:
            cols = ", ".join(PROFILE_FIELDS)
            marks = ", ".join("?" for _ in PROFILE_FIELDS)
            _exec(
                conn,
                f"INSERT INTO patient_profile (id, {cols}, updated_at) "
                f"VALUES (1, {marks}, ?)",
                (*data.values(), now),
            )


def get_patient_profile():
    with connect() as conn:
        return _one(_exec(conn, "SELECT * FROM patient_profile WHERE id = 1"))


# ---------------------------------------------------------------- تقييم الـ AI
# severity: info | caution | serious | unknown

def save_review(medicine_id, usage_text, benefits, warnings, advice, severity):
    """يحفظ تقييم الدواء (تقييم واحد لكل دواء، الجديد يحل محل القديم)."""
    with connect() as conn:
        _exec(
            conn,
            "INSERT INTO ai_reviews (medicine_id, usage_text, benefits, warnings, advice, "
            "severity, reviewed_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (medicine_id) DO UPDATE SET usage_text = excluded.usage_text, "
            "benefits = excluded.benefits, warnings = excluded.warnings, "
            "advice = excluded.advice, severity = excluded.severity, "
            "reviewed_at = excluded.reviewed_at",
            (
                medicine_id, usage_text, benefits,
                json.dumps(warnings or [], ensure_ascii=False), advice, severity,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )


def get_review(medicine_id):
    """تقييم الدواء (warnings ترجع قائمة) أو None."""
    with connect() as conn:
        row = _one(_exec(conn, "SELECT * FROM ai_reviews WHERE medicine_id = ?", (medicine_id,)))
    if row:
        row["warnings"] = json.loads(row["warnings"] or "[]")
    return row


# ---------------------------------------------------------------- الالتزام بالجرعات
# كل جرعة جاء وقتها = حدث (dose_event): pending ثم taken أو missed.
# الطبيب/الممرض يشوفون منها نسبة الالتزام.

def _iso(dt):
    return dt.isoformat(timespec="seconds")


def record_due(medicine_id, due_at):
    """يسجل جرعة حان وقتها (بدون تكرار لنفس الدواء والوقت). due_at = datetime."""
    due = _iso(due_at)
    with connect() as conn:
        exists = _one(
            _exec(
                conn,
                "SELECT id FROM dose_events WHERE medicine_id = ? AND due_at = ?",
                (medicine_id, due),
            )
        )
        if exists:
            return exists["id"]
        return _insert(
            conn,
            "INSERT INTO dose_events (medicine_id, due_at, status) VALUES (?, ?, 'pending')",
            (medicine_id, due),
        )


def mark_event_taken(medicine_id, now=None, window_hours=6):
    """آخر جرعة غير مأخوذة لهذا الدواء (خلال window_hours) تصير taken. يرجع True إذا لقى."""
    now = now or datetime.now()
    since = _iso(now - timedelta(hours=window_hours))
    with connect() as conn:
        row = _one(
            _exec(
                conn,
                "SELECT id FROM dose_events WHERE medicine_id = ? AND status != 'taken' "
                "AND due_at >= ? ORDER BY due_at DESC LIMIT 1",
                (medicine_id, since),
            )
        )
        if not row:
            return False
        _exec(
            conn,
            "UPDATE dose_events SET status = 'taken', responded_at = ? WHERE id = ?",
            (_iso(now), row["id"]),
        )
        return True


def expire_events(grace_minutes=30, now=None):
    """الجرعات pending اللي مرّ عليها أكثر من grace_minutes تصير missed. يرجع الجرعات الفائتة الجديدة."""
    now = now or datetime.now()
    cutoff = _iso(now - timedelta(minutes=grace_minutes))
    with connect() as conn:
        rows = _all(
            _exec(
                conn,
                "SELECT e.id, e.medicine_id, e.due_at, m.name, m.dose FROM dose_events e "
                "JOIN medicines m ON m.id = e.medicine_id "
                "WHERE e.status = 'pending' AND e.due_at < ? ORDER BY e.due_at",
                (cutoff,),
            )
        )
        for r in rows:
            _exec(conn, "UPDATE dose_events SET status = 'missed' WHERE id = ?", (r["id"],))
        return rows


def _rate(taken, missed):
    total = taken + missed
    return round(taken / total * 100) if total else None


def adherence(days=7, now=None, limit=50):
    """ملخص الالتزام لآخر days يوم: إجمالي، حسب الدواء، وآخر الأحداث."""
    now = now or datetime.now()
    since = _iso(now - timedelta(days=days))
    with connect() as conn:
        events = _all(
            _exec(
                conn,
                "SELECT e.id, m.name, m.dose, e.due_at, e.status, e.responded_at "
                "FROM dose_events e JOIN medicines m ON m.id = e.medicine_id "
                "WHERE e.due_at >= ? ORDER BY e.due_at DESC",
                (since,),
            )
        )

    def count(rows, status):
        return sum(1 for r in rows if r["status"] == status)

    by_name = {}
    for e in events:
        by_name.setdefault(e["name"], []).append(e)

    by_medicine = [
        {
            "name": name, "taken": count(rows, "taken"), "missed": count(rows, "missed"),
            "pending": count(rows, "pending"),
            "rate": _rate(count(rows, "taken"), count(rows, "missed")),
        }
        for name, rows in sorted(by_name.items())
    ]
    taken, missed = count(events, "taken"), count(events, "missed")
    return {
        "summary": {
            "days": days, "taken": taken, "missed": missed,
            "pending": count(events, "pending"), "rate": _rate(taken, missed),
        },
        "by_medicine": by_medicine,
        "events": events[:limit],
    }


if __name__ == "__main__":
    init_db()
    print("تم إنشاء الجداول على:", _url())
