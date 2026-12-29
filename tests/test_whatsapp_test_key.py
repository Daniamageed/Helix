"""The 360dialog test key: real messages, but to one phone and only 25. Nothing here leaves the computer."""

import re

import pytest
import requests
from conftest import MED
from test_medicines import due_now
from test_reminders import PHONE, rows, run

import whatsapp
from config import Settings

KEY = "TESTKEY0TESTKEY0TESTKEY0TESTKEY0"


class Sandbox:
    def __init__(self):
        self.sent, self.replies = [], []

    def _answer(self, status, body):
        r = requests.Response()
        r.status_code, r._content = status, body
        return r

    def post(self, url, json=None, headers=None, timeout=None):
        assert url == "https://waba-sandbox.360dialog.io/v1/messages" and headers == {"D360-API-KEY": KEY}
        self.sent.append(dict(json))
        status = self.replies.pop(0) if self.replies else 201
        return self._answer(status, b'{"messages":[{"id":"wamid.%d"}]}' % len(self.sent) if status == 201 else b'{"error":"no"}')

    def get(self, url, headers=None, timeout=None):
        assert url == "https://waba-sandbox.360dialog.io/v1/configs/webhook"
        return self._answer(200 if headers == {"D360-API-KEY": KEY} else 401, b"{}")


@pytest.fixture
def sandbox(monkeypatch):
    box = Sandbox()
    monkeypatch.setattr(whatsapp, "_http", box)
    for name, value in (("wa_token", ""), ("wa_phone_id", ""), ("wa_test_key", KEY)):
        monkeypatch.setattr(whatsapp.get_settings(), name, value)
    return box


def verified(signup, sandbox, **extra):
    u = signup(**extra)
    u("POST", "/notifications/whatsapp/start", {"phone": "0770 123 4567", "consent": True}, 202)
    code = re.search(r"\d{6}", sandbox.sent[-1]["text"]["body"])[0]
    u("POST", "/notifications/whatsapp/verify", {"code": code})
    u("POST", "/medicines", MED, 201)
    return u


def test_code_and_reminder_arrive_as_text(signup, sandbox):
    u = verified(signup, sandbox, language="ar")
    settings = u("GET", "/notifications/settings")
    assert settings["whatsapp_test"] and settings["whatsapp_available"] and KEY not in str(settings)
    due_now()
    run()
    run()
    assert len(sandbox.sent) == 2                                    # one code and one reminder, never a repeat
    for m in sandbox.sent:
        assert m["to"] == PHONE[1:] and m["type"] == "text" and "template" not in m
    assert "Vitamin D" in sandbox.sent[1]["text"]["body"] and "حان وقت" in sandbox.sent[1]["text"]["body"]
    assert rows()[0].status == "sent" and rows()[0].delivered_at is None


def test_other_numbers_never_use_up_the_key(signup, sandbox, monkeypatch):
    monkeypatch.setattr(whatsapp.get_settings(), "wa_test_number", "0770 999 8888")
    u = signup()
    u("POST", "/notifications/whatsapp/start", {"phone": PHONE, "consent": True}, 409)
    assert sandbox.sent == []
    u("POST", "/notifications/whatsapp/start", {"phone": "+9647709998888", "consent": True}, 202)
    assert len(sandbox.sent) == 1


def test_number_is_tried_with_a_plus_only_after_a_refusal(signup, sandbox):
    u = signup()
    sandbox.replies = [403, 201]
    u("POST", "/notifications/whatsapp/start", {"phone": PHONE, "consent": True}, 202)
    assert [m["to"] for m in sandbox.sent] == [PHONE[1:], PHONE]
    sandbox.replies = [403, 403]
    u("POST", "/notifications/whatsapp/start", {"phone": PHONE, "consent": True}, 502)
    assert len(sandbox.sent) == 4


def test_used_up_or_unclear_messages_are_not_repeated(signup, sandbox):
    u = verified(signup, sandbox)
    for status, state, code in ((429, "failed", "test_limit_reached"), (504, "unknown", "http_504")):
        before = len(sandbox.sent)
        due_now()
        sandbox.replies = [status]
        run()
        run()
        assert (rows()[-1].status, rows()[-1].error_code) == (state, code) and len(sandbox.sent) == before + 1
    sandbox.replies = [429]
    assert "used up" in u("POST", "/notifications/whatsapp/start", {"phone": PHONE, "consent": True}, 409)["detail"]


def test_a_public_site_must_name_the_number(monkeypatch):
    for name in ("WHATSAPP_API_BASE_URL", "DISABLE_IP_LIMITS", "WHATSAPP_ACCESS_TOKEN"):
        monkeypatch.delenv(name)
    for name, value in {"APP_ENV": "production", "FRONTEND_URL": "https://healix.test", "ALLOWED_ORIGINS": "https://healix.test",
                        "EMAIL_BACKEND": "smtp", "D360_SANDBOX_KEY": KEY}.items():
        monkeypatch.setenv(name, value)
    assert Settings().whatsapp_route is None
    monkeypatch.setenv("D360_SANDBOX_NUMBER", PHONE)
    assert Settings().whatsapp_route == "test"
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "real")              # a real account is always preferred
    assert Settings().whatsapp_route == "meta"


def test_setup_check_reads_only(sandbox, monkeypatch):
    result = whatsapp.check_setup()
    assert all(ok for ok, _ in result) and KEY not in str(result) and sandbox.sent == []
    monkeypatch.setattr(whatsapp.get_settings(), "wa_test_key", "wrong")
    assert not whatsapp.check_setup()[0][0]
