"""WhatsApp through ElevenLabs, an official partner. Nothing here leaves the computer."""

import json

import pytest
import requests
from conftest import MED
from test_medicines import due_now
from test_reminders import PHONE, rows, run

import whatsapp
from config import Settings

KEY = "sk_test_only"
URL = "https://api.elevenlabs.io/v1/convai"


def answer(status, body):
    r = requests.Response()
    r.status_code, r._content = status, json.dumps(body).encode()
    return r


class Partner:
    def __init__(self):
        self.sent, self.replies, self.pages = [], [], {}

    def post(self, url, json=None, headers=None, timeout=None):
        assert url == f"{URL}/whatsapp/outbound-message" and headers == {"xi-api-key": KEY}
        self.sent.append(json)
        reply = self.replies.pop(0) if self.replies else (200, {"conversation_id": f"conv_{len(self.sent)}"})
        if isinstance(reply, Exception):
            raise reply
        return answer(*reply)

    def get(self, url, headers=None, timeout=None):
        assert headers == {"xi-api-key": KEY}
        return answer(*self.pages[url.removeprefix(URL)])


@pytest.fixture
def partner(monkeypatch):
    p = Partner()
    monkeypatch.setattr(whatsapp, "_http", p)
    for name, value in (("wa_token", ""), ("wa_phone_id", ""), ("eleven_key", KEY), ("eleven_phone_id", "555"),
                        ("eleven_agent_id", "agent_1")):
        monkeypatch.setattr(whatsapp.get_settings(), name, value)
    return p


def verified(signup, partner, **extra):
    u = signup(**extra)
    u("POST", "/notifications/whatsapp/start", {"phone": "0770 123 4567", "consent": True}, 202)
    u("POST", "/notifications/whatsapp/verify", {"code": partner.sent[-1]["template_params"][0]["parameters"][0]["text"]})
    u("POST", "/medicines", MED, 201)
    return u


def test_any_number_gets_its_code_and_reminder(signup, partner):
    u = verified(signup, partner, language="ar")
    settings = u("GET", "/notifications/settings")
    assert settings["whatsapp_available"] and not settings["whatsapp_test"] and not settings["whatsapp_replies"]
    assert KEY not in str(settings)
    due_now()
    run()
    run()
    code, reminder = partner.sent                                    # never a repeat
    for m in partner.sent:
        assert (m["whatsapp_phone_number_id"], m["whatsapp_user_id"], m["agent_id"]) == ("555", PHONE[1:], "agent_1")
        assert m["template_language_code"] == "ar"
    assert code["template_name"] == "healix_verification_code" and code["template_params"][1]["index"] == 0
    assert reminder["template_name"] == "medication_reminder"
    [body] = reminder["template_params"]
    assert body["type"] == "body" and "Vitamin D" in body["parameters"][0]["text"] and len(body["parameters"]) == 2
    assert (rows()[0].status, rows()[0].provider_message_id, rows()[0].delivered_at) == ("sent", "conv_2", None)


def test_failures(signup, partner):
    verified(signup, partner)
    refused = {"detail": {"status": "missing_permissions", "code": "unauthorized", "message": "missing the permission", "request_id": "r1"}}
    for reply, state, code in (((401, refused), "failed", "missing_permissions"), ((422, {"detail": [{"msg": "x"}]}), "failed", "http_422"),
                               ((504, {}), "unknown", "http_504"), (requests.exceptions.ReadTimeout(), "unknown", "ReadTimeout"),
                               ((200, {}), "unknown", "unexpected_response"), ((503, {"detail": {"status": "busy"}}), "queued", "busy"),
                               ((429, {"detail": {"status": "system_busy"}}), "queued", "system_busy")):
        before = len(partner.sent)
        due_now()
        partner.replies = [reply]
        run()
        assert (rows()[-1].status, rows()[-1].error_code) == (state, code) and len(partner.sent) == before + 1


def test_order_of_the_three_ways(monkeypatch):
    for name in ("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("D360_SANDBOX_KEY", "one-phone")
    monkeypatch.setenv("ELEVENLABS_API_KEY", KEY)
    assert Settings().whatsapp_route == "test"                        # the key alone cannot send yet
    monkeypatch.setenv("ELEVENLABS_WHATSAPP_PHONE_NUMBER_ID", "555")
    monkeypatch.setenv("ELEVENLABS_AGENT_ID", "agent_1")
    assert Settings().whatsapp_route == "elevenlabs"
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "real")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "111")
    assert Settings().whatsapp_route == "meta"


def test_setup_check_reads_only_and_says_what_is_missing(partner, monkeypatch):
    numbers, agent = "/whatsapp-accounts", "/agents/agent_1"
    partner.pages[numbers] = (401, {"detail": {"message": "The API key you used is missing the permission convai_read"}})
    assert whatsapp.check_setup() == [(False, "ElevenLabs refused: The API key you used is missing the permission convai_read")]
    partner.pages = {numbers: (200, {"items": []}), agent: (200, {"platform_settings": {"privacy": {"zero_retention_mode": False}}})}
    assert [ok for ok, _ in whatsapp.check_setup()] == [True, False, False]
    partner.pages[numbers] = (200, {"items": [{"phone_number": "+964 1", "phone_number_id": "999"}]})
    assert "ELEVENLABS_WHATSAPP_PHONE_NUMBER_ID=999" in str(whatsapp.check_setup())
    partner.pages[numbers] = (200, {"items": [{"phone_number": "+964 1", "phone_number_id": "555"}]})
    partner.pages[agent] = (200, {"platform_settings": {"privacy": {"zero_retention_mode": True}}})
    result = whatsapp.check_setup()
    assert all(ok for ok, _ in result) and len(result) == 3 and KEY not in str(result) and partner.sent == []
    monkeypatch.setattr(whatsapp.get_settings(), "eleven_agent_id", "")
    assert whatsapp.check_setup()[-1] == (False, "ELEVENLABS_AGENT_ID is missing")
