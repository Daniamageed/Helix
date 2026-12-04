"""ai_service.py - فحص الدواء بالـ AI (Google Gemini، المفتاح المجاني)

الفكرة: الفحص يصير لحظة إدخال الدواء ويتخزن بالقاعدة (جدول ai_reviews)،
فوقت التنبيه نقرأ الشرح من القاعدة بدون إنترنت وبدون تأخير.

الإعداد:
  export GEMINI_API_KEY="المفتاح"            (من aistudio.google.com)
  export GEMINI_MODEL="gemini-2.5-flash-lite" (اختياري، غيّريه إذا تغيّرت النماذج المجانية)

الخصوصية:
  - ما ننرسل اسم المريض أبداً (أصلاً ما نخزنه).
  - معلومات المريض الصحية تنرسل فقط إذا وافق (ai_consent). بدون موافقة نرسل اسم الدواء فقط.

الأمان:
  - الـ AI يعطي معلومات عامة وتنبيهات، ما يشخّص وما يغيّر جرعة.
  - فحص حساسية بسيط بالقواعد (بدون AI) يشتغل دائماً حتى لو الـ AI وقع.
"""

import json
import os
import re

import requests

import catalog
import database as db

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-2.5-flash-lite"
TIMEOUT = 45

SEVERITY_ORDER = {"info": 0, "unknown": 1, "caution": 2, "serious": 3}

DISCLAIMER = "هذي معلومات عامة وما تغني عن استشارة الطبيب أو الصيدلاني."

SYSTEM_PROMPT = """You are a medication information assistant inside a pill-reminder device.
Rules:
- Give general educational information only. Never diagnose, and never tell the patient to
  start, stop, skip, or change a dose of any medicine.
- If the patient's age, weight, conditions, allergies, or other medicines suggest a possible
  problem (allergy, condition conflict, drug-drug interaction, unusual age group), say so in
  "warnings" and raise "severity".
- If you do not recognize the medicine, do not guess: leave "usage" empty, add a warning that
  the medicine could not be identified, and set severity to "caution".
- Write all text values in simple Arabic that a non-expert can understand. Be brief.
- Reply with ONLY a JSON object, no markdown, in exactly this shape:
{"usage": "what it is used for", "benefits": "short benefit for the patient",
 "warnings": ["..."], "advice": "one short practical tip",
 "severity": "info" | "caution" | "serious"}
Severity: "info" = nothing notable, "caution" = needs attention, "serious" = possible real
risk for this patient, they should check with a doctor/pharmacist before taking it."""


class AIError(Exception):
    pass


# ------------------------------------------------------------ فحص بالقواعد (بدون AI)

def _split_items(text):
    return [t.strip().lower() for t in re.split(r"[,\n;،]", text or "") if len(t.strip()) >= 3]


def rule_checks(med, profile):
    """فحوصات بسيطة ما تعتمد على الـ AI: تطابق الاسم مع الحساسية المسجلة."""
    warnings = []
    if not profile:
        return warnings
    name = med["name"].lower()
    for allergy in _split_items(profile.get("allergies")):
        if allergy in name or name in allergy:
            warnings.append(
                f"⚠️ مسجّل عندك حساسية من «{allergy}» وهذا الدواء ({med['name']}) قد يكون مرتبط بيها. "
                "لا تاخذينه قبل ما تسألين الطبيب أو الصيدلاني."
            )
    return warnings


# ------------------------------------------------------------ الـ AI

def build_prompt(med, profile, other_meds, label_text):
    """يبني الطلب. profile=None يعني ما كو موافقة، فنرسل اسم الدواء فقط."""
    data = {"medicine": med["name"], "dose": med["dose"], "times_per_day": len(med["times"].split(","))}
    if profile:
        data["patient"] = {
            "age": profile.get("age"),
            "sex": profile.get("sex"),
            "weight_kg": profile.get("weight_kg"),
            "conditions": profile.get("conditions"),
            "allergies": profile.get("allergies"),
            "other_medicines_declared": profile.get("other_meds"),
            "other_medicines_in_this_app": other_meds,
        }
    else:
        data["patient"] = "not provided"
    prompt = "Review this medicine for the patient.\n" + json.dumps(data, ensure_ascii=False)
    if label_text:
        prompt += "\n\nOfficial label excerpt (openFDA), use it as a reference:\n" + label_text[:1500]
    return prompt


def call_gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AIError("المتغير GEMINI_API_KEY غير موجود")
    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }
    try:
        r = requests.post(
            GEMINI_URL.format(model=model),
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json=body,
            timeout=TIMEOUT,
        )
    except requests.RequestException as e:
        raise AIError(f"تعذر الاتصال بـ Gemini: {e}")
    if r.status_code != 200:
        raise AIError(f"Gemini رجع خطأ {r.status_code}: {r.text[:200]}")
    try:
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError):
        raise AIError("رد Gemini بصيغة غير متوقعة")


def parse_review(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except ValueError:
        raise AIError("الـ AI ما رجّع JSON صالح")
    if not isinstance(data, dict):
        raise AIError("الـ AI رجّع صيغة غير متوقعة")
    warnings = data.get("warnings") or []
    if isinstance(warnings, str):
        warnings = [warnings]
    severity = str(data.get("severity", "caution")).lower()
    if severity not in ("info", "caution", "serious"):
        severity = "caution"
    return {
        "usage": str(data.get("usage") or ""),
        "benefits": str(data.get("benefits") or ""),
        "warnings": [str(w) for w in warnings],
        "advice": str(data.get("advice") or ""),
        "severity": severity,
    }


def _worst(a, b):
    return a if SEVERITY_ORDER[a] >= SEVERITY_ORDER[b] else b


def review_medicine(medicine_id):
    """يفحص الدواء، يخزن النتيجة بالقاعدة، ويرجعها. ما يرمي خطأ: إذا الـ AI وقع يرجع تقييم 'unknown'."""
    med = db.get_medicine(medicine_id)
    if med is None:
        raise ValueError("الدواء مو موجود")

    profile = db.get_patient_profile()
    consented = bool(profile and profile.get("ai_consent"))
    other_meds = [m["name"] for m in db.list_medicines() if m["id"] != medicine_id]

    warnings = rule_checks(med, profile)          # تشتغل دائماً
    severity = "serious" if warnings else "info"

    # معلومات رسمية من openFDA إذا متوفرة (تساعد الـ AI يكون دقيق)
    label_text = ""
    try:
        info = catalog.get_drug_info(med["name"])
        if info:
            label_text = (info.get("uses") or "") + "\n" + (info.get("warnings") or "")
    except Exception:
        pass

    usage = benefits = advice = ""
    try:
        prompt = build_prompt(med, profile if consented else None, other_meds, label_text)
        ai = parse_review(call_gemini(prompt))
        usage, benefits, advice = ai["usage"], ai["benefits"], ai["advice"]
        warnings += ai["warnings"]
        severity = _worst(severity, ai["severity"])
        if not consented:
            warnings.append("ما تم فحص الدواء حسب حالتك الصحية لأنك ما وافقتي على مشاركة معلوماتك.")
    except AIError as e:
        severity = _worst(severity, "unknown")
        warnings.append("ما قدرنا نفحص الدواء بالـ AI هسة (تأكدي من الإنترنت والمفتاح).")
        if label_text:
            usage = label_text.strip()[:300]   # من openFDA بالإنجليزي، أفضل من لا شي
        advice = f"[{e}]"[:200]

    warnings.append(DISCLAIMER)
    db.save_review(medicine_id, usage, benefits, warnings, advice, severity)
    return db.get_review(medicine_id)
