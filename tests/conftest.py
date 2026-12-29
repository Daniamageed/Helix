"""Tests run on real PostgreSQL in throwaway databases. No real email, WhatsApp or Gemini call is possible:
credentials are blanked before the app loads, and outgoing HTTP is blocked."""

import os
import re
import sys
from pathlib import Path

ADMIN_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://healix:healix_local_only@127.0.0.1:5434/healix")
DB_NAME = f"healix_test_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
os.environ.update({
    "APP_ENV": "test", "DATABASE_URL": ADMIN_URL.rsplit("/", 1)[0] + "/" + DB_NAME,
    "JWT_SECRET": "test-secret-test-secret-test-secret-1234", "FRONTEND_URL": "http://localhost:3000",
    "ALLOWED_ORIGINS": "http://localhost:3000", "EMAIL_BACKEND": "file", "GEMINI_API_KEY": "", "GEMINI_MODEL": "gemini-3.8-flash",
    "WHATSAPP_ACCESS_TOKEN": "test-token", "WHATSAPP_PHONE_NUMBER_ID": "111222333", "WHATSAPP_APP_SECRET": "app-secret",
    "WHATSAPP_VERIFY_TOKEN": "verify-me", "WHATSAPP_BUSINESS_ACCOUNT_ID": "",
    "EMAIL_FROM_NAME": "", "WHATSAPP_API_BASE_URL": "https://graph.invalid", "D360_SANDBOX_KEY": "", "D360_SANDBOX_NUMBER": "",
    "ELEVENLABS_API_KEY": "", "ELEVENLABS_WHATSAPP_PHONE_NUMBER_ID": "", "ELEVENLABS_AGENT_ID": "",
    "OWNER_NOTIFY_EMAIL": "", "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "", "NTFY_TOPIC": "",
    "DISABLE_IP_LIMITS": "true", "DB_POOL_SIZE": "10", "GMAIL_USER": "", "GMAIL_PASSWORD": "", "GMAIL_APP_PASSWORD": "",
})
sys.path.insert(0, str(Path(__file__).parent.parent))

import psycopg  # noqa: E402
import pytest  # noqa: E402
import requests  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

import database as db  # noqa: E402
import mailer  # noqa: E402
import security  # noqa: E402
import worker  # noqa: E402

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
def _database():
    with psycopg.connect(ADMIN_URL, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{DB_NAME}"')
        c.execute(f'ALTER DATABASE "{DB_NAME}" SET synchronous_commit = off')      # throwaway data: faster tests
    command.upgrade(Config(str(Path(__file__).parent.parent / "alembic.ini")), "head")
    yield
    db.get_engine().dispose()
    with psycopg.connect(ADMIN_URL, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    with db.session() as s:
        s.execute(text("TRUNCATE users, drugs, rate_limits, email_jobs, worker_heartbeats RESTART IDENTITY CASCADE"))
    security._buckets.clear()

    def blocked(*a, **k):
        raise AssertionError("A test tried to reach the network")
    monkeypatch.setattr(requests.Session, "request", blocked)


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "send_now", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


@pytest.fixture
def client():
    import api
    with TestClient(api.app, raise_server_exceptions=False) as c:
        yield c


class Person:
    def __init__(self, client, email, token, user):
        self.client, self.email, self.id = client, email, user["id"]
        self.headers = {"Authorization": f"Bearer {token}"}

    def __call__(self, method, path, body=None, expect=200):
        r = self.client.request(method, "/api" + path, json=body, headers=self.headers)
        assert r.status_code == expect, (method, path, r.status_code, r.text)
        return r.json()


def link_token(outbox, to):
    worker.send_emails(100)
    body = [b for t, _, b in outbox if t == to][-1]
    return re.search(r"#token=([\w-]+)", body).group(1)


@pytest.fixture
def signup(client, outbox):
    def make(email="a@example.com", role="patient", **extra):
        r = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "role": role, **extra})
        assert r.status_code == 202, r.text
        assert client.post("/api/auth/verify-email", json={"token": link_token(outbox, email)}).status_code == 200
        r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return Person(client, email, r.json()["access_token"], r.json()["user"])
    return make


MED = {"name": "Vitamin D", "dose": "1 tablet", "times": ["08:00", "20:00"], "quantity": 30}
