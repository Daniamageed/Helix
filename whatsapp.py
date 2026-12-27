"""whatsapp.py - official WhatsApp Cloud API (Meta Graph API). No unofficial libraries.

Reminders are business-initiated, so they must use an approved template; free text is rejected outside the
24-hour customer window. An accepted request only means Meta took the message: the real delivery state
arrives later through the signed webhook.
"""

import hashlib
import hmac
import re
from dataclasses import dataclass

import phonenumbers
import requests
from sqlalchemy import func, update

from config import get_settings
from models import NotificationPreference, Reminder

CONSENT_VERSION = "2026-12"
RETRYABLE = {1, 2, 4, 80007, 130429, 131000, 131016, 131056, 133004}
STOP_WORDS = {"stop", "unsubscribe", "cancel", "ايقاف", "إيقاف", "أيقاف", "الغاء", "إلغاء", "توقف", "قف"}
_http = requests.Session()
for _scheme in ("https://", "http://"):
    _http.mount(_scheme, requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=32))


@dataclass
class Result:
    outcome: str                    # accepted | retry | failed | unknown
    message_id: str | None = None
    code: str | None = None
    response: dict | None = None


def normalize_number(raw, region="IQ"):
    """Returns E.164 (+9647...), accepting local Iraqi numbers. Raises ValueError."""
    digits = raw.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    try:
        number = phonenumbers.parse(digits, region)
    except phonenumbers.NumberParseException:
        raise ValueError("Enter a valid phone number with its country code") from None
    if not phonenumbers.is_valid_number(number):
        raise ValueError("Enter a valid phone number with its country code")
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def _clean(value, limit):
    """Meta rejects newlines, tabs and long runs of spaces in template parameters."""
    return re.sub(r"\s+", " ", str(value)).strip()[:limit] or "-"


def _send(to, template, language, components, callback=None):
    cfg = get_settings()
    if not cfg.whatsapp_ready:
        return Result("failed", code="whatsapp_not_configured")
    body = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "template",
            "template": {"name": template, "language": {"code": language}, "components": components}}
    if callback:
        body["biz_opaque_callback_data"] = callback
    try:
        r = _http.post(f"{cfg.wa_base_url}/{cfg.wa_version}/{cfg.wa_phone_id}/messages", json=body,
                       headers={"Authorization": f"Bearer {cfg.wa_token}"}, timeout=(5, 20))
    except requests.exceptions.ConnectTimeout:
        return Result("retry", code="connect_timeout")
    except requests.exceptions.RequestException as e:
        # Never reached Meta -> safe to retry. Otherwise it may have been accepted -> never resend blindly.
        never_sent = "NewConnectionError" in repr(e) or "NameResolutionError" in repr(e)
        return Result("retry" if never_sent else "unknown", code=type(e).__name__)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.ok:
        try:
            return Result("accepted", data["messages"][0]["id"], response={"http": r.status_code,
                          "message_status": data["messages"][0].get("message_status")})
        except (KeyError, IndexError, TypeError):
            return Result("unknown", code="unexpected_response", response={"http": r.status_code})
    error = data.get("error") if isinstance(data, dict) else None
    error = error if isinstance(error, dict) else {}
    code = error.get("code")
    info = {"http": r.status_code, "code": code, "type": error.get("type"), "trace": error.get("fbtrace_id"),
            "title": str(error.get("message") or "")[:200]}
    retry = code in RETRYABLE or r.status_code == 429 or (r.status_code >= 500 and code is None)
    return Result("retry" if retry else "failed", code=str(code or f"http_{r.status_code}"), response=info)


def _lang(language):
    cfg = get_settings()
    return cfg.wa_lang_ar if language == "ar" else cfg.wa_lang_en


def send_reminder(to, language, medicine, time_text, reminder_id):
    """Template body: {{1}} = medicine, {{2}} = scheduled time."""
    params = [{"type": "text", "text": _clean(medicine, 200)}, {"type": "text", "text": _clean(time_text, 40)}]
    return _send(to, get_settings().wa_reminder_template, _lang(language),
                 [{"type": "body", "parameters": params}], callback=f"reminder:{reminder_id}")


def send_code(to, language, code):
    """Authentication template with a copy-code button."""
    param = [{"type": "text", "text": code}]
    return _send(to, get_settings().wa_otp_template, _lang(language),
                 [{"type": "body", "parameters": param},
                  {"type": "button", "sub_type": "url", "index": "0", "parameters": param}])


# ---------------------------------------------------------------- webhook

def valid_signature(raw, header):
    secret = get_settings().wa_app_secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header[7:].encode())


# A later state never goes back to an earlier one, whatever order webhooks arrive in.
_FROM = {
    "sent": ("sending", "unknown"),
    "delivered": ("sending", "unknown", "sent"),
    "read": ("sending", "unknown", "sent", "delivered"),
    "failed": ("sending", "unknown", "sent"),
}
_STAMP = {"sent": "sent_at", "delivered": "delivered_at", "read": "read_at"}


def _apply_status(s, item):
    status, wamid = item.get("status"), item.get("id")
    if status not in _FROM or not isinstance(wamid, str):
        return
    ref = str(item.get("biz_opaque_callback_data") or "")
    match = Reminder.provider_message_id == wamid
    if re.fullmatch(r"reminder:\d{1,18}", ref):
        match = match | ((Reminder.id == int(ref[9:])) & Reminder.provider_message_id.is_(None))
    values = {"status": status, "provider_message_id": wamid}
    if status in _STAMP:
        values[_STAMP[status]] = func.now()
    else:
        first = (item.get("errors") or [{}])[0]
        values["error_code"] = str(first.get("code") or "failed")[:60]
        values["provider_response"] = {"code": first.get("code"), "title": str(first.get("title") or "")[:200]}
    s.execute(update(Reminder).where(match, Reminder.channel == "whatsapp", Reminder.status.in_(_FROM[status]))
              .values(**values).execution_options(synchronize_session=False))


def _apply_message(s, item):
    text = str((item.get("text") or {}).get("body") or (item.get("button") or {}).get("text") or "")
    if text.strip().strip(".!").lower() in STOP_WORDS and str(item.get("from") or "").isdigit():
        s.execute(update(NotificationPreference)
                  .where(NotificationPreference.whatsapp_number == "+" + item["from"])
                  .values(whatsapp_enabled=False, whatsapp_consent_at=None))


def handle_webhook(s, payload):
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if (value.get("metadata") or {}).get("phone_number_id") != get_settings().wa_phone_id:
                continue
            for item in value.get("statuses") or []:
                _apply_status(s, item)
            for item in value.get("messages") or []:
                _apply_message(s, item)
