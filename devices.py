"""devices.py - the home device (ESP32 with a screen and a buzzer).

A device signs in with its own key, not with the account password. The key only reads the next doses and answers
them, only its hash is stored, and removing the device on the website ends it at once.
"""

import secrets
from datetime import timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import delete, func, select, update

import database as db
import doses
from config import get_settings
from models import Device, DoseEvent, Drug, Medicine, User
from schemas import DeviceIn
from security import CurrentUser, _bearer, burst_limit, client_ip, current_user, hash_token, hit

router = APIRouter(prefix="/api")
MAX_DEVICES = 5
MAX_DOSES = 12                      # the same number as in hardware/healix_device
SNOOZE_MINUTES = 10


# ---------------------------------------------------------------- managed by the signed-in user

def _list(s, user_id):
    now = db.utcnow()
    return [{"id": d.id, "name": d.name, "last_seen_at": d.last_seen_at,
             "online": bool(d.last_seen_at and now - d.last_seen_at < timedelta(seconds=90))}
            for d in s.scalars(select(Device).where(Device.user_id == user_id).order_by(Device.id))]


@router.get("/devices")
def list_devices(user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        return _list(s, user.id)


@router.post("/devices", status_code=201)
def add_device(body: DeviceIn, user: CurrentUser = Depends(current_user)):
    """The key is in this answer only; it cannot be read again."""
    hit(f"device:{user.id}", 10, 3600)
    key = "hx_" + secrets.token_urlsafe(24)
    with db.session() as s:
        s.execute(select(User.id).where(User.id == user.id).with_for_update())     # makes the limit race-free
        if s.scalar(select(func.count()).select_from(Device).where(Device.user_id == user.id)) >= MAX_DEVICES:
            raise HTTPException(409, f"You can connect up to {MAX_DEVICES} devices")
        s.add(Device(user_id=user.id, name=body.name, key_hash=hash_token(key)))
        s.flush()
        return {"key": key, "devices": _list(s, user.id)}


@router.delete("/devices/{device_id}")
def remove_device(device_id: int, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        if not s.execute(delete(Device).where(Device.id == device_id, Device.user_id == user.id)).rowcount:
            raise HTTPException(404, "Device not found")
        return _list(s, user.id)


# ---------------------------------------------------------------- used by the device itself

def device_user(request: Request, creds=Depends(_bearer)):
    """The (id, timezone) of the account this device belongs to."""
    burst_limit(f"device:{client_ip(request)}")
    denied = HTTPException(401, "Unknown device key", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise denied
    with db.session() as s:
        row = s.execute(select(Device.id, Device.last_seen_at, User.id.label("user_id"), User.timezone)
                        .join(User, User.id == Device.user_id)
                        .where(Device.key_hash == hash_token(creds.credentials), User.is_active,
                               User.email_verified_at.is_not(None))).first()
        if row is None:
            raise denied
        now = db.utcnow()
        if row.last_seen_at is None or now - row.last_seen_at > timedelta(seconds=30):
            s.execute(update(Device).where(Device.id == row.id).values(last_seen_at=now))
    return row.user_id, row.timezone


def _screen(text, longest):
    """The screen has no Arabic letters. Text it cannot show in full is refused, never cut: "100 mg" must not
    turn into "10"."""
    text = " ".join((text or "").replace("|", "/").split())
    return text if text and len(text) <= longest and all(" " <= c <= "}" and c != "\\" for c in text) else None


@router.get("/device/doses", response_class=PlainTextResponse)
def device_doses(who=Depends(device_user)):
    """Plain text, so the firmware needs no JSON library:
        HEALIX|<time now>|<seconds to add for local time>
        <dose id>|<ring at>|<planned time, HH:MM>|<medicine>|<amount>
    Doses of the next 24 hours are included, so the alarm still rings when the connection drops."""
    user_id, timezone = who
    now, zone = db.utcnow(), ZoneInfo(timezone)
    ring_at = func.coalesce(DoseEvent.snoozed_until, DoseEvent.due_at)
    with db.session() as s:
        rows = s.execute(select(DoseEvent.id, DoseEvent.due_at, ring_at.label("ring_at"), Medicine.name, Medicine.dose,
                                Drug.name.label("drug"))
                         .join(Medicine, (Medicine.id == DoseEvent.medicine_id) & (Medicine.user_id == DoseEvent.user_id))
                         .outerjoin(Drug, Drug.id == Medicine.drug_id)
                         .where(DoseEvent.user_id == user_id, DoseEvent.status == "pending",
                                ring_at > now - timedelta(minutes=get_settings().grace_minutes),
                                ring_at < now + timedelta(hours=24))
                         .order_by(ring_at, DoseEvent.id).limit(MAX_DOSES)).all()
    lines = [f"HEALIX|{int(now.timestamp())}|{int(now.astimezone(zone).utcoffset().total_seconds())}"]
    for r in rows:
        name = _screen(r.name, 60) or _screen(r.drug, 60) or "Medicine: see app"
        lines.append(f"{r.id}|{int(r.ring_at.timestamp())}|{r.due_at.astimezone(zone):%H:%M}|{name}|"
                     f"{_screen(r.dose, 30) or 'dose: see app'}")
    return "\n".join(lines) + "\n"


@router.post("/device/doses/{event_id}/taken")
def device_taken(event_id: int, who=Depends(device_user)):
    with db.session() as s:
        try:
            done = doses.set_status(s, who[0], event_id, "taken")
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        if done is None:
            raise HTTPException(404, "Dose not found")
    return {"ok": True}


@router.post("/device/doses/{event_id}/snooze")
def device_snooze(event_id: int, who=Depends(device_user)):
    with db.session() as s:
        if not doses.snooze(s, who[0], event_id, SNOOZE_MINUTES):
            raise HTTPException(404, "Dose not found")
    return {"ok": True}
