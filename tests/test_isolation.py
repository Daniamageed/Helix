"""User A must never read, change or delete anything of user B's."""

import pytest
from conftest import MED
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

import chat_service
import database as db
from models import DoseEvent, Notice, Reminder


@pytest.fixture
def world(signup, monkeypatch):
    async def reply(message, *a):
        return chat_service._reply("answer", "en", "ai")
    monkeypatch.setattr(chat_service, "ai_reply", reply)
    a, b = signup("a@example.com"), signup("b@example.com")
    med = b("POST", "/medicines", {**MED, "name": "SecretMed", "quantity": 5}, 201)
    b("PUT", "/patient", {"conditions": "SecretCondition", "allergies": "SecretAllergy"})
    b("POST", f"/medicines/{med['id']}/take")
    chat = b("POST", "/chat", {"message": "SecretQuestion"})
    b("POST", "/care-links", {"email": "doc@example.com"}, 201)
    with db.session() as s:
        event = s.scalar(select(DoseEvent.id).where(DoseEvent.user_id == b.id, DoseEvent.status == "pending"))
        s.execute(text("UPDATE dose_events SET due_at = now() - interval '1 minute' WHERE id = :i"), {"i": event})
        s.add(Reminder(user_id=b.id, dose_event_id=event, channel="whatsapp", idempotency_key="k", send_after=db.utcnow()))
        notice = s.scalar(select(Notice.id).where(Notice.user_id == b.id))
    link = b("GET", "/care-links")[0]["id"]
    return a, b, {"med": med["id"], "event": event, "notice": notice, "chat": chat["conversation_id"], "link": link}


def snapshot():
    with db.session() as s:
        return {t: s.execute(text(f"SELECT * FROM {t} WHERE user_id = 2 ORDER BY 1")).all()
                for t in ("medicines", "dose_events", "patient_profiles", "chat_messages", "conversations", "notices",
                          "reminders", "notification_preferences")}


def test_direct_ids_are_not_found(world):
    a, _b, i = world
    before = snapshot()
    for method, path, body in [
        ("GET", f"/medicines/{i['med']}", None), ("PUT", f"/medicines/{i['med']}", MED),
        ("DELETE", f"/medicines/{i['med']}", None), ("PUT", f"/medicines/{i['med']}/quantity", {"quantity": 1}),
        ("POST", f"/medicines/{i['med']}/take", None), ("POST", f"/medicines/{i['med']}/review", None),
        ("POST", f"/doses/{i['event']}/status", {"status": "taken"}),
        ("POST", f"/alerts/d{i['event']}/taken", None), ("POST", f"/alerts/d{i['event']}/snooze", {"minutes": 10}),
        ("POST", f"/alerts/n{i['notice']}/dismiss", None), ("GET", f"/history?before={i['event']}", None),
        ("GET", f"/conversations/{i['chat']}", None), ("DELETE", f"/conversations/{i['chat']}", None),
        ("POST", "/chat", {"message": "hi", "conversation_id": i["chat"]}),
        ("POST", "/chat", {"message": "hi", "medicine_id": i["med"]}),
        ("DELETE", f"/care-links/{i['link']}", None),
    ]:
        a(method, path, body, expect=404)
    assert snapshot() == before


def test_lists_only_contain_own_data(world):
    a, b, i = world
    for path in ("/medicines", "/history", "/doses/today", "/doses/upcoming", "/alerts", "/conversations", "/patient",
                 "/adherence", "/notifications/log", "/notifications/settings", "/care-links", f"/history?medicine_id={i['med']}"):
        assert "Secret" not in str(a("GET", path)) and "doc@" not in str(a("GET", path)), path
    assert a("GET", "/notifications/log")["items"] == [] and b("GET", "/notifications/log")["items"]
    assert "SecretMed" in str(b("GET", "/medicines"))


def test_user_id_in_body_is_refused(world):
    a, b, _ = world
    a("POST", "/medicines", {**MED, "user_id": b.id}, expect=422)
    a("PUT", "/patient", {"age": 3, "user_id": b.id}, expect=422)


def test_ai_context_has_only_own_medicines(world):
    a, _b, _ = world
    a("POST", "/medicines", {**MED, "name": "OwnMed"}, 201)
    meds, focus, history, _ = chat_service.begin(a.id, "tell me about SecretMed", None, None)
    context = chat_service.build_context(meds, focus, None, [])
    assert "OwnMed" in context and "Secret" not in context and focus == [] and history == []


@pytest.mark.parametrize("sql", [
    "INSERT INTO schedules (user_id, medicine_id, time_of_day) VALUES (1, :med, '08:00')",
    "INSERT INTO dose_events (user_id, medicine_id, due_at) VALUES (1, :med, now())",
    "INSERT INTO notices (user_id, medicine_id, kind, title, text) VALUES (1, :med, 'x', 'x', 'x')",
    "INSERT INTO chat_messages (user_id, conversation_id, role, text) VALUES (1, :chat, 'user', 'x')",
    "INSERT INTO reminders (user_id, dose_event_id, channel, idempotency_key, send_after) VALUES (1, :event, 'email', 'z', now())",
    "UPDATE medicines SET user_id = 1 WHERE id = :med",
])
def test_database_rejects_cross_user_rows(world, sql):
    with pytest.raises(IntegrityError), db.session() as s:
        s.execute(text(sql), {k: v for k, v in world[2].items() if f":{k}" in sql})


def test_clinician_sees_only_consenting_patients(world, signup):
    a, b, i = world
    doc = signup("doc@example.com", role="clinician")
    other = signup("other@example.com", role="clinician")
    assert [p["id"] for p in doc("GET", "/clinic/patients")] == [b.id]
    assert doc("GET", f"/clinic/patients/{b.id}")["profile"]["conditions"] == "SecretCondition"
    doc("GET", f"/clinic/patients/{b.id}/doses")
    doc("GET", f"/clinic/patients/{a.id}", expect=404)
    doc("GET", f"/clinic/patients/{a.id}/doses", expect=404)
    doc("GET", f"/medicines/{i['med']}", expect=404)                    # reading only, through the clinic view only
    assert other("GET", "/clinic/patients") == []
    other("GET", f"/clinic/patients/{b.id}", expect=404)
    a("GET", "/clinic/patients", expect=403)                            # a patient is not a clinician
    b("DELETE", f"/care-links/{i['link']}")
    doc("GET", f"/clinic/patients/{b.id}", expect=404)                  # revoked at once
    doc("POST", "/catalog/sync", expect=403)
