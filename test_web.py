"""test_web.py - يختبر منطق الـ API والتنبيهات (بدون إنترنت، بقاعدة مؤقتة).

إذا fastapi مو منصّب، يستخدم نسخة وهمية بسيطة حتى نختبر دوال الـ endpoints مباشرة.
شغليه بـ:  python test_web.py
"""

import os
import sys
import tempfile
import types
from datetime import datetime, timedelta

tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp.name}"
os.environ["GEMINI_API_KEY"] = "test-key"

try:
    import fastapi  # noqa: F401
    import pydantic  # noqa: F401
except ImportError:
    class HTTPException(Exception):
        def __init__(self, status_code, detail=None):
            self.status_code, self.detail = status_code, detail

    class _App:
        def __init__(self, *a, **k): pass
        def add_middleware(self, *a, **k): pass
        def _route(self, *a, **k): return lambda f: f
        get = post = put = delete = _route

    class BaseModel:
        def __init__(self, **kw):
            for k, v in {**{c: getattr(type(self), c) for c in getattr(type(self), "__annotations__", {})
                            if hasattr(type(self), c)}, **kw}.items():
                setattr(self, k, v)
        def dict(self):
            return {k: getattr(self, k, None) for k in type(self).__annotations__}

    fa = types.ModuleType("fastapi")
    fa.FastAPI, fa.HTTPException, fa.Query = _App, HTTPException, lambda d=None, **k: d
    mw = types.ModuleType("fastapi.middleware"); cors = types.ModuleType("fastapi.middleware.cors")
    cors.CORSMiddleware = object
    pd = types.ModuleType("pydantic"); pd.BaseModel = BaseModel
    sys.modules.update({"fastapi": fa, "fastapi.middleware": mw,
                        "fastapi.middleware.cors": cors, "pydantic": pd})

import ai_service  # noqa: E402
import api  # noqa: E402
import database as db  # noqa: E402
from scheduler import Scheduler  # noqa: E402
from web_device import WebDevice  # noqa: E402


class Resp:
    def __init__(self, status=200, data=None, text=""):
        self.status_code, self._d, self.text = status, data or {}, text
    def json(self): return self._d


def fake_post(url, headers=None, json=None, timeout=None):
    import json as j
    reply = {"usage": "تسكين", "benefits": "يخفف الألم", "warnings": [], "advice": "", "severity": "info"}
    return Resp(data={"candidates": [{"content": {"parts": [{"text": j.dumps(reply)}]}}]})


ai_service.requests.post = fake_post
ai_service.catalog.requests.get = lambda *a, **k: Resp(status=404)

try:
    db.init_db()

    # ---- المريض
    assert api.get_patient()["ai_consent"] is False
    p = api.put_patient(api.PatientIn(age=22, sex="F", conditions="asthma", allergies="penicillin", ai_consent=True))
    assert p["age"] == 22 and p["ai_consent"] is True

    # ---- الأدوية
    med = api.create_medicine(api.MedicineIn(name="Paracetamol", dose="500mg", times=["08:00", "20:00"], quantity=6))
    assert med["times"] == ["08:00", "20:00"] and med["review"]["severity"] == "info"
    try:
        api.create_medicine(api.MedicineIn(name="X", dose="1", times=["99:99"], quantity=1))
        raise SystemExit("المفروض يطلع 422")
    except api.HTTPException as e:
        assert e.status_code == 422
    assert len(api.list_medicines()) == 1

    # ---- أخذ جرعة يدوياً + تنبيه نفاد (الحد الافتراضي 5)
    assert api.take_medicine(med["id"])["remaining"] == 5
    notices = [a for a in api.pending_alerts() if a["kind"] == "info"]
    assert notices and "Paracetamol" in notices[0]["text"]
    assert api.alert_dismiss(notices[0]["id"]) == {"ok": True}
    assert api.history(limit=10)[0]["name"] == "Paracetamol"
    assert api.set_quantity(med["id"], api.QuantityIn(quantity=30))["quantity"] == 30

    # ---- تنبيه الجرعة عبر الـ scheduler والـ WebDevice
    now = datetime(2026, 10, 22, 8, 0, 3)
    clock = {"t": now}
    api.scheduler.now = lambda: clock["t"]
    api.scheduler.tick()
    alerts = api.pending_alerts()
    assert len(alerts) == 1 and alerts[0]["kind"] == "dose" and alerts[0]["benefits"] == "يخفف الألم"
    api.scheduler.tick()
    assert len(api.pending_alerts()) == 1           # بدون تكرار

    api.alert_snooze(alerts[0]["id"], api.SnoozeIn(minutes=10))
    assert api.pending_alerts() == []
    clock["t"] = now + timedelta(minutes=11)
    api.scheduler.tick()
    again = api.pending_alerts()
    assert len(again) == 1                          # رجع بعد التأجيل
    before = len(api.history())
    api.alert_taken(again[0]["id"])
    assert len(api.history()) == before + 1 and api.pending_alerts() == []

    try:
        api.alert_taken(999)
        raise SystemExit("المفروض 404")
    except api.HTTPException as e:
        assert e.status_code == 404

    # ---- إعادة الفحص والحذف
    assert api.recheck_medicine(med["id"])["review"]["severity"] == "info"
    assert api.delete_medicine(med["id"]) == {"deleted": True}
    assert api.list_medicines() == []
    for fn in (lambda: api.delete_medicine(med["id"]), lambda: api.take_medicine(med["id"]),
               lambda: api.recheck_medicine(med["id"])):
        try:
            fn(); raise SystemExit("المفروض 404")
        except api.HTTPException as e:
            assert e.status_code == 404

    # ---- كتالوج
    assert api.drugs_count()["count"] == 0
    print("✅ كل اختبارات الـ API نجحت")
finally:
    os.unlink(tmp.name)
