"""whatsapp.py - official WhatsApp Cloud API (Meta Graph API). No unofficial libraries.

Reminders are business-initiated, so they must use an approved template; free text is rejected outside the
24-hour customer window. An accepted request only means Meta took the message: the real delivery state
arrives later through the signed webhook.

Two official partners can carry the messages instead. ElevenLabs sends the same templates to every number. The free
test key of 360dialog sends plain text to one phone. Neither reports back to us, so the state stays at "sent".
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
TEST_URL = "https://waba-sandbox.360dialog.io/v1"
PARTNER_URL = "https://api.elevenlabs.io/v1/convai"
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


def network_failure(e):
    """Never reached the service -> safe to retry. Otherwise it may have been accepted -> never resend blindly."""
    if isinstance(e, requests.exceptions.ConnectTimeout):
        return Result("retry", code="connect_timeout")
    never_sent = "NewConnectionError" in repr(e) or "NameResolutionError" in repr(e)
    return Result("retry" if never_sent else "unknown", code=type(e).__name__)


def _send(to, content, callback=None):
    cfg = get_settings()
    if not cfg.whatsapp_route:
        return Result("failed", code="whatsapp_not_configured")
    if cfg.whatsapp_route == "elevenlabs":
        return _send_partner(cfg, to, content["template"])
    body = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, **content}
    if cfg.whatsapp_route == "test":
        return _send_test(cfg, body)
    if callback:
        body["biz_opaque_callback_data"] = callback
    return _post(f"{cfg.wa_base_url}/{cfg.wa_version}/{cfg.wa_phone_id}/messages",
                 {"Authorization": f"Bearer {cfg.wa_token}"}, body)


def _send_partner(cfg, to, template):
    parts = [{**c, "index": int(c["index"])} if "index" in c else c for c in template["components"]]
    return _post(f"{PARTNER_URL}/whatsapp/outbound-message", {"xi-api-key": cfg.eleven_key}, {
        "whatsapp_phone_number_id": cfg.eleven_phone_id, "whatsapp_user_id": to.lstrip("+"), "agent_id": cfg.eleven_agent_id,
        "template_name": template["name"], "template_language_code": template["language"]["code"], "template_params": parts})


def _send_test(cfg, body):
    """Every request may count towards the 25, so none is made that cannot succeed."""
    to = body["to"]
    if cfg.wa_test_number and to != normalize_number(cfg.wa_test_number):
        return Result("failed", code="test_number_only")
    # A number that does not match the key is refused (403) and nothing is sent. Their guide does not say whether
    # it is written with a plus, so the second form is tried only after such a refusal.
    for body["to"] in (to.lstrip("+"), to):
        result = _post(f"{TEST_URL}/messages", {"D360-API-KEY": cfg.wa_test_key}, body)
        status = (result.response or {}).get("http")
        if status != 403:
            break
    if status == 429:                       # used up for good, so waiting does not help
        return Result("failed", code="test_limit_reached", response=result.response)
    return result


def _post(url, headers, body):
    try:
        r = _http.post(url, json=body, headers=headers, timeout=(5, 20))
    except requests.exceptions.RequestException as e:
        return network_failure(e)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.ok:
        try:
            message = data["messages"][0] if "messages" in data else {"id": data["conversation_id"]}       # ElevenLabs
            return Result("accepted", message["id"], response={"http": r.status_code,
                          "message_status": message.get("message_status")})
        except (KeyError, IndexError, TypeError):
            return Result("unknown", code="unexpected_response", response={"http": r.status_code})
    error = (data.get("error") or data.get("detail")) if isinstance(data, dict) else None       # Meta or ElevenLabs
    error = error if isinstance(error, dict) else {}
    code = error.get("status") or error.get("code")
    info = {"http": r.status_code, "code": code, "type": error.get("type"),
            "trace": error.get("fbtrace_id") or error.get("request_id"), "title": str(error.get("message") or "")[:200]}
    if r.status_code == 504 and code not in RETRYABLE:      # nobody answered in time: it may have been sent
        return Result("unknown", code="http_504", response=info)
    retry = code in RETRYABLE or r.status_code == 429 or (r.status_code >= 500 and not isinstance(code, int))
    return Result("retry" if retry else "failed", code=str(code or f"http_{r.status_code}"), response=info)


def _template(name, language, components):
    cfg = get_settings()
    return {"type": "template", "template": {
        "name": name, "language": {"code": cfg.wa_lang_ar if language == "ar" else cfg.wa_lang_en},
        "components": components}}


def _text(body):
    return {"type": "text", "text": {"body": body}}


def send_reminder(to, language, medicine, time_text, reminder_id):
    """Template body: {{1}} = medicine, {{2}} = scheduled time."""
    medicine, time_text = _clean(medicine, 200), _clean(time_text, 40)
    if get_settings().whatsapp_route == "test":
        return _send(to, _text(
            f"حان وقت تناول {medicine}.\nالموعد: {time_text}\nيرجى اتباع تعليمات طبيبك." if language == "ar" else
            f"It's time to take your {medicine}. Scheduled time: {time_text}. Please follow your prescribed instructions."))
    params = [{"type": "text", "text": medicine}, {"type": "text", "text": time_text}]
    return _send(to, _template(get_settings().wa_reminder_template, language, [{"type": "body", "parameters": params}]),
                 callback=f"reminder:{reminder_id}")


def send_code(to, language, code):
    """Authentication template with a copy-code button."""
    if get_settings().whatsapp_route == "test":
        return _send(to, _text(f"رمز التحقق من Healix هو {code}\nصالح لمدة 10 دقائق. لا تشاركه مع أحد." if language == "ar"
                               else f"{code} is your Healix verification code. It works for 10 minutes. Do not share it."))
    param = [{"type": "text", "text": code}]
    return _send(to, _template(get_settings().wa_otp_template, language, [
        {"type": "body", "parameters": param},
        {"type": "button", "sub_type": "url", "index": "0", "parameters": param}]))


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
    account = get_settings().wa_business_id
    for entry in payload.get("entry") or []:
        if account and entry.get("id") != account:
            continue
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if (value.get("metadata") or {}).get("phone_number_id") != get_settings().wa_phone_id:
                continue
            for item in value.get("statuses") or []:
                _apply_status(s, item)
            for item in value.get("messages") or []:
                _apply_message(s, item)


# ---------------------------------------------------------------- setup check:   python whatsapp.py

def check_setup():
    """Reads the setup back and sends no message. Returns [(ok, text)]; never contains a secret."""
    cfg = get_settings()
    if cfg.wa_token or not (cfg.eleven_key or cfg.wa_test_key):
        return _check_meta(cfg)
    return [*(_check_partner(cfg) if cfg.eleven_key else []), *(_check_test_key(cfg) if cfg.wa_test_key else [])]


def _check_test_key(cfg):
    try:
        status = _http.get(f"{TEST_URL}/configs/webhook", headers={"D360-API-KEY": cfg.wa_test_key}, timeout=(5, 20)).status_code
    except requests.exceptions.RequestException as e:
        status = type(e).__name__
    return [(status == 200, "The 360dialog test key works" if status == 200 else f"The test key was refused: {status}"),
            (True, f"D360_SANDBOX_NUMBER is {'set' if cfg.wa_test_number else 'not set (a public site needs it)'}")]


def _check_partner(cfg):
    def read(path):
        try:
            r = _http.get(f"{PARTNER_URL}/{path}", headers={"xi-api-key": cfg.eleven_key}, timeout=(5, 20))
            data = r.json()
        except (requests.exceptions.RequestException, ValueError) as e:
            return None, type(e).__name__
        if r.ok and isinstance(data, dict):
            return data, None
        detail = data.get("detail") if isinstance(data, dict) else None
        return None, str(detail.get("message") if isinstance(detail, dict) else r.status_code)[:200]

    found, problem = read("whatsapp-accounts")
    if found is None:
        return [(False, f"ElevenLabs refused: {problem}")]
    out, numbers = [(True, "The ElevenLabs key works")], found.get("items") or []
    used = next((n for n in numbers if n.get("phone_number_id") == cfg.eleven_phone_id), None)
    if used:
        out.append((not used.get("is_token_expired"), f"Sending number: {used.get('phone_number')}"
                    + (" - its connection has expired, import the account again" if used.get("is_token_expired") else "")))
    else:
        out += [(False, f"To send from {n.get('phone_number')}, set ELEVENLABS_WHATSAPP_PHONE_NUMBER_ID={n.get('phone_number_id')}")
                for n in numbers] or [(False, "No WhatsApp number is connected in ElevenLabs yet (Channels, WhatsApp, Import account)")]
    if not cfg.eleven_agent_id:
        return [*out, (False, "ELEVENLABS_AGENT_ID is missing")]
    agent, problem = read(f"agents/{cfg.eleven_agent_id}")
    if agent is None:
        return [*out, (False, f"The agent could not be read: {problem}")]
    private = ((agent.get("platform_settings") or {}).get("privacy") or {}).get("zero_retention_mode") is True
    return [*out, (private, "Zero Retention Mode is on: replies reach no AI and medicine names are not kept" if private else
                   "Turn on Zero Retention Mode for this agent. Without it an AI answers patients and their medicines are kept")]


def _check_meta(cfg):
    needed = {"WHATSAPP_ACCESS_TOKEN": cfg.wa_token, "WHATSAPP_PHONE_NUMBER_ID": cfg.wa_phone_id,
              "WHATSAPP_BUSINESS_ACCOUNT_ID": cfg.wa_business_id, "WHATSAPP_APP_SECRET": cfg.wa_app_secret,
              "WHATSAPP_VERIFY_TOKEN": cfg.wa_verify_token}
    out = [(bool(value), f"{name} is {'set' if value else 'missing'}") for name, value in needed.items()]
    if not (cfg.wa_token and cfg.wa_phone_id and cfg.wa_business_id):
        return out

    def read(path, **params):
        try:
            r = _http.get(f"{cfg.wa_base_url}/{cfg.wa_version}/{path}", params=params, timeout=(5, 20),
                          headers={"Authorization": f"Bearer {cfg.wa_token}"})
            data = r.json()
        except (requests.exceptions.RequestException, ValueError) as e:
            return None, type(e).__name__
        if r.ok and isinstance(data, dict):
            return data, None
        error = data.get("error") if isinstance(data, dict) else None
        return None, f"Meta error {error.get('code') if isinstance(error, dict) else r.status_code}"

    phone, problem = read(cfg.wa_phone_id, fields="display_phone_number,verified_name")
    out.append((phone is not None, f"Sending number: {phone.get('display_phone_number')} ({phone.get('verified_name')})"
                if phone else f"Sending number could not be read: {problem}"))
    apps, problem = read(f"{cfg.wa_business_id}/subscribed_apps")
    out.append((bool(apps and apps.get("data")), "The app receives webhooks for this account" if apps and apps.get("data")
                else f"The app is not subscribed to this account's webhooks{': ' + problem if problem else ''}"))
    found, problem = read(f"{cfg.wa_business_id}/message_templates", fields="name,language,status,components", limit=200)
    if found is None:
        return [*out, (False, f"Templates could not be read: {problem}")]
    templates = {(t.get("name"), t.get("language")): t for t in found.get("data") or []}
    for name in (cfg.wa_reminder_template, cfg.wa_otp_template):
        for language in dict.fromkeys((cfg.wa_lang_en, cfg.wa_lang_ar)):
            template = templates.get((name, language))
            status = template.get("status") if template else "not found"
            out.append((status == "APPROVED", f"Template {name} ({language}): {status}"))
            if template and name == cfg.wa_reminder_template:
                body = next((c.get("text") or "" for c in template.get("components") or [] if c.get("type") == "BODY"), "")
                if set(re.findall(r"{{(.+?)}}", body)) != {"1", "2"}:
                    out.append((False, f"Template {name} ({language}) must use exactly {{{{1}}}} (medicine) and {{{{2}}}} (time)"))
    return out


if __name__ == "__main__":
    results = check_setup()
    for ok, line in results:
        print("OK  " if ok else "FIX ", line)
    raise SystemExit(0 if all(ok for ok, _ in results) else 1)
