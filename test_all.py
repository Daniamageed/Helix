"""test_all.py - اختبار شامل بدون إنترنت وبدون لمس قاعدتج الحقيقية.
(ردود API مُحاكاة، وقاعدة مؤقتة تنحذف بعد الاختبار)

شغليه بـ:  python test_all.py
"""

import json
import os
import tempfile
from datetime import datetime, timedelta

tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp.name}"
os.environ["GEMINI_API_KEY"] = "test-key"

import ai_service  # noqa: E402
import catalog  # noqa: E402
import database as db  # noqa: E402
from scheduler import Scheduler  # noqa: E402


class Resp:
    def __init__(self, status=200, data=None, text=""):
        self.status_code, self._d, self.text = status, data or {}, text

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def gemini_reply(payload):
    return Resp(data={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]})


sent_prompts = []


def fake_post(url, headers=None, json=None, timeout=None):
    sent_prompts.append(json["contents"][0]["parts"][0]["text"])
    assert headers["x-goog-api-key"] == "test-key"
    return gemini_reply({"usage": "تسكين الألم", "benefits": "يخفف الألم والحرارة",
                         "warnings": ["لا تتجاوزي الجرعة"], "advice": "بعد الأكل",
                         "severity": "info"})


def fake_get(url, params=None, timeout=None):
    return Resp(status=404)   # openFDA: ما كو نتيجة


ai_service.requests.post = fake_post
catalog.requests.get = fake_get


class FakeDevice:
    def __init__(self):
        self.alerts, self.infos = [], []

    def show_alert(self, med, review, on_taken, on_snooze):
        self.alerts.append((med["name"], review, on_taken, on_snooze))

    def show_info(self, title, message):
        self.infos.append((title, message))


try:
    db.init_db()

    # --- معلومات المريض
    assert db.get_patient_profile() is None
    db.save_patient_profile(age=25, sex="F", weight_kg=58, conditions="asthma",
                            allergies="Penicillin, نفل", other_meds="", ai_consent=True)
    assert db.get_patient_profile()["ai_consent"] == 1

    # --- فحص دواء عادي: يرسل معلومات المريض لأنه موافق
    m1 = db.add_medicine("Paracetamol", "500mg", ["08:00", "20:00"], 7)
    r = ai_service.review_medicine(m1)
    assert r["severity"] == "info" and "الألم" in r["benefits"]
    assert "asthma" in sent_prompts[-1] and "Penicillin" in sent_prompts[-1]

    # --- فحص الحساسية بالقواعد (حتى لو الـ AI قال info) لازم يطلع serious
    m2 = db.add_medicine("Penicillin V", "250mg", ["09:00"], 20)
    r2 = ai_service.review_medicine(m2)
    assert r2["severity"] == "serious" and any("حساسية" in w for w in r2["warnings"])

    # --- بدون موافقة: ما تنرسل معلومات المريض
    db.save_patient_profile(age=25, sex="F", weight_kg=58, conditions="asthma",
                            allergies="", other_meds="", ai_consent=False)
    ai_service.review_medicine(m1)
    assert "asthma" not in sent_prompts[-1] and "not provided" in sent_prompts[-1]
    assert any("ما تم فحص الدواء حسب حالتك" in w for w in db.get_review(m1)["warnings"])

    # --- إذا الـ AI وقع: تقييم unknown وما ينهار البرنامج
    ai_service.requests.post = lambda *a, **k: Resp(status=429, text="quota")
    r3 = ai_service.review_medicine(m1)
    assert r3["severity"] == "unknown"
    ai_service.requests.post = lambda *a, **k: Resp(data={"candidates": []})
    assert ai_service.review_medicine(m1)["severity"] == "unknown"

    # --- JSON داخل ``` يتقبل، وsеverity غريب يتحول caution
    out = ai_service.parse_review('```json\n{"usage":"x","severity":"weird"}\n```')
    assert out["severity"] == "caution"

    # --- بدون مفتاح
    del os.environ["GEMINI_API_KEY"]
    assert ai_service.review_medicine(m1)["severity"] == "unknown"
    os.environ["GEMINI_API_KEY"] = "test-key"

    # --- الـ scheduler
    now = datetime(2026, 10, 20, 8, 0, 5)
    clock = {"t": now}
    dev = FakeDevice()
    sch = Scheduler(dev, now_fn=lambda: clock["t"])
    sch.tick()
    assert [a[0] for a in dev.alerts] == ["Paracetamol"]
    sch.tick()                                     # نفس الدقيقة: ما يتكرر
    assert len(dev.alerts) == 1

    _, _, on_taken, on_snooze = dev.alerts[0]
    on_snooze()                                    # تأجيل 10 دقائق
    clock["t"] = now + timedelta(minutes=5)
    sch.tick()
    assert len(dev.alerts) == 1                    # لسه
    clock["t"] = now + timedelta(minutes=11)
    sch.tick()
    assert len(dev.alerts) == 2                    # رجع التنبيه

    db.update_quantity(m1, 6)
    dev.alerts[1][2]()                             # أخذت الجرعة -> 5 -> تنبيه نفاد
    assert db.get_medicine(m1)["quantity"] == 5
    assert dev.infos and "Paracetamol" in dev.infos[0][1]
    assert len(db.dose_history()) == 1

    clock["t"] = datetime(2026, 10, 21, 8, 0, 1)   # يوم ثاني: يتنبه من جديد
    sch.tick()
    assert len(dev.alerts) == 3

    # --- حذف الدواء يحذف تقييمه وسجله
    assert db.delete_medicine(m1)
    assert db.get_review(m1) is None and db.dose_history() == []

    print("✅ كل الاختبارات نجحت")
finally:
    os.unlink(tmp.name)
