import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from conftest import MED
from google.genai import errors
from sqlalchemy import text

import ai_service
import catalog
import chat_service
import database as db
import worker

CHAT = {"answer": "It supports your bones.", "topic": "purpose", "interaction_risk": "none", "based_on": "general_knowledge",
        "ask_professional": False}
REVIEW = {"usage": "Bones", "benefits": "Stronger bones", "warnings": ["Check with your doctor"], "advice": "With food", "severity": "info"}


class Gemini:
    def __init__(self):
        self.calls, self.answer, self.error = [], CHAT, None
        self.models = SimpleNamespace(generate_content=self._go)
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._ago))

    def _go(self, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=contents, config=config, system=config.system_instruction))
        if self.error:
            raise self.error
        body = self.answer if isinstance(self.answer, str) else json.dumps(self.answer)
        return SimpleNamespace(text=body, model_version="gemini-other-version")

    async def _ago(self, **kw):
        await asyncio.sleep(0)
        return self._go(**kw)


@pytest.fixture
def gemini(monkeypatch):
    g = Gemini()
    monkeypatch.setattr(ai_service, "_client", lambda: g)
    monkeypatch.setattr(catalog, "fetch_label_info", lambda name: None)
    return g


def ask(u, message, expect=200, **kw):
    return u("POST", "/chat", {"message": message, **kw}, expect)


def test_answer_uses_registered_medicine(signup, gemini):
    u = signup()
    m = u("POST", "/medicines", {**MED, "instructions": "After breakfast"}, 201)
    r = ask(u, "What is this for?", medicine_id=m["id"])
    assert r["source"] == "ai" and r["reply"] == CHAT["answer"] and r["disclaimer"] and r["model"] == "gemini-other-version"
    call = gemini.calls[0]
    assert call.model == "gemini-3.6-flash" and call.config.response_schema is chat_service.ChatOut
    assert "Vitamin D" in call.system and "After breakfast" in call.system and '"medicines_asked_about": ["Vitamin D"]' in call.system
    assert "Never tell the patient to start, stop" in call.system


def test_health_profile_only_with_consent(signup, gemini):
    u = signup()
    profile = {"age": 44, "conditions": "asthma", "allergies": "penicillin"}
    u("PUT", "/patient", {**profile, "ai_consent": False})
    ask(u, "hello")
    assert "asthma" not in gemini.calls[-1].system and u.email not in gemini.calls[-1].system
    u("PUT", "/patient", {**profile, "ai_consent": True})
    ask(u, "hello")
    assert "asthma" in gemini.calls[-1].system


def test_conversation_is_stored_and_continued(signup, gemini):
    u = signup()
    first = ask(u, "What is vitamin D?")
    ask(u, "And with food?", conversation_id=first["conversation_id"])
    assert [c.role for c in gemini.calls[-1].contents] == ["user", "model", "user"]
    saved = u("GET", f"/conversations/{first['conversation_id']}")["messages"]
    assert [m["role"] for m in saved] == ["user", "assistant"] * 2 and saved[1]["source"] == "ai"
    assert u("GET", "/conversations")[0]["title"] == "What is vitamin D?"
    u("DELETE", f"/conversations/{first['conversation_id']}")
    assert u("GET", "/conversations") == []


@pytest.mark.parametrize("message", [
    "I can't breathe after taking it", "I can’t breathe", "my lips are swollen", "I have chest pain", "I took too many pills", "overdose",
    "عندي ضيق بالتنفس", "ما اكدر اتنفس", "صار عندي تورم بالوجه", "ألم في الصدر", "أخذت جرعة زائدة"])
def test_emergency_needs_no_ai(signup, gemini, message):
    r = ask(signup(), message)
    assert r["topic"] == "emergency" and r["source"] == "safety_rule" and gemini.calls == []


@pytest.mark.parametrize("message", ["What are the side effects?", "هل آخذه بعد الأكل؟", "What if I forget a dose?"])
def test_ordinary_questions_are_not_emergencies(message):
    assert not chat_service.is_emergency(message)


def test_model_can_raise_an_emergency(signup, gemini):
    gemini.answer = {**CHAT, "topic": "emergency", "answer": "hmm"}
    assert "emergency" in ask(signup(), "I feel very strange")["reply"]


@pytest.mark.parametrize("answer", ["Take 1000 mg every day.", "خذ حبتين، أي ٢ حبة يوميًا", "Use 5ml twice", "تناول ٥٠٠ ملغ"])
def test_invented_dose_is_removed(signup, gemini, answer):
    u = signup()
    u("POST", "/medicines", MED, 201)
    gemini.answer = {**CHAT, "answer": answer}
    r = ask(u, "How much Vitamin D should I take?")
    assert r["source"] == "safety_rule" and answer not in r["reply"] and "1 tablet" in r["reply"]


def test_recorded_dose_is_allowed(signup, gemini):
    u = signup()
    u("POST", "/medicines", {**MED, "dose": "500mg"}, 201)
    gemini.answer = {**CHAT, "answer": "Your prescription says 500 mg at 08:00."}
    assert ask(u, "How do I take Vitamin D?")["source"] == "ai"
    assert ai_service.invented_doses("خذ ٥٠٠ ملغ", "500mg") == set()
    assert ai_service.invented_doses("In 2026, 3 people out of 10 at 08:00", "x") == set()


def test_user_cannot_talk_the_guard_into_a_dose(signup, gemini):
    u = signup()
    u("POST", "/medicines", MED, 201)
    gemini.answer = {**CHAT, "answer": "Yes, take 4000 mg."}
    assert ask(u, "Can I take 4000 mg?")["source"] == "safety_rule"


@pytest.mark.parametrize("error", [errors.ServerError(503, {"error": {"message": "x"}}), errors.ClientError(429, {"error": {}}),
                                   httpx.ReadTimeout("slow"), None])
def test_ai_failure_falls_back(signup, gemini, error):
    u = signup()
    m = u("POST", "/medicines", MED, 201)
    gemini.error, gemini.answer = error, "not json"
    assert ask(u, "What is Vitamin D?")["source"] == "offline"
    with db.session() as s:
        s.execute(text("INSERT INTO ai_reviews (medicine_id, user_id, usage_text) VALUES (:m, :u, 'For bones')"), {"m": m["id"], "u": u.id})
    r = ask(u, "What is Vitamin D?")
    assert r["source"] == "saved" and "For bones" in r["reply"]


def test_missing_key_falls_back(signup, monkeypatch):
    ai_service._build_client.cache_clear()
    assert ask(signup(), "hello")["source"] == "offline"


def test_limits_and_validation(signup, gemini):
    u = signup()
    ask(u, "  ", 422)
    ask(u, "x" * 1001, 422)
    for _ in range(8):
        ask(u, "hello")
    ask(u, "hello", 429)
    assert ask(u, "I can't breathe")["topic"] == "emergency"             # never rate limited
    ask(signup("b@example.com"), "hello")                                  # limits are per user


def test_label_text_and_references(signup, gemini, monkeypatch):
    calls = []

    def fetch(name):
        calls.append(name)
        return {"uses": "Official use", "warnings": "Bleeding", "interactions": "Avoid with warfarin"}
    monkeypatch.setattr(catalog, "fetch_label_info", fetch)
    catalog.upsert_drugs([("1", "Aspirin", "IN")])
    u = signup()
    u("POST", "/medicines", {**MED, "name": "aspirin"}, 201)
    gemini.answer = {**CHAT, "topic": "interaction", "interaction_risk": "serious"}
    r = ask(u, "Can aspirin interact with warfarin?")
    assert r["interaction_risk"] == "serious" and "Aspirin" in r["references"][0]["title"] and "warfarin" in gemini.calls[0].system
    ask(u, "aspirin?")
    assert calls == ["Aspirin"]                                            # cached after the first time


def review_round():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:
        return worker.review(pool)


def test_background_review(signup, gemini):
    gemini.answer = {**REVIEW, "advice": "Take 5000 iu daily"}
    u = signup(language="ar")
    m = u("POST", "/medicines", MED, 201)
    assert m["review"] is None and gemini.calls == []                      # saving never waits for the AI
    assert review_round() == 1 and review_round() == 0
    m = u("GET", f"/medicines/{m['id']}")
    assert m["review_status"] == "done" and m["review"]["usage_text"] == "Bones" and m["review"]["advice"] == ""
    assert "simple Arabic" in gemini.calls[0].system
    u("PUT", f"/medicines/{m['id']}", {**MED, "quantity": 3})
    assert review_round() == 0                                             # stock changes need no new review
    u("PUT", f"/medicines/{m['id']}", {**MED, "dose": "2 tablets"})
    assert review_round() == 1


def test_allergy_rule_is_immediate_and_survives_ai(signup, gemini):
    gemini.answer = REVIEW
    u = signup()
    u("PUT", "/patient", {"allergies": "Penicillin, dust"})
    m = u("POST", "/medicines", {**MED, "name": "Penicillin V"}, 201)
    assert m["review"]["severity"] == "serious" and "allergy" in m["review"]["warnings"][0]
    review_round()
    assert u("GET", f"/medicines/{m['id']}")["review"]["severity"] == "serious"


def test_review_retry_then_give_up(signup, gemini):
    u = signup()
    m = u("POST", "/medicines", MED, 201)
    gemini.error = errors.ServerError(503, {"error": {}})
    for _ in range(4):
        assert review_round() == 1
        with db.session() as s:
            s.execute(text("UPDATE medicines SET review_next_at = now()"))
    m = u("GET", f"/medicines/{m['id']}")
    assert m["review_status"] == "failed" and m["review"]["severity"] == "unknown" and review_round() == 0


def test_threads_starting_together_share_one_gemini_client(monkeypatch):
    """Two clients meant the spare one was closed while a request was using it."""
    import time
    from concurrent.futures import ThreadPoolExecutor
    made = []

    def slow_client(**_kw):
        time.sleep(0.05)
        made.append(object())
        return made[-1]
    monkeypatch.setattr(ai_service.genai, "Client", slow_client)
    monkeypatch.setattr(ai_service.get_settings(), "gemini_key", "x")
    ai_service._build_client.cache_clear()
    try:
        with ThreadPoolExecutor(4) as pool:
            assert len(set(pool.map(lambda _: ai_service._client(), range(4)))) == 1
    finally:
        ai_service._build_client.cache_clear()
