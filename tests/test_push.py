"""Phone and browser notifications. The push services are replaced by a stand-in that reads messages like a browser."""

import base64
import json
import time
from datetime import timedelta

import jwt
import pytest
import requests
from conftest import MED, PASSWORD, link_token
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from test_medicines import due_now
from test_reminders import rows, run

import database as db
import push
from models import PushSubscription

CURVE = ec.SECP256R1()


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class Browser:
    """Subscribes like a real browser and decrypts what it receives."""

    def __init__(self, name, host="fcm.googleapis.com"):
        self.endpoint = f"https://{host}/fcm/send/{name}"
        self.private, self.auth = ec.generate_private_key(CURVE), b"0123456789abcdef"
        self.public = push._raw(self.private.public_key())
        self.subscription = {"endpoint": self.endpoint, "keys": {"p256dh": b64(self.public), "auth": b64(self.auth)}}

    def read(self, data):
        salt, size, sender, body = data[:16], data[20], data[21:86], data[86:]
        assert size == 65
        shared = self.private.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVE, sender))
        secret = push._derive(self.auth, shared, b"WebPush: info\0" + self.public + sender, 32)
        text = AESGCM(push._derive(salt, secret, b"Content-Encoding: aes128gcm\0", 16)).decrypt(
            push._derive(salt, secret, b"Content-Encoding: nonce\0", 12), body, None)
        assert text[-1:] == b"\x02"
        return json.loads(text[:-1])


class Service:
    """Stands in for the push services."""

    def __init__(self):
        self.sent, self.replies = [], {}

    def post(self, url, data=None, headers=None, timeout=None, allow_redirects=None):
        assert allow_redirects is False
        self.sent.append((url, data, headers))
        reply = self.replies.get(url, 201)
        if isinstance(reply, Exception):
            raise reply
        r = requests.Response()
        r.status_code = reply
        return r


@pytest.fixture
def service(monkeypatch):
    s = Service()
    monkeypatch.setattr(push, "_http", s)
    return s


def saved():
    with db.session() as s:
        return [(p.user_id, p.endpoint) for p in s.scalars(select(PushSubscription).order_by(PushSubscription.id))]


def test_encryption_matches_the_published_example():
    """RFC 8291, section 5."""
    sender = ec.derive_private_key(int.from_bytes(unb64("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")), CURVE)
    out = push.encrypt(b"When I grow up, I want to be a watermelon",
                       unb64("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"),
                       unb64("BTBZMqHH6r4Tts7J_aSIgg"), sender, unb64("DGv6ra1nlYgDCS1FRnbzlw"))
    assert b64(out) == ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6Tlz"
                        "AC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")


def test_due_dose_reaches_the_phone_once(signup, service):
    u, phone = signup(language="ar"), Browser("phone")
    assert u("GET", "/notifications/settings")["push_browsers"] == 0
    u("POST", "/push/subscribe", phone.subscription, 201)
    u("POST", "/push/subscribe", phone.subscription, 201)            # the website repeats this on every visit
    assert u("GET", "/notifications/settings")["push_browsers"] == 1
    u("POST", "/medicines", MED, 201)
    due_now()
    run()
    run()
    [(url, data, headers)] = service.sent
    message = phone.read(data)
    assert url == phone.endpoint and "Vitamin D" in message["title"] and "حان وقت" in message["title"]
    assert message["body"].startswith("1 tablet") and message["tag"] == headers["Topic"] == f"dose-{rows()[0].dose_event_id}"
    assert b"Vitamin" not in data and headers["TTL"] == "1800" and headers["Urgency"] == "high"
    assert (rows()[0].channel, rows()[0].status) == ("push", "sent")
    assert u("GET", "/notifications/log")["items"][0]["channel"] == "push"
    token, key = headers["Authorization"].removeprefix("vapid t=").split(", k=")
    assert key == u("GET", "/push")["key"]
    claims = jwt.decode(token, ec.EllipticCurvePublicKey.from_encoded_point(CURVE, unb64(key)), ["ES256"],
                        audience="https://fcm.googleapis.com")
    assert claims["sub"].startswith("mailto:") and 0 < claims["exp"] - time.time() < 86400


def test_only_real_push_services_are_accepted(signup, service):
    u, b = signup(), Browser("x")
    for endpoint in ("http://fcm.googleapis.com/x-x-x-x-x", "https://127.0.0.1/x-x-x-x-x", "https://localhost/x-x-x-x-x",
                     "https://fcm.googleapis.com.evil.example/x", "https://evil.example/fcm.googleapis.com",
                     "https://fcm.googleapis.com@evil.example/x", "https://fcm.googleapis.com:8443/x-x", "https://evilpush.apple.com/x-x",
                     "https://169.254.169.254/latest/meta-data", "https://fcm.googleapis.com\\@evil.example/x"):
        u("POST", "/push/subscribe", {**b.subscription, "endpoint": endpoint}, 422)
    for keys in ({"p256dh": b64(b"\x04" + b"1" * 64), "auth": b64(b.auth)}, {"p256dh": b64(b.public), "auth": b64(b"0" * 17)}):
        u("POST", "/push/subscribe", {"endpoint": b.endpoint, "keys": keys}, 422)
    assert saved() == []
    for host in ("web.push.apple.com", "updates.push.services.mozilla.com", "wns2-par02p.notify.windows.com"):
        u("POST", "/push/subscribe", Browser("ok", host).subscription, 201)
    assert len(saved()) == 3


def test_browsers_belong_to_one_person(client, signup, service):
    a, b, shared = signup(), signup("b@example.com"), Browser("shared")
    a("POST", "/push/subscribe", shared.subscription, 201)
    b("POST", "/push/unsubscribe", {"endpoint": shared.endpoint})                 # not b's: nothing happens
    assert saved() == [(a.id, shared.endpoint)]
    b("POST", "/push/subscribe", shared.subscription, 201)                        # b signs in on the same phone
    assert saved() == [(b.id, shared.endpoint)]
    a("POST", "/medicines", MED, 201)
    due_now()
    run()
    assert service.sent == []                                                     # b never sees a's medicine
    b("POST", "/push/unsubscribe", {"endpoint": shared.endpoint})
    assert saved() == []
    for i in range(7):
        a("POST", "/push/subscribe", Browser(f"n{i}").subscription, 201)
    assert [e[-2:] for _, e in saved()] == ["n2", "n3", "n4", "n5", "n6"]         # the newest five
    for method, path in (("GET", "/api/push"), ("POST", "/api/push/subscribe"), ("POST", "/api/push/unsubscribe"),
                         ("POST", "/api/notifications/test")):
        assert client.request(method, path, json={}).status_code == 401


def test_removed_browser_is_forgotten_and_others_still_get_it(signup, service):
    u, old, new = signup(), Browser("old"), Browser("new")
    u("POST", "/push/subscribe", old.subscription, 201)
    u("POST", "/push/subscribe", new.subscription, 201)
    u("POST", "/medicines", MED, 201)
    service.replies = {old.endpoint: 410}
    due_now()
    run()
    assert rows()[0].status == "sent" and saved() == [(u.id, new.endpoint)]
    service.replies = {new.endpoint: 404}
    due_now()
    run()
    assert (rows()[1].status, rows()[1].error_code) == ("failed", "gone") and saved() == []


def test_failures_follow_the_same_rules_as_other_messages(signup, service):
    u, phone = signup(), Browser("phone")
    u("POST", "/push/subscribe", phone.subscription, 201)
    u("POST", "/medicines", MED, 201)
    service.replies = {phone.endpoint: 503}
    due_now()
    run()
    assert (rows()[0].status, rows()[0].error_code) == ("queued", "http_503")
    service.replies = {}
    run(db.utcnow() + timedelta(minutes=2))
    assert rows()[0].status == "sent" and len(service.sent) == 2
    service.replies = {phone.endpoint: requests.exceptions.ReadTimeout()}         # it may have arrived: never repeated
    due_now()
    run()
    run(db.utcnow() + timedelta(minutes=2))
    assert rows()[1].status == "unknown" and len(service.sent) == 3


def test_switched_off_before_sending(signup, service):
    import reminders
    u, phone = signup(), Browser("phone")
    u("POST", "/push/subscribe", phone.subscription, 201)
    u("POST", "/medicines", MED, 201)
    due_now()
    with db.session() as s:
        reminders.enqueue_due(s)
    u("POST", "/push/unsubscribe", {"endpoint": phone.endpoint})
    run()
    assert rows()[0].status == "cancelled" and service.sent == []


def test_password_change_and_reset_disconnect_every_browser(client, signup, service, outbox):
    u = signup()
    u("POST", "/push/subscribe", Browser("stranger").subscription, 201)
    r = u("POST", "/auth/change-password", {"current_password": PASSWORD, "new_password": "another good password"})
    assert saved() == []
    u.headers = {"Authorization": f"Bearer {r['access_token']}"}
    u("POST", "/push/subscribe", Browser("stranger").subscription, 201)
    client.post("/api/auth/forgot-password", json={"email": u.email})
    client.post("/api/auth/reset-password", json={"token": link_token(outbox, u.email), "password": "a third good password"})
    assert saved() == []


def test_test_message(signup, service, outbox):
    u, phone = signup(), Browser("phone")
    u("POST", "/notifications/test", expect=409)                                  # nothing is on yet
    u("POST", "/push/subscribe", phone.subscription, 201)
    assert u("POST", "/notifications/test") == {"push": True, "email": False}
    assert phone.read(service.sent[0][1])["title"] == "Healix test message"
    u("PATCH", "/notifications/settings", {"email_enabled": True})
    service.replies = {phone.endpoint: 500}
    assert u("POST", "/notifications/test") == {"push": False, "email": True}
    import worker
    worker.send_emails(10)
    assert outbox[-1][0] == u.email and outbox[-1][1] == "Healix test message" and "http://localhost:3000" in outbox[-1][2]
    u("PATCH", "/notifications/settings", {"email_enabled": False})
    u("POST", "/notifications/test", expect=502)
    for expect in (502, 502, 429):                                                # six an hour
        u("POST", "/notifications/test", expect=expect)
    assert rows() == []


def test_account_deletion_removes_its_browsers(signup, service):
    u = signup()
    u("POST", "/push/subscribe", Browser("phone").subscription, 201)
    u("POST", "/auth/delete-account", {"password": PASSWORD})
    assert saved() == []
