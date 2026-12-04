"""chat_service.py - شات بوت يشرح الدواء للمريض بكلام بسيط (Gemini)

الفكرة: المريض نسى شنو هذا الدواء أو لشنو، يسأل الشات بوت، والشات بوت يجاوب بجملتين
أو ثلاث بعربي بسيط، من أدوية المريض المسجلة بالتطبيق.

الخصوصية:
  - نرسل لـ Gemini أسماء الأدوية وجرعاتها وشرحها المخزن فقط.
  - ما نرسل اسم المريض ولا معلوماته الصحية (العمر، الأمراض، الحساسية).

الأمان:
  - ما يشخّص وما يغيّر جرعة. أي سؤال عن (أضاعف الجرعة؟ أوقف الدواء؟) يوجّه للطبيب/الصيدلاني.
  - إذا الـ AI وقع، يرجع الشرح المخزن بالقاعدة (من فحص الدواء السابق) بدون إنترنت.
"""

import os

import requests

import ai_service
import database as db

MAX_MESSAGE_CHARS = 500
MAX_HISTORY = 6          # آخر 6 رسائل فقط (تكفي للسياق وتوفر التوكنز)
TIMEOUT = 30

DISCLAIMER = "هذي معلومات عامة، وإذا عندك شك اسألي الطبيب أو الصيدلاني."

SYSTEM_PROMPT = """You are a friendly assistant inside a pill-reminder app.
A patient may have forgotten what one of their medicines is for. Help them remember.

How to answer:
- Write in very simple Arabic (easy Iraqi-friendly Modern Standard Arabic, no medical jargon).
- At most 2 or 3 short sentences. Say what the medicine is for, then one very short tip if useful
  (for example: with food, or with water). No lists, no markdown, no headings.
- Use ONLY the medicines listed under "Patient medicines" when the patient asks "what is my medicine".
  If they ask about a medicine that is not in the list, you may still give a short general
  explanation, and say it is not in their list.
- Never diagnose. Never tell the patient to start, stop, skip, double, or change a dose or timing.
  If they ask about any of that, or about side effects that worry them, tell them kindly to ask
  their doctor or pharmacist.
- If they describe a serious symptom (trouble breathing, swelling of face or lips, chest pain,
  fainting, an overdose), tell them to go to emergency care or call emergency services now.
- If the question is not about medicines, say politely that you can only help with their medicines.
- If you are not sure what a medicine is, say you are not sure and suggest the pharmacist. Do not guess."""


class ChatError(Exception):
    pass


# ------------------------------------------------------------ السياق

def _medicine_context(medicine_id=None):
    """أدوية المريض + الشرح المخزن لكل دواء. medicine_id = الدواء اللي ضغط عليه المريض (اختياري)."""
    meds = db.list_medicines()
    lines = []
    for m in meds:
        review = db.get_review(m["id"]) or {}
        line = f"- {m['name']} ({m['dose']}), times: {m['times']}"
        if review.get("usage_text"):
            line += f" | known use: {review['usage_text'][:200]}"
        if review.get("benefits"):
            line += f" | benefit: {review['benefits'][:150]}"
        lines.append(line)
    focus = ""
    if medicine_id is not None:
        med = db.get_medicine(medicine_id)
        if med:
            focus = f"\nThe patient is asking about: {med['name']}"
    return meds, "Patient medicines:\n" + ("\n".join(lines) if lines else "(none added yet)") + focus


def _clean_history(history):
    """يقبل فقط user/model بنص قصير، ويقص لآخر MAX_HISTORY رسائل."""
    clean = []
    for h in history or []:
        role = "model" if h.get("role") in ("assistant", "model") else "user"
        text = str(h.get("text") or "").strip()[:MAX_MESSAGE_CHARS]
        if text:
            clean.append({"role": role, "parts": [{"text": text}]})
    clean = clean[-MAX_HISTORY:]
    while clean and clean[0]["role"] != "user":   # Gemini يتطلب أول رسالة من المستخدم
        clean.pop(0)
    return clean


# ------------------------------------------------------------ Gemini

def _call_gemini(context, history, message):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ChatError("المتغير GEMINI_API_KEY غير موجود")
    model = os.environ.get("GEMINI_MODEL", ai_service.DEFAULT_MODEL)
    contents = _clean_history(history) + [{"role": "user", "parts": [{"text": message}]}]
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT + "\n\n" + context}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 300},
    }
    try:
        r = requests.post(
            ai_service.GEMINI_URL.format(model=model),
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json=body,
            timeout=TIMEOUT,
        )
    except requests.RequestException as e:
        raise ChatError(f"تعذر الاتصال بـ Gemini: {e}")
    if r.status_code != 200:
        raise ChatError(f"Gemini رجع خطأ {r.status_code}")
    try:
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError, ValueError):
        raise ChatError("رد Gemini بصيغة غير متوقعة")
    if not text:
        raise ChatError("رد فاضي")
    return text


# ------------------------------------------------------------ بدون AI

def _find_medicine(meds, message, medicine_id=None):
    if medicine_id is not None:
        for m in meds:
            if m["id"] == medicine_id:
                return m
    low = message.lower()
    for m in meds:
        if m["name"].lower() in low:
            return m
    return None


def _offline_reply(meds, message, medicine_id=None):
    """إذا الـ AI وقع: نرجع الشرح المخزن بالقاعدة (إن وجد)."""
    med = _find_medicine(meds, message, medicine_id)
    if med:
        review = db.get_review(med["id"]) or {}
        parts = [review.get("usage_text"), review.get("benefits")]
        info = " ".join(p.strip() for p in parts if p and p.strip())
        if info and not info.isascii():     # الشرح المخزن عربي من فحص سابق بالـ AI
            return f"{med['name']}: {info}"
    return "ما كدرت أجاوب هسة (تأكدي من الإنترنت). تكدرين تسألين الصيدلاني عن دواءج."


# ------------------------------------------------------------ الواجهة العامة

def answer(message, history=None, medicine_id=None):
    """يرجع {"reply": ..., "source": "ai" | "offline"}. ما يرمي خطأ بسبب الـ AI."""
    message = (message or "").strip()[:MAX_MESSAGE_CHARS]
    if not message:
        raise ValueError("اكتبي سؤالج")

    meds, context = _medicine_context(medicine_id)
    try:
        reply = _call_gemini(context, history, message)
        return {"reply": reply, "source": "ai", "disclaimer": DISCLAIMER}
    except ChatError:
        return {"reply": _offline_reply(meds, message, medicine_id),
                "source": "offline", "disclaimer": DISCLAIMER}
