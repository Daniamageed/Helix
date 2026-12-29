"""push.py - notifications on the patient's own phone or computer, also while Healix is closed (Web Push).

The browser maker's service (Google, Apple, Mozilla or Microsoft) carries each message. No account is needed there,
and the text is encrypted for the one browser that asked for it, so that service cannot read it.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import time
from functools import lru_cache
from urllib.parse import urlsplit

import jwt
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

import database as db
from config import get_settings
from models import PushSubscription
from schemas import PushEndpointIn, PushIn
from security import CurrentUser, current_user
from whatsapp import Result, network_failure

router = APIRouter(prefix="/api/push")
MAX_BROWSERS = 5                    # five slow services still finish within the lock in reminders.py
TIMEOUT = (4, 8)
_CURVE = ec.SECP256R1()
_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
# The server posts to an address that the browser supplies, so only the real services are accepted.
_SERVICES = re.compile(r"fcm\.googleapis\.com|([a-z0-9-]+\.)*(push\.services\.mozilla\.com|push\.apple\.com|notify\.windows\.com)")
_http = requests.Session()
_http.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=32))


def _encode(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _decode(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _raw(public):
    return public.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


# ---------------------------------------------------------------- who is sending (RFC 8292)

@lru_cache(maxsize=1)
def _key():
    """Made from JWT_SECRET, so there is nothing more to set up. After a change of JWT_SECRET the website connects
    each browser again by itself on the next visit."""
    seed = hmac.new(get_settings().jwt_secret.encode(), b"healix web push v1", hashlib.sha512).digest()
    return ec.derive_private_key(int.from_bytes(seed) % (_ORDER - 1) + 1, _CURVE)


def public_key():
    return _encode(_raw(_key().public_key()))


@lru_cache(maxsize=32)
def _pass(service, hour):
    """Shows the push service who is sending. One is reused for an hour, as Apple asks."""
    site = get_settings().frontend_url
    contact = site if site.startswith("https://") else "mailto:healix@example.com"
    return jwt.encode({"aud": service, "exp": (hour + 12) * 3600, "sub": contact}, _key(), "ES256")


# ---------------------------------------------------------------- what is sent (RFC 8291)

def _derive(salt, secret, info, length):
    return HKDF(SHA256(), length, salt, info).derive(secret)


def encrypt(message, browser_key, auth, sender=None, salt=None):
    """Only the browser that owns browser_key can read the result. sender and salt are fixed in the test only."""
    sender, salt = sender or ec.generate_private_key(_CURVE), salt or os.urandom(16)
    own = _raw(sender.public_key())
    shared = sender.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(_CURVE, browser_key))
    secret = _derive(auth, shared, b"WebPush: info\0" + browser_key + own, 32)
    key = _derive(salt, secret, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _derive(salt, secret, b"Content-Encoding: nonce\0", 12)
    return salt + (4096).to_bytes(4) + bytes([len(own)]) + own + AESGCM(key).encrypt(nonce, message + b"\x02", None)


def _send(browser, message, topic, ttl):
    url, stand_in = urlsplit(browser.endpoint), get_settings().push_base_url
    try:
        r = _http.post(
            stand_in + url.path if stand_in else browser.endpoint, timeout=TIMEOUT, allow_redirects=False,
            data=encrypt(message, _decode(browser.p256dh), _decode(browser.auth)),
            headers={"Authorization": f"vapid t={_pass(f'https://{url.netloc}', int(time.time() // 3600))}, k={public_key()}",
                     "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
                     "TTL": str(ttl), "Urgency": "high", "Topic": topic})
    except requests.exceptions.RequestException as e:
        return network_failure(e)
    if r.ok:
        return Result("accepted", response={"http": r.status_code})
    if r.status_code in (404, 410):
        return Result("failed", code="gone", response={"http": r.status_code})
    retry = r.status_code == 429 or r.status_code >= 500
    return Result("retry" if retry else "failed", code=f"http_{r.status_code}", response={"http": r.status_code})


def notify(user_id, title, body, topic, ttl):
    """Sends to every browser of this person. None = there is none; accepted = at least one took it.

    topic also replaces an earlier notification about the same dose, so a dose is never shown twice."""
    with db.session() as s:
        browsers = s.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id)).all()
    message = json.dumps({"title": title, "body": body, "tag": topic}, ensure_ascii=False).encode()
    results = []
    for browser in browsers:
        results.append(_send(browser, message, topic, ttl))
        if results[-1].code == "gone":       # switched off in that browser, or the browser was removed
            with db.session() as s:
                s.execute(delete(PushSubscription).where(PushSubscription.id == browser.id))
    return min(results, key=lambda r: ("accepted", "unknown", "retry", "failed").index(r.outcome), default=None)


# ---------------------------------------------------------------- managed by the signed-in user

@router.get("")
def push_key(_user: CurrentUser = Depends(current_user)):
    return {"key": public_key()}


@router.post("/subscribe", status_code=201)
def subscribe(body: PushIn, user: CurrentUser = Depends(current_user)):
    """The browser now belongs to whoever is signed in there."""
    p256dh, auth = body.keys.p256dh.rstrip("="), body.keys.auth.rstrip("=")
    try:
        url = urlsplit(body.endpoint)
        ec.EllipticCurvePublicKey.from_encoded_point(_CURVE, _decode(p256dh))
        if url.scheme != "https" or url.netloc != url.hostname or not _SERVICES.fullmatch(url.netloc) or len(_decode(auth)) != 16:
            raise ValueError
    except ValueError:
        raise HTTPException(422, "The notification service of this browser is not supported") from None
    values = {"user_id": user.id, "p256dh": p256dh, "auth": auth, "created_at": db.utcnow()}
    with db.session() as s:
        s.execute(insert(PushSubscription).values(endpoint=body.endpoint, **values)
                  .on_conflict_do_update(index_elements=["endpoint"], set_=values))
        newest = (select(PushSubscription.id).where(PushSubscription.user_id == user.id)
                  .order_by(PushSubscription.created_at.desc(), PushSubscription.id.desc()).limit(MAX_BROWSERS))
        s.execute(delete(PushSubscription).where(PushSubscription.user_id == user.id, PushSubscription.id.not_in(newest)))
    return {"ok": True}


@router.post("/unsubscribe")
def unsubscribe(body: PushEndpointIn, user: CurrentUser = Depends(current_user)):
    with db.session() as s:
        s.execute(delete(PushSubscription).where(PushSubscription.endpoint == body.endpoint, PushSubscription.user_id == user.id))
    return {"ok": True}


def count(s, user_id):
    return s.scalar(select(func.count()).select_from(PushSubscription).where(PushSubscription.user_id == user_id))
