"""test_chat.py - اختبار الشات بوت بدون إنترنت (Gemini مُحاكى، وقاعدة مؤقتة).

شغليه بـ:  python test_chat.py
"""

import os
import tempfile

tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp.name}"
os.environ["GEMINI_API_KEY"] = "test-key"

import ai_service  # noqa: E402
import chat_service  # noqa: E402
import database as db  # noqa: E402


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._d, self.text = status, data or {}, ""

    def json(self):
        return self._d


sent = []
mode = {"fail": False}


def fake_post(url, headers=None, json=None, timeout=None):
    sent.append(json)
    if mode["fail"]:
        return Resp(status=503)
    return Resp(data={"candidates": [{"content": {"parts": [{"text": "هذا الدواء لتخفيف الألم والحرارة."}]}}]})


chat_service.requests.post = fake_post

try:
    db.init_db()
    db.save_patient_profile(age=30, sex="F", weight_kg=60, conditions="سكري",
                            allergies="Penicillin", other_meds="", ai_consent=True)
    m1 = db.add_medicine("Paracetamol", "500mg", ["08:00", "20:00"], 20)
    db.save_review(m1, "تسكين الألم", "يخفف الألم والحرارة", [], "بعد الأكل", "info")
    db.add_medicine("Metformin", "850mg", ["09:00"], 30)

    # --- جواب عادي من الـ AI
    r = chat_service.answer("شنو هذا الدواء؟", [], medicine_id=m1)
    assert r["source"] == "ai" and "الألم" in r["reply"]
    body = sent[-1]
    ctx = body["systemInstruction"]["parts"][0]["text"]
    assert "Paracetamol" in ctx and "Metformin" in ctx          # أدوية المريض بالسياق
    assert "asking about: Paracetamol" in ctx                    # الدواء المختار
    assert "سكري" not in ctx and "Penicillin" not in ctx         # ما تنرسل المعلومات الصحية
    assert body["contents"][-1]["parts"][0]["text"] == "شنو هذا الدواء؟"

    # --- السجل: الأدوار تتحول، وأول رسالة لازم user، ويتقص
    hist = [{"role": "assistant", "text": "أهلاً"}] + [
        {"role": "user" if i % 2 == 0 else "assistant", "text": f"رسالة {i}"} for i in range(10)
    ]
    chat_service.answer("وهذا؟", hist)
    contents = sent[-1]["contents"]
    assert contents[0]["role"] == "user" and contents[-1]["parts"][0]["text"] == "وهذا؟"
    assert all(c["role"] in ("user", "model") for c in contents)
    assert len(contents) <= chat_service.MAX_HISTORY + 1

    # --- الرسالة الطويلة تتقص
    chat_service.answer("ا" * 2000)
    assert len(sent[-1]["contents"][-1]["parts"][0]["text"]) == chat_service.MAX_MESSAGE_CHARS

    # --- الـ AI وقع: يرجع الشرح المخزن
    mode["fail"] = True
    r = chat_service.answer("شنو Paracetamol؟")
    assert r["source"] == "offline" and "تسكين الألم" in r["reply"]
    r = chat_service.answer("شنو هذا؟", medicine_id=m1)
    assert r["source"] == "offline" and "Paracetamol" in r["reply"]

    # --- الـ AI وقع ودواء بلا شرح: رسالة مفهومة بدون خطأ
    r = chat_service.answer("شنو هذا؟", medicine_id=2)
    assert r["source"] == "offline" and "الصيدلاني" in r["reply"]

    # --- بدون مفتاح: نفس الشي (offline)
    mode["fail"] = False
    del os.environ["GEMINI_API_KEY"]
    assert chat_service.answer("شنو Paracetamol؟")["source"] == "offline"
    os.environ["GEMINI_API_KEY"] = "test-key"

    # --- رسالة فاضية
    try:
        chat_service.answer("   ")
        raise SystemExit("المفروض ValueError")
    except ValueError:
        pass

    # --- عبر الـ API
    import api  # noqa: E402  (يحتاج fastapi: pip install -r requirements.txt)
    out = api.chat(api.ChatIn(message="شنو الدواء؟", medicine_id=m1,
                              history=[api.ChatTurn(role="user", text="هلا")]))
    assert out["source"] == "ai" and out["disclaimer"]
    try:
        api.chat(api.ChatIn(message=""))
        raise SystemExit("المفروض 422")
    except api.HTTPException as e:
        assert e.status_code == 422

    print("✅ كل اختبارات الشات بوت نجحت")
finally:
    os.unlink(tmp.name)
