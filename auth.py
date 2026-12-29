"""auth.py - accounts and sessions.

Access token: 15-minute JWT, kept in memory by the browser and sent as a Bearer header.
Refresh token: random, HttpOnly + SameSite=Strict cookie, rotated on every use, stored only as a hash.
A replayed refresh token revokes the whole session family.
"""

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

import database as db
import mailer
import planner
from config import get_settings
from models import NotificationPreference, OneTimeToken, PushSubscription, RefreshSession, User
from schemas import (AccountIn, EmailIn, LoginIn, PasswordChangeIn, PasswordIn, RegisterIn, ResetIn, TokenIn)
from security import (CurrentUser, any_user, create_access_token, hash_password, hash_token, hit, hit_ip,
                      needs_rehash, new_token, verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])
COOKIE = "healix_refresh"
ROTATION_GRACE = timedelta(seconds=10)      # two tabs refreshing at once are not an attack
CHECK_EMAIL = {"ok": True, "message": "Check your email to continue."}


def user_out(u):
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "timezone": u.timezone,
            "language": u.language, "email_verified": u.email_verified_at is not None}


def _set_cookie(response, token):
    cfg = get_settings()
    response.set_cookie(COOKIE, token, max_age=cfg.refresh_days * 86400, path="/api/auth", httponly=True,
                        secure=cfg.production, samesite="strict")


def _check_origin(request):
    """CSRF defence for the two cookie-authenticated endpoints, on top of SameSite=Strict."""
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in get_settings().allowed_origins:
        raise HTTPException(403, "Request origin is not allowed")


def _issue_session(s, response, user, request, family=None):
    token = new_token()
    s.add(RefreshSession(user_id=user.id, family_id=family or uuid.uuid4(), token_hash=hash_token(token),
                         user_agent=(request.headers.get("user-agent") or "")[:200],
                         expires_at=db.utcnow() + timedelta(days=get_settings().refresh_days)))
    _set_cookie(response, token)
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": user_out(user)}


def _one_time_link(s, user, purpose, path, life):
    s.execute(delete(OneTimeToken).where(OneTimeToken.user_id == user.id, OneTimeToken.purpose == purpose))
    token = new_token()
    s.add(OneTimeToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token),
                       expires_at=db.utcnow() + life))
    # In the URL fragment, so it never reaches server logs or Referer headers.
    return f"{get_settings().frontend_url}{path}#token={token}"


def _use_token(s, token, purpose):
    """Single use, even under concurrent requests."""
    user_id = s.scalar(update(OneTimeToken).where(
        OneTimeToken.token_hash == hash_token(token), OneTimeToken.purpose == purpose,
        OneTimeToken.used_at.is_(None), OneTimeToken.expires_at > func.now(),
    ).values(used_at=func.now()).returning(OneTimeToken.user_id))
    user = s.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(400, "This link is invalid or has expired")
    return user


def _end_all_sessions(s, user):
    user.token_version += 1            # also invalidates access tokens already issued
    s.execute(update(RefreshSession).where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
              .values(revoked_at=func.now()))
    # A stranger's browser must not keep receiving medicine names. The owner's own connects again by itself.
    s.execute(delete(PushSubscription).where(PushSubscription.user_id == user.id))


@router.post("/register", status_code=202)
def register(body: RegisterIn, request: Request):
    hit_ip(request, "register", 20, 3600)
    password_hash = hash_password(body.password)
    with db.session() as s:
        user_id = s.scalar(insert(User).values(
            email=body.email, password_hash=password_hash, full_name=body.full_name, role=body.role,
            language=body.language, timezone=body.timezone,
        ).on_conflict_do_nothing(index_elements=["email"]).returning(User.id))
        if user_id:
            s.add(NotificationPreference(user_id=user_id))
            user = s.get(User, user_id)
            link = _one_time_link(s, user, "verify_email", "/verify-email", timedelta(hours=24))
            mailer.queue(s, body.email, "verify", body.language, link)
    if not user_id and _may_mail("exists", body.email):
        with db.session() as s:
            mailer.queue(s, body.email, "exists", body.language, get_settings().frontend_url + "/login")
    return CHECK_EMAIL                  # the same answer for new and existing emails


def _may_mail(kind, email):
    """Quietly caps repeated mail to one address. Called outside a session (it opens its own)."""
    try:
        hit(f"mail:{kind}:{email}", 3, 3600)
    except HTTPException:
        return False
    return True


@router.post("/verify-email")
def verify_email(body: TokenIn, request: Request):
    hit_ip(request, "verify", 30, 600)
    with db.session() as s:
        user = _use_token(s, body.token, "verify_email")
        user.email_verified_at = user.email_verified_at or db.utcnow()
    return {"ok": True}


@router.post("/resend-verification", status_code=202)
def resend_verification(user: CurrentUser = Depends(any_user)):
    hit(f"resend:{user.id}", 3, 3600)
    with db.session() as s:
        row = s.get(User, user.id)
        if row.email_verified_at is None:
            link = _one_time_link(s, row, "verify_email", "/verify-email", timedelta(hours=24))
            mailer.queue(s, row.email, "verify", row.language, link)
    return CHECK_EMAIL


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    hit_ip(request, "login", 60, 300)
    hit(f"login:{body.email}", 15, 900)
    with db.session() as s:
        user = s.scalar(select(User).where(User.email == body.email))
    if not verify_password(user.password_hash if user else None, body.password) or not user.is_active:
        raise HTTPException(401, "Email or password is incorrect")
    with db.session() as s:
        user = s.get(User, user.id)
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(body.password)
        return _issue_session(s, response, user, request)


@router.post("/refresh")
def refresh(request: Request, response: Response):
    _check_origin(request)
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Please sign in")
    now = db.utcnow()
    replayed = False
    with db.session() as s:
        row = s.scalar(select(RefreshSession).where(RefreshSession.token_hash == hash_token(token)).with_for_update())
        if row is None or row.revoked_at or row.expires_at <= now:
            raise HTTPException(401, "Please sign in")
        if row.rotated_at:
            if now - row.rotated_at <= ROTATION_GRACE:
                raise HTTPException(409, "Session was just refreshed")
            replayed = True             # commit the revocation before answering
            s.execute(update(RefreshSession).where(RefreshSession.family_id == row.family_id,
                                                   RefreshSession.revoked_at.is_(None)).values(revoked_at=now))
        else:
            user = s.get(User, row.user_id)
            if not user.is_active:
                raise HTTPException(401, "Please sign in")
            row.rotated_at = now
            result = _issue_session(s, response, user, request, row.family_id)
    if replayed:
        raise HTTPException(401, "Please sign in")
    return result


@router.post("/logout")
def logout(request: Request, response: Response):
    _check_origin(request)
    token = request.cookies.get(COOKIE)
    if token:
        with db.session() as s:
            family = s.scalar(select(RefreshSession.family_id).where(RefreshSession.token_hash == hash_token(token)))
            if family:
                s.execute(update(RefreshSession).where(RefreshSession.family_id == family,
                                                       RefreshSession.revoked_at.is_(None))
                          .values(revoked_at=func.now()))
    response.delete_cookie(COOKIE, path="/api/auth")
    return {"ok": True}


@router.post("/forgot-password", status_code=202)
def forgot_password(body: EmailIn, request: Request):
    hit_ip(request, "forgot", 10, 3600)
    if not _may_mail("reset", body.email):
        return CHECK_EMAIL
    with db.session() as s:
        user = s.scalar(select(User).where(User.email == body.email, User.is_active))
        if user:
            link = _one_time_link(s, user, "reset_password", "/reset-password", timedelta(minutes=30))
            mailer.queue(s, user.email, "reset", user.language, link)
    return CHECK_EMAIL


@router.post("/reset-password")
def reset_password(body: ResetIn, request: Request):
    hit_ip(request, "reset", 20, 3600)
    password_hash = hash_password(body.password)
    with db.session() as s:
        user = _use_token(s, body.token, "reset_password")
        user.password_hash = password_hash
        user.email_verified_at = user.email_verified_at or db.utcnow()     # the link proved mailbox access
        _end_all_sessions(s, user)
        mailer.queue(s, user.email, "changed", user.language, get_settings().frontend_url + "/forgot-password")
    return {"ok": True}


@router.get("/me")
def me(user: CurrentUser = Depends(any_user)):
    with db.session() as s:
        return user_out(s.get(User, user.id))


@router.patch("/me")
def update_account(body: AccountIn, user: CurrentUser = Depends(any_user)):
    with db.session() as s:
        row = s.get(User, user.id)
        changes = body.model_dump(exclude_none=True)
        moved = "timezone" in changes and changes["timezone"] != row.timezone
        for key, value in changes.items():
            setattr(row, key, value)
        if moved:
            planner.replan_user(s, row.id, row.timezone)
        return user_out(row)


def _confirm_password(user_id, password):
    hit(f"confirm:{user_id}", 10, 900)
    with db.session() as s:
        stored = s.scalar(select(User.password_hash).where(User.id == user_id))
    if not verify_password(stored, password):
        raise HTTPException(400, "Current password is incorrect")


@router.post("/change-password")
def change_password(body: PasswordChangeIn, request: Request, response: Response,
                    user: CurrentUser = Depends(any_user)):
    _confirm_password(user.id, body.current_password)
    password_hash = hash_password(body.new_password)
    with db.session() as s:
        row = s.get(User, user.id)
        row.password_hash = password_hash
        _end_all_sessions(s, row)
        mailer.queue(s, row.email, "changed", row.language, get_settings().frontend_url + "/forgot-password")
        s.flush()
        return _issue_session(s, response, row, request)        # this device stays signed in


@router.post("/delete-account")
def delete_account(body: PasswordIn, response: Response, user: CurrentUser = Depends(any_user)):
    """Permanently deletes the account; all health data goes with it (ON DELETE CASCADE)."""
    _confirm_password(user.id, body.password)
    with db.session() as s:
        s.execute(delete(User).where(User.id == user.id))
    response.delete_cookie(COOKIE, path="/api/auth")
    return {"deleted": True}
