"""test_adherence.py - اختبار تتبع الالتزام (جرعة مأخوذة / فائتة / معلّقة)."""

import os
import tempfile
from datetime import datetime, timedelta

tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp.name}"

import database as db  # noqa: E402
from scheduler import Scheduler  # noqa: E402


class Dev:
    def __init__(self): self.alerts = []
    def show_alert(self, med, review, on_taken, on_snooze): self.alerts.append(on_taken)
    def show_info(self, title, message): pass


try:
    db.init_db()
    m1 = db.add_medicine("Paracetamol", "500mg", ["08:00", "20:00"], 20)
    m2 = db.add_medicine("Vitamin D", "1 tablet", ["08:00"], 20)

    clock = {"t": datetime(2026, 10, 24, 8, 0, 10)}
    dev, missed_log = Dev(), []
    sch = Scheduler(dev, now_fn=lambda: clock["t"])
    sch.on_missed = missed_log.append

    sch.tick()                                  # 08:00 → دوائين pending
    a = db.adherence(now=clock["t"])
    assert a["summary"]["pending"] == 2 and a["summary"]["rate"] is None

    sch.taken(m1)                               # المريض أخذ Paracetamol
    clock["t"] = datetime(2026, 10, 24, 8, 20)
    sch.tick()
    assert missed_log == []                     # لسه ضمن مهلة الـ 30 دقيقة

    clock["t"] = datetime(2026, 10, 24, 8, 45)
    sch.tick()                                  # Vitamin D ما انأخذ → فائتة
    assert [e["name"] for e in missed_log] == ["Vitamin D"]
    sch.tick()
    assert len(missed_log) == 1                 # ما تتكرر

    a = db.adherence(now=clock["t"])
    assert (a["summary"]["taken"], a["summary"]["missed"], a["summary"]["rate"]) == (1, 1, 50)
    rates = {r["name"]: r["rate"] for r in a["by_medicine"]}
    assert rates == {"Paracetamol": 100, "Vitamin D": 0}
    assert a["events"][0]["due_at"].startswith("2026-10-24T08:00")

    # أخذ متأخر: الجرعة الفائتة تتحول taken
    sch.taken(m2)
    a = db.adherence(now=clock["t"])
    assert (a["summary"]["taken"], a["summary"]["missed"]) == (2, 0)

    # أحداث أقدم من المدة المطلوبة ما تنحسب
    assert db.adherence(days=1, now=clock["t"] + timedelta(days=3))["summary"]["taken"] == 0

    # حذف الدواء يحذف أحداثه
    db.delete_medicine(m1)
    assert [r["name"] for r in db.adherence(now=clock["t"])["by_medicine"]] == ["Vitamin D"]
    print("✅ اختبارات الالتزام نجحت")
finally:
    os.unlink(tmp.name)
