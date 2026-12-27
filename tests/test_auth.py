import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import jwt
from conftest import PASSWORD, link_token
from sqlalchemy import select, text

import database as db
from config import get_settings
from models import EmailJob, RefreshSession, User

ORIGIN = {"Origin": "http://localhost:3000"}


def test_register_verify_login(client, outbox):
    body = {"email": "New@Example.com", "password": PASSWORD}
    assert client.post("/api/auth/register", json=body).status_code == 202
    r = client.post("/api/auth/login", json=body)
    token = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert r.json()["user"]["email_verified"] is False
    assert client.get("/api/auth/me", headers=token).status_code == 200
    assert client.get("/api/medicines", headers=token).status_code == 403          # no health data before verification
    link = link_token(outbox, "new@example.com")
    assert client.post("/api/auth/verify-email", json={"token": link}).status_code == 200
    assert client.post("/api/auth/verify-email", json={"token": link}).status_code == 400      # single use
    assert client.get("/api/medicines", headers=token).status_code == 200
    with db.session() as s:
        u = s.scalar(select(User))
        assert u.password_hash.startswith("$argon2id$") and PASSWORD not in u.password_hash
        assert s.scalar(select(EmailJob.body)) is None                                # link removed once sent


def test_register_does_not_reveal_accounts(client, outbox, signup):
    signup("a@example.com")
    first = client.post("/api/auth/register", json={"email": "b@example.com", "password": PASSWORD})
    again = client.post("/api/auth/register", json={"email": "a@example.com", "password": "another password"})
    assert (first.status_code, first.json()) == (again.status_code, again.json())
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "another password"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD}).status_code == 200


def test_concurrent_registration_creates_one_account(client):
    body = {"email": "race@example.com", "password": PASSWORD}
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client.post("/api/auth/register", json=body).status_code, range(8)))
    assert codes == [202] * 8
    with db.session() as s:
        assert s.scalar(text("SELECT count(*) FROM users")) == 1


def test_validation(client):
    for bad in ({"email": "nope", "password": PASSWORD}, {"email": "a@example.com", "password": "short"},
                {"email": "a@example.com", "password": PASSWORD, "role": "admin"},
                {"email": "a@example.com", "password": PASSWORD, "is_active": True},
                {"email": "a@example.com", "password": PASSWORD, "timezone": "Mars/Base"}):
        r = client.post("/api/auth/register", json=bad)
        assert r.status_code == 422
        assert bad["password"] not in r.text            # submitted values are never echoed


def test_bad_tokens(client, signup):
    u = signup()
    secret, now = get_settings().jwt_secret, db.utcnow()
    good = {"sub": str(u.id), "ver": 0, "typ": "access", "iss": "healix", "exp": now + timedelta(minutes=5)}
    bad = [jwt.encode({**good, "exp": now - timedelta(minutes=1)}, secret, "HS256"),
           jwt.encode(good, "x" * 40, "HS256"), jwt.encode(good, None, "none"),
           jwt.encode({**good, "typ": "refresh"}, secret, "HS256"), jwt.encode({**good, "ver": 9}, secret, "HS256"), "junk"]
    for t in bad:
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_every_data_endpoint_needs_login(client):
    import api
    public = {"/api/health", "/api/webhooks/whatsapp"}
    checked = 0
    for path, methods in api.app.openapi()["paths"].items():
        if path in public or path.startswith("/api/auth"):
            continue
        for method in methods:
            url = path.replace("{alert_id}", "d1")
            for name in ("medicine_id", "event_id", "conversation_id", "link_id", "patient_id"):
                url = url.replace("{%s}" % name, "1")
            assert client.request(method, url, json={}).status_code == 401, (method, path)
            checked += 1
    assert checked > 30


def test_refresh_rotation_and_replay(client, signup):
    signup()
    first = client.cookies["healix_refresh"]
    r = client.post("/api/auth/refresh", headers=ORIGIN)
    assert r.status_code == 200 and client.cookies["healix_refresh"] != first
    second = client.cookies["healix_refresh"]

    def refresh(cookie):
        client.cookies.clear()
        return client.post("/api/auth/refresh", headers={**ORIGIN, "Cookie": f"healix_refresh={cookie}"}).status_code
    assert refresh(first) == 409                        # another tab, moments ago: session survives
    with db.session() as s:
        s.execute(text("UPDATE refresh_sessions SET rotated_at = rotated_at - interval '1 minute' WHERE rotated_at IS NOT NULL"))
    assert refresh(first) == 401                        # a real replay: the whole family is revoked
    assert refresh(second) == 401
    with db.session() as s:
        assert all(x.revoked_at and len(x.token_hash) == 64 for x in s.scalars(select(RefreshSession)))


def test_refresh_cookie_flags_and_origin(client, signup):
    signup()
    r = client.post("/api/auth/refresh", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    cookie = client.post("/api/auth/refresh", headers=ORIGIN).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/auth" in cookie


def test_logout(client, signup):
    signup()
    cookie = client.cookies["healix_refresh"]
    assert client.post("/api/auth/logout", headers=ORIGIN).status_code == 200
    assert client.post("/api/auth/refresh", headers={**ORIGIN, "Cookie": f"healix_refresh={cookie}"}).status_code == 401


def test_password_reset(client, outbox, signup):
    u = signup()
    old_cookie = client.cookies["healix_refresh"]
    known = client.post("/api/auth/forgot-password", json={"email": u.email})
    unknown = client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    token = link_token(outbox, u.email)
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400     # wrong purpose
    body = {"token": token, "password": "a brand new password"}
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda _: client.post("/api/auth/reset-password", json=body).status_code, range(4)))
    assert codes == [200, 400, 400, 400]
    u("GET", "/auth/me", expect=401)                      # issued access tokens die too
    assert client.post("/api/auth/refresh", headers={**ORIGIN, "Cookie": f"healix_refresh={old_cookie}"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": u.email, "password": PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", json={"email": u.email, "password": "a brand new password"}).status_code == 200


def test_change_password_and_delete_account(client, signup):
    u = signup()
    u("POST", "/auth/change-password", {"current_password": "wrong", "new_password": "a brand new password"}, 400)
    r = u("POST", "/auth/change-password", {"current_password": PASSWORD, "new_password": "a brand new password"})
    u("GET", "/auth/me", expect=401)
    u.headers = {"Authorization": "Bearer " + r["access_token"]}
    u("POST", "/medicines", {"name": "X", "dose": "1", "times": ["08:00"], "quantity": 1}, 201)
    u("POST", "/auth/delete-account", {"password": PASSWORD}, 400)
    assert u("POST", "/auth/delete-account", {"password": "a brand new password"}) == {"deleted": True}
    with db.session() as s:
        for table in ("users", "medicines", "schedules", "dose_events", "refresh_sessions", "notification_preferences"):
            assert s.scalar(text(f"SELECT count(*) FROM {table}")) == 0, table


def test_login_is_rate_limited(client, signup):
    signup()
    codes = [client.post("/api/auth/login", json={"email": "a@example.com", "password": "bad"}).status_code for _ in range(16)]
    assert codes[0] == 401 and codes[-1] == 429


def test_unknown_email_costs_the_same_work(client, signup):
    signup()

    def timed(email):
        start = time.perf_counter()
        client.post("/api/auth/login", json={"email": email, "password": "bad"})
        return time.perf_counter() - start
    timed("a@example.com")
    known = sorted(timed("a@example.com") for _ in range(5))[2]
    unknown = sorted(timed("zz@example.com") for _ in range(5))[2]
    assert unknown > known * 0.4                          # hashing happens in both cases


def test_headers_cors_and_size(client):
    r = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"] and r.headers["cache-control"] == "no-store"
    ok = client.get("/api/health", headers=ORIGIN)
    assert ok.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert client.post("/api/auth/login", content=b"x" * 300_000).status_code == 413
    assert client.post("/api/auth/login", content=(b"x" * 100_000 for _ in range(4)),
                       headers={"Content-Type": "application/json"}).status_code == 413


def test_production_refuses_unsafe_settings(monkeypatch):
    import pytest

    from config import ConfigError, Settings
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ConfigError):
        Settings()                                        # http frontend
    monkeypatch.setenv("FRONTEND_URL", "https://healix.example")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://healix.example")
    with pytest.raises(ConfigError):
        Settings()                                        # file email backend
    monkeypatch.setenv("EMAIL_BACKEND", "smtp")
    with pytest.raises(ConfigError):
        Settings()                                        # disabled limits
    monkeypatch.setenv("DISABLE_IP_LIMITS", "false")
    for name in ("WHATSAPP_API_BASE_URL", "GEMINI_API_BASE_URL", "OPENFDA_URL"):
        for other in ("WHATSAPP_API_BASE_URL", "GEMINI_API_BASE_URL", "OPENFDA_URL"):
            monkeypatch.delenv(other, raising=False)
        monkeypatch.setenv(name, "http://127.0.0.1:1")
        with pytest.raises(ConfigError):
            Settings()                                    # stand-in providers
        monkeypatch.delenv(name)
    assert Settings().production
    monkeypatch.setenv("JWT_SECRET", "short")
    with pytest.raises(ConfigError):
        Settings()
