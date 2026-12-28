import hashlib
import hmac
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
import requests
from conftest import MED
from sqlalchemy import select, text
from test_medicines import due_now

import database as db
import reminders
import whatsapp
import worker
from models import Reminder

PHONE = "+9647701234567"


class Meta:
    """Stands in for graph.facebook.com."""

    def __init__(self):
        self.sent, self.replies, self.lock = [], [], threading.Lock()

    def post(self, url, json=None, headers=None, timeout=None):
        assert url == "https://graph.invalid/v27.0/111222333/messages" and headers["Authorization"] == "Bearer test-token"
        with self.lock:
            self.sent.append(json)
            reply = self.replies.pop(0) if self.replies else (200, {"messages": [{"id": f"wamid.{len(self.sent)}"}]})
        if isinstance(reply, Exception):
            raise reply
        r = requests.Response()
        r.status_code, r._content = reply[0], __import__("json").dumps(reply[1]).encode()
        return r

    @property
    def reminders(self):
        return [m for m in self.sent if m["template"]["name"] == "medication_reminder"]


@pytest.fixture
def meta(monkeypatch):
    m = Meta()
    monkeypatch.setattr(whatsapp, "_http", m)
    return m


@pytest.fixture
def user(signup, meta):
    u = signup()
    u("POST", "/notifications/whatsapp/start", {"phone": "0770 123 4567", "consent": True}, 202)
    code = meta.sent[-1]["template"]["components"][0]["parameters"][0]["text"]
    u("POST", "/notifications/whatsapp/verify", {"code": code})
    u("POST", "/medicines", MED, 201)
    return u


def run(now=None):
    """One worker round."""
    with db.session() as s:
        reminders.enqueue_due(s, now)
    with db.session() as s:
        ids = reminders.claim(s, 100, now)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(reminders.deliver, ids))


def rows():
    with db.session() as s:
        return s.scalars(select(Reminder).order_by(Reminder.id)).all()


def webhook(client, value, secret=b"app-secret"):
    body = json.dumps({"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "111222333"}, **value}}]}]}).encode()
    sig = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return client.post("/api/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": sig}).status_code


def test_number_consent_and_code(signup, meta):
    u = signup()
    u("PATCH", "/notifications/settings", {"whatsapp_enabled": True}, 409)               # nothing without consent
    u("POST", "/notifications/whatsapp/start", {"phone": PHONE, "consent": False}, 422)
    u("POST", "/notifications/whatsapp/start", {"phone": "123456", "consent": True}, 422)
    assert meta.sent == []
    assert u("POST", "/notifications/whatsapp/start", {"phone": "٠٧٧٠١٢٣٤٥٦٧", "consent": True}, 202)["number"] == PHONE
    template = meta.sent[0]["template"]
    code = template["components"][0]["parameters"][0]["text"]
    assert template["name"] == "healix_verification_code" and template["components"][1]["sub_type"] == "url"
    with db.session() as s:
        assert code not in str(s.execute(text("SELECT * FROM notification_preferences")).all())
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        u("POST", "/notifications/whatsapp/verify", {"code": wrong}, 400)
    u("POST", "/notifications/whatsapp/verify", {"code": code}, 400)                     # locked after five tries
    u("POST", "/notifications/whatsapp/start", {"phone": PHONE, "consent": True}, 202)
    code = meta.sent[1]["template"]["components"][0]["parameters"][0]["text"]
    out = u("POST", "/notifications/whatsapp/verify", {"code": code})
    assert out["whatsapp_enabled"] and out["whatsapp_verified"] and out["whatsapp_consent_at"]
    assert u("DELETE", "/notifications/whatsapp")["whatsapp_number"] is None


def test_reminder_is_sent_once_with_the_template(user, meta):
    due_now()
    run()
    run()
    assert len(meta.reminders) == 1
    m = meta.reminders[0]
    params = [p["text"] for p in m["template"]["components"][0]["parameters"]]
    assert m["to"] == PHONE and m["type"] == "template" and params[0] == "Vitamin D" and params[1][-2:] in ("AM", "PM")
    assert m["biz_opaque_callback_data"] == f"reminder:{rows()[0].id}"
    r = rows()[0]
    assert r.status == "sent" and r.provider_message_id and r.delivered_at is None       # accepted is not delivered


def test_parallel_workers_do_not_duplicate(user, meta):
    for i in range(6):
        user("POST", "/medicines", {**MED, "name": f"M{i}"}, 201)
    for _ in range(6):
        due_now()
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda _: run(), range(6)))
    assert len(meta.reminders) == len({m["biz_opaque_callback_data"] for m in meta.reminders}) == 6


def test_temporary_error_is_retried(user, meta):
    due_now()
    meta.replies = [(500, {"error": {"code": 131016, "message": "unavailable"}})]
    run()
    r = rows()[0]
    assert (r.status, r.attempts, r.error_code) == ("queued", 1, "131016") and r.send_after > db.utcnow()
    run(db.utcnow() + timedelta(minutes=2))
    r = rows()[0]
    assert (r.status, r.attempts) == ("sent", 2) and len(meta.reminders) == 2


def test_retries_stop(user, meta):
    due_now()
    meta.replies = [(429, {"error": {"code": 130429}})] * 9
    for i in range(8):
        run(db.utcnow() + timedelta(minutes=5 * i))
    assert (rows()[0].status, rows()[0].attempts, len(meta.reminders)) == ("failed", 5, 5)


def test_permanent_error_is_not_retried(user, meta):
    due_now()
    meta.replies = [(400, {"error": {"code": 132001, "message": "Template does not exist"}})]
    run()
    run(db.utcnow() + timedelta(minutes=5))
    r = rows()[0]
    assert (r.status, r.error_code, len(meta.reminders)) == ("failed", "132001", 1)
    log = user("GET", "/notifications/log")["items"][0]
    assert log["status"] == "failed" and log["error_code"] == "132001"


def test_unclear_result_is_never_resent(user, meta, client):
    due_now()
    meta.replies = [requests.ReadTimeout()]
    run()
    run(db.utcnow() + timedelta(minutes=5))
    r = rows()[0]
    assert r.status == "unknown" and len(meta.reminders) == 1
    status = {"id": "wamid.late", "status": "delivered", "biz_opaque_callback_data": f"reminder:{r.id}"}
    assert webhook(client, {"statuses": [status]}) == 200                                # the webhook settles it
    assert rows()[0].status == "delivered" and rows()[0].provider_message_id == "wamid.late"


def test_crash_while_sending_is_not_resent(user, meta):
    due_now()
    with db.session() as s:
        reminders.enqueue_due(s)
    with db.session() as s:
        assert len(reminders.claim(s, 10)) == 1                                           # ...and the worker dies here
    run()
    assert rows()[0].status == "sending"
    run(db.utcnow() + timedelta(minutes=3))
    assert rows()[0].status == "unknown" and meta.reminders == []


def test_restart_keeps_the_queue_and_old_doses_expire(user, meta):
    due_now(5)                                                                            # due while the worker was down
    run()
    assert len(meta.reminders) == 1
    due_now(29 * 60)
    run()
    assert [r.status for r in rows()] == ["sent", "expired"] and len(meta.reminders) == 1


def test_no_message_after_taken_disabled_or_stop(user, meta, client):
    e = due_now()
    with db.session() as s:
        reminders.enqueue_due(s)
    user("POST", f"/doses/{e}/status", {"status": "taken"})
    run()
    due_now()
    with db.session() as s:
        reminders.enqueue_due(s)
    user("PATCH", "/notifications/settings", {"whatsapp_enabled": False})                # after queueing, before sending
    run()
    assert meta.reminders == [] and [r.status for r in rows()] == ["cancelled", "cancelled"]
    user("PATCH", "/notifications/settings", {"whatsapp_enabled": True})
    assert webhook(client, {"messages": [{"from": PHONE[1:], "type": "text", "text": {"body": " إيقاف "}}]}) == 200
    settings = user("GET", "/notifications/settings")
    assert not settings["whatsapp_enabled"] and settings["whatsapp_consent_at"] is None
    due_now()
    run()
    assert meta.reminders == []


def test_followup_and_snooze(user, meta):
    user("PATCH", "/notifications/settings", {"followup_minutes": 10})
    e = due_now()
    run()
    run(db.utcnow() + timedelta(minutes=5))
    assert len(meta.reminders) == 1
    run(db.utcnow() + timedelta(minutes=11))
    run(db.utcnow() + timedelta(minutes=12))
    assert [r.kind for r in rows()] == ["due", "followup"] and len(meta.reminders) == 2
    user("POST", f"/alerts/d{e}/snooze", {"minutes": 10})
    run()
    assert len(meta.reminders) == 2
    run(db.utcnow() + timedelta(minutes=11))
    assert len(meta.reminders) == 3


def test_webhook_security_and_order(user, meta, client):
    due_now()
    run()
    wamid = rows()[0].provider_message_id
    assert webhook(client, {"statuses": [{"id": wamid, "status": "read"}]}, secret=b"wrong") == 403
    assert client.post("/api/webhooks/whatsapp", content=b"{}").status_code == 403
    assert rows()[0].status == "sent"
    for status in ("read", "delivered", "sent", "failed"):                                # out of order and repeated
        assert webhook(client, {"statuses": [{"id": wamid, "status": status}]}) == 200
    assert rows()[0].status == "read" and rows()[0].read_at
    ask = "/api/webhooks/whatsapp?hub.mode=subscribe&hub.challenge=42&hub.verify_token="
    assert client.get(ask + "verify-me").text == "42" and client.get(ask + "nope").status_code == 403


def test_webhook_of_another_business_is_ignored(user, meta, client, monkeypatch):
    due_now()
    run()
    wamid = rows()[0].provider_message_id
    monkeypatch.setattr(whatsapp.get_settings(), "wa_business_id", "999")
    assert webhook(client, {"statuses": [{"id": wamid, "status": "read"}]}) == 200 and rows()[0].status == "sent"


def test_setup_check_reports_and_never_sends(monkeypatch):
    cfg = whatsapp.get_settings()
    lines = whatsapp.check_setup()
    assert (False, "WHATSAPP_BUSINESS_ACCOUNT_ID is missing") in lines and len(lines) == 5
    monkeypatch.setattr(cfg, "wa_business_id", "999")
    good = [{"name": n, "language": lang, "status": "APPROVED", "components": [{"type": "BODY", "text": "{{1}} at {{2}}"}]}
            for n in ("medication_reminder", "healix_verification_code") for lang in ("en_US", "ar")]
    answers = {"111222333": {"display_phone_number": "+1 555", "verified_name": "Healix"},
               "999/subscribed_apps": {"data": [{}]}, "999/message_templates": {"data": good}}

    class Reader:                       # it has no post(): sending would fail the test
        def get(self, url, params=None, headers=None, timeout=None):
            r, answer = requests.Response(), answers[url.removeprefix("https://graph.invalid/v27.0/")]
            r.status_code, r._content = 400 if "error" in answer else 200, json.dumps(answer).encode()
            return r
    monkeypatch.setattr(whatsapp, "_http", Reader())
    assert all(ok for ok, _ in whatsapp.check_setup())
    good[0]["status"], good[1]["components"][0]["text"] = "PENDING", "{{1}}"
    answers["999/subscribed_apps"] = {"error": {"code": 190, "message": "test-token is bad"}}
    bad = [text for ok, text in whatsapp.check_setup() if not ok]
    assert len(bad) == 3 and "Meta error 190" in bad[0] and "PENDING" in bad[1] and "must use exactly" in bad[2]
    assert not any("test-token" in text for text in bad)


def test_unconfigured_server_never_pretends(user, meta, monkeypatch):
    monkeypatch.setattr(whatsapp.get_settings(), "wa_token", "")
    due_now()
    run()
    assert (rows()[0].status, rows()[0].error_code) == ("failed", "whatsapp_not_configured") and meta.reminders == []
    user("POST", "/notifications/whatsapp/start", {"phone": PHONE, "consent": True}, 503)


def test_email_channel(signup, meta, outbox):
    u = signup(language="ar")
    u("PATCH", "/notifications/settings", {"email_enabled": True})
    u("POST", "/medicines", MED, 201)
    due_now()
    outbox.clear()
    run()
    assert outbox[0][0] == u.email and "Vitamin D" in outbox[0][2] and rows()[0].status == "sent" and meta.sent == []


def test_owner_channels_never_carry_other_users(signup, meta, monkeypatch):
    import notifier
    calls = []
    monkeypatch.setattr(notifier, "send", lambda channel, body: calls.append((channel, body)))
    monkeypatch.setenv("NTFY_TOPIC", "topic")
    monkeypatch.setattr(notifier.get_settings(), "owner_email", "owner@example.com")
    owner, other = signup("owner@example.com"), signup("other@example.com")
    owner("POST", "/medicines", {**MED, "name": "OwnerMed"}, 201)
    other("POST", "/medicines", {**MED, "name": "OtherMed"}, 201)
    due_now(user_id=owner.id)
    due_now(user_id=other.id)
    run()
    assert len(calls) == 1 and "OwnerMed" in calls[0][1]


def test_real_worker_process_loop(user, meta):
    due_now()
    stop = threading.Event()
    threads = worker.start(stop)
    for _ in range(100):
        if meta.reminders:
            break
        stop.wait(0.1)
    stop.set()
    for t in threads:
        t.join(10)
    assert len(meta.reminders) == 1 and user("GET", "/health")["worker"] is True


def test_email_retry(signup, monkeypatch):
    import mailer
    signup()
    with db.session() as s:
        mailer.queue(s, "x@example.com", "reset", "en", "link")

    def fail(*a):
        raise OSError("down")
    monkeypatch.setattr(mailer, "send_now", fail)
    worker.send_emails()

    def get():
        with db.session() as s:
            return s.execute(text("SELECT status, attempts, body IS NULL FROM email_jobs ORDER BY id DESC LIMIT 1")).one()
    assert tuple(get()) == ("queued", 1, False)
    for _ in range(4):
        with db.session() as s:
            s.execute(text("UPDATE email_jobs SET send_after = now() WHERE status = 'queued'"))
        worker.send_emails()
    assert tuple(get()) == ("failed", 5, True)
