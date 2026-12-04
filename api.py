"""api.py - طبقة الـ API (FastAPI) بين واجهة React والـ backend

التشغيل:
  pip install -r requirements.txt
  (انسخي .env.example إلى .env وحطي GEMINI_API_KEY)
  uvicorn api:app --reload --port 8000

التوثيق التفاعلي: http://localhost:8000/docs
"""

import threading
from datetime import datetime
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from env import load_env

load_env()  # يقرأ GEMINI_API_KEY وغيره من ملف .env قبل ما تنستخدم

import ai_service  # noqa: E402
import chat_service  # noqa: E402
import catalog  # noqa: E402
import database as db  # noqa: E402
from scheduler import Scheduler  # noqa: E402
from web_device import WebDevice  # noqa: E402

TICK_SECONDS = 20

device = WebDevice()
scheduler = Scheduler(device)


def _scheduler_loop(stop):
    while not stop.wait(TICK_SECONDS):
        try:
            scheduler.tick()
        except Exception as e:  # noqa: BLE001  (ما نخلي خطأ يوقف التنبيهات)
            print("scheduler error:", e)


@asynccontextmanager
async def lifespan(_app):
    db.init_db()
    stop = threading.Event()
    threading.Thread(target=_scheduler_loop, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="Medicine Reminder API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000", "http://127.0.0.1:3000",
        "http://localhost:5173", "http://127.0.0.1:5173",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ نماذج الإدخال

class PatientIn(BaseModel):
    age: Optional[int] = None
    sex: Optional[str] = None
    weight_kg: Optional[float] = None
    conditions: Optional[str] = None
    allergies: Optional[str] = None
    other_meds: Optional[str] = None
    ai_consent: bool = False


class MedicineIn(BaseModel):
    name: str
    dose: str
    times: List[str]
    quantity: int
    low_threshold: int = 5


class QuantityIn(BaseModel):
    quantity: int


class SnoozeIn(BaseModel):
    minutes: int = 10


class ChatTurn(BaseModel):
    role: str                      # "user" أو "assistant"
    text: str


class ChatIn(BaseModel):
    message: str
    medicine_id: Optional[int] = None
    history: List[ChatTurn] = []


def _dump(model):
    return model.model_dump() if hasattr(model, "model_dump") else model.dict()


def _medicine_out(m):
    return {**m, "times": m["times"].split(","), "review": db.get_review(m["id"])}


def _get_or_404(medicine_id):
    med = db.get_medicine(medicine_id)
    if med is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return med


# ------------------------------------------------------------------ عام

@app.get("/api/health")
def health():
    return {"ok": True}


# ------------------------------------------------------------------ المريض

@app.get("/api/patient")
def get_patient():
    p = db.get_patient_profile() or {}
    return {
        "age": p.get("age"), "sex": p.get("sex"), "weight_kg": p.get("weight_kg"),
        "conditions": p.get("conditions") or "", "allergies": p.get("allergies") or "",
        "other_meds": p.get("other_meds") or "", "ai_consent": bool(p.get("ai_consent")),
    }


@app.put("/api/patient")
def put_patient(body: PatientIn):
    db.save_patient_profile(**_dump(body))
    return get_patient()


# ------------------------------------------------------------------ الأدوية

@app.get("/api/medicines")
def list_medicines():
    return [_medicine_out(m) for m in db.list_medicines()]


@app.post("/api/medicines", status_code=201)
def create_medicine(body: MedicineIn):
    """يضيف الدواء ويفحصه بالـ AI (ياخذ كم ثانية). إذا الـ AI وقع يرجع تقييم severity=unknown."""
    try:
        drug = db.get_drug_by_name(body.name)
        medicine_id = db.add_medicine(
            body.name, body.dose, body.times, body.quantity, body.low_threshold,
            drug_id=drug["id"] if drug else None,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    ai_service.review_medicine(medicine_id)
    return _medicine_out(db.get_medicine(medicine_id))


@app.delete("/api/medicines/{medicine_id}")
def delete_medicine(medicine_id: int):
    if not db.delete_medicine(medicine_id):
        raise HTTPException(status_code=404, detail="Medicine not found")
    return {"deleted": True}


@app.post("/api/medicines/{medicine_id}/review")
def recheck_medicine(medicine_id: int):
    _get_or_404(medicine_id)
    ai_service.review_medicine(medicine_id)
    return _medicine_out(db.get_medicine(medicine_id))


@app.post("/api/medicines/{medicine_id}/take")
def take_medicine(medicine_id: int):
    remaining = scheduler.taken(medicine_id)   # نفس منطق زر "Taken" بالتنبيه (يشمل تنبيه النفاد)
    if remaining is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return {"remaining": remaining}


@app.put("/api/medicines/{medicine_id}/quantity")
def set_quantity(medicine_id: int, body: QuantityIn):
    try:
        ok = db.update_quantity(medicine_id, body.quantity)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return _medicine_out(db.get_medicine(medicine_id))


# ------------------------------------------------------------------ الشات بوت

@app.post("/api/chat")
def chat(body: ChatIn):
    """المريض يسأل عن دواءه والـ AI يجاوب بكلام بسيط. إذا الـ AI وقع يرجع الشرح المخزن (source=offline)."""
    try:
        return chat_service.answer(
            body.message, [_dump(t) for t in body.history], body.medicine_id
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


# ------------------------------------------------------------------ السجل

@app.get("/api/history")
def history(limit: int = Query(100, ge=1, le=500)):
    return db.dose_history(limit=limit)


# ------------------------------------------------------------------ الالتزام (للطبيب والممرض)

@app.get("/api/adherence")
def get_adherence(days: int = Query(7, ge=1, le=90)):
    """نسبة الالتزام: جرعات مأخوذة مقابل فائتة، حسب الدواء، وآخر الأحداث."""
    return db.adherence(days=days, now=datetime.now())


# ------------------------------------------------------------------ كتالوج الأدوية

@app.get("/api/drugs/search")
def search_drugs(q: str = "", limit: int = Query(10, ge=1, le=50)):
    return [{"id": d["id"], "name": d["name"]} for d in db.search_drugs(q, limit)]


@app.get("/api/drugs/count")
def drugs_count():
    return {"count": db.count_drugs()}


@app.post("/api/catalog/sync")
def sync_catalog():
    try:
        catalog.sync_catalog()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not download the drug list: {e}")
    return {"count": db.count_drugs()}


# ------------------------------------------------------------------ التنبيهات
# الواجهة (أو جهاز الهاردوير) تسحبها كل كم ثانية وترد عليها.

@app.get("/api/alerts")
def pending_alerts():
    return device.pending()


@app.post("/api/alerts/{alert_id}/taken")
def alert_taken(alert_id: int):
    if not device.act(alert_id, "taken"):
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}


@app.post("/api/alerts/{alert_id}/snooze")
def alert_snooze(alert_id: int, body: SnoozeIn = SnoozeIn()):
    if not device.act(alert_id, "snooze", minutes=body.minutes):
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}


@app.post("/api/alerts/{alert_id}/dismiss")
def alert_dismiss(alert_id: int):
    if not device.act(alert_id, "dismiss"):
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}
