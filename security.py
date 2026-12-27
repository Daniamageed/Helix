"""security.py - password hashing, tokens, rate limits and the authenticated-user dependency."""

import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

import database as db
from config import get_settings
from models import RateLimit, User

# OWASP-recommended Argon2id settings. The semaphore bounds CPU and memory during login bursts.
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_hash_slots = threading.BoundedSemaphore(8)
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))
ALGORITHM = "HS256"


def hash_password(password):
    with _hash_slots:
        return _hasher.hash(password)


def verify_password(stored, password):
    """`stored=None` still does the full work, so response time does not reveal whether an email exists."""
    with _hash_slots:
        try:
            return _hasher.verify(stored or _DUMMY_HASH, password) and stored is not None
        except (VerificationError, InvalidHashError):
            return False


def needs_rehash(stored):
    return _hasher.check_needs_rehash(stored)


def new_token():
    return secrets.token_urlsafe(32)


def hash_token(token):
    """For random 256-bit tokens; only the hash is stored."""
    return hashlib.sha256(token.encode()).hexdigest()


def hash_code(user_id, number, code):
    """Short numeric codes are keyed with the server secret, so a leaked table cannot be brute-forced."""
    return hmac.new(get_settings().jwt_secret.encode(), f"otp:{user_id}:{number}:{code}".encode(),
                    hashlib.sha256).hexdigest()


def create_access_token(user):
    now = db.utcnow()
    return jwt.encode({"sub": str(user.id), "ver": user.token_version, "typ": "access", "iss": "healix",
                       "iat": now, "exp": now + timedelta(minutes=get_settings().access_minutes)},
                      get_settings().jwt_secret, algorithm=ALGORITHM)


@dataclass(frozen=True)
class CurrentUser:
    id: int
    email: str
    role: str
    timezone: str
    language: str
    verified: bool


_bearer = HTTPBearer(auto_error=False)


def any_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> CurrentUser:
    """Signed in, email possibly not verified yet."""
    denied = HTTPException(401, "Please sign in", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise denied
    try:
        claims = jwt.decode(creds.credentials, get_settings().jwt_secret, algorithms=[ALGORITHM],
                            issuer="healix", options={"require": ["exp", "sub", "ver", "typ"]})
        user_id = int(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        raise denied from None
    if claims["typ"] != "access":
        raise denied
    with db.session() as s:
        row = s.execute(select(User.email, User.role, User.timezone, User.language, User.email_verified_at,
                               User.token_version, User.is_active).where(User.id == user_id)).first()
    if row is None or not row.is_active or row.token_version != claims["ver"]:
        raise denied
    burst_limit(f"u:{user_id}")
    return CurrentUser(user_id, row.email, row.role, row.timezone, row.language, row.email_verified_at is not None)


def current_user(user: CurrentUser = Depends(any_user)) -> CurrentUser:
    if not user.verified:
        raise HTTPException(403, "Please verify your email address first")
    return user


def require_role(*roles):
    def check(user: CurrentUser = Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this")
        return user
    return check


# ---------------------------------------------------------------- rate limits

def client_ip(request):
    return request.client.host if request.client else "unknown"


def hit(key, limit, seconds):
    """Shared fixed-window counter in PostgreSQL: correct across several API processes."""
    now = db.utcnow()
    epoch = int(now.timestamp())
    start = now.replace(microsecond=0) - timedelta(seconds=epoch % seconds)
    with db.session() as s:
        count = s.scalar(insert(RateLimit).values(key=key[:160], window_start=start, count=1)
                         .on_conflict_do_update(index_elements=["key", "window_start"],
                                                set_={"count": RateLimit.count + 1})
                         .returning(RateLimit.count))
    if count > limit:
        raise HTTPException(429, "Too many requests. Please wait and try again.",
                            headers={"Retry-After": str(seconds - epoch % seconds)})


def hit_ip(request, name, limit, seconds):
    if not get_settings().disable_ip_limits:
        hit(f"{name}:ip:{client_ip(request)}", limit, seconds)


_buckets: dict[str, tuple[int, int]] = {}
_buckets_lock = threading.Lock()


def burst_limit(key):
    """Cheap per-process ceiling on ordinary requests."""
    minute = int(time.time() // 60)
    with _buckets_lock:
        if len(_buckets) > 50_000:
            _buckets.clear()
        start, count = _buckets.get(key, (minute, 0))
        count = count + 1 if start == minute else 1
        _buckets[key] = (minute, count)
    if count > get_settings().global_per_minute:
        raise HTTPException(429, "Too many requests. Please wait and try again.", headers={"Retry-After": "60"})
