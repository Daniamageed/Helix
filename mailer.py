"""mailer.py - transactional email through a persistent queue (sent by worker.py)."""

import hashlib
import hmac
import html
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from uuid import uuid4

import requests

from config import get_settings
from models import EmailJob

TEXT = {
    "verify": {
        "en": ("Verify your Healix email", "Welcome to Healix.\n\nOpen this link to verify your email address:\n{link}\n\nThe link works for 24 hours. If you did not create an account, ignore this email."),
        "ar": ("تأكيد بريدك في Healix", "أهلًا بك في Healix.\n\nافتح هذا الرابط لتأكيد بريدك الإلكتروني:\n{link}\n\nالرابط صالح لمدة 24 ساعة. إذا لم تنشئ حسابًا، فتجاهل هذه الرسالة."),
    },
    "exists": {
        "en": ("You already have a Healix account", "Someone tried to create a Healix account with this email, but you already have one.\n\nSign in: {link}\n\nIf this was not you, no action is needed."),
        "ar": ("لديك حساب في Healix", "حاول شخص إنشاء حساب بهذا البريد، لكن لديك حساب مسبقًا.\n\nتسجيل الدخول: {link}\n\nإذا لم تكن أنت، فلا حاجة لأي إجراء."),
    },
    "reset": {
        "en": ("Reset your Healix password", "Open this link to choose a new password:\n{link}\n\nThe link works once, for 30 minutes. If you did not ask for this, ignore this email."),
        "ar": ("إعادة تعيين كلمة مرور Healix", "افتح هذا الرابط لاختيار كلمة مرور جديدة:\n{link}\n\nالرابط صالح لمرة واحدة ولمدة 30 دقيقة. إذا لم تطلب ذلك، فتجاهل هذه الرسالة."),
    },
    "test": {
        "en": ("Healix test message", "Email reminders work. At the time of each dose you will get a message like this one, with the medicine and its amount.\n\nOpen Healix:\n{link}"),
        "ar": ("رسالة تجريبية من Healix", "تذكيرات البريد تعمل. عند موعد كل جرعة ستصلك رسالة مثل هذه فيها اسم الدواء وكميته.\n\nافتح Healix:\n{link}"),
    },
    "changed": {
        "en": ("Your Healix password was changed", "Your password was changed and all other sessions were signed out.\n\nIf this was not you, reset it now: {link}"),
        "ar": ("تم تغيير كلمة مرور Healix", "تم تغيير كلمة المرور وتسجيل الخروج من كل الجلسات الأخرى.\n\nإذا لم تكن أنت، فأعد تعيينها الآن: {link}"),
    },
}


def queue(s, recipient, kind, language, link):
    subject, body = TEXT[kind][language if language in ("en", "ar") else "en"]
    s.add(EmailJob(recipient=recipient, subject=subject, body=body.format(link=link)))


_LINK = re.compile(r"(https?://[^\s<]+)")
_FOOTER = {
    "en": "Healix is a reminder service. It does not replace your doctor or pharmacist.",
    "ar": "Healix خدمة تذكير، ولا تغني عن الطبيب أو الصيدلي.",
}


def _html(subject, body):
    """The same words as the plain text. Styles are inline and nothing is loaded from the web, as mail apps require."""
    arabic = bool(re.search(r"[\u0600-\u06FF]", subject))
    parts = []
    for line in body.split("\n"):
        line = line.strip()
        if not line or line == subject:         # the subject is already the heading
            continue
        safe = html.escape(line)
        if _LINK.fullmatch(line):               # a link on its own line becomes a button, with the address below it
            parts.append(f'<p style="margin:20px 0 8px"><a href="{safe}" style="display:inline-block;padding:12px 24px;'
                         f'border-radius:8px;background:#345846;color:#ffffff;text-decoration:none;font-weight:bold">'
                         f'{"فتح الرابط" if arabic else "Open the link"}</a></p>'
                         f'<p dir="ltr" style="margin:0 0 16px;font-size:12px;word-break:break-all;color:#5b6b62">{safe}</p>')
        else:
            linked = _LINK.sub(r'<a href="\1" style="color:#345846">\1</a>', safe)
            parts.append(f'<p style="margin:0 0 12px">{linked}</p>')
    side = "right" if arabic else "left"
    return (f'<!doctype html><html lang="{"ar" if arabic else "en"}" dir="{"rtl" if arabic else "ltr"}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width"></head><body style="margin:0;background:#f5f8f5">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;'
            f'border:1px solid #dfe7e1;border-radius:12px"><tr><td align="{side}" style="padding:28px;text-align:{side};'
            'font:16px/1.7 Tahoma,Arial,sans-serif;color:#24352c">'
            '<p style="margin:0 0 16px;font-weight:bold;color:#345846">Healix</p>'
            f'<h1 style="margin:0 0 16px;font-size:21px;line-height:1.4">{html.escape(subject)}</h1>{"".join(parts)}'
            f'<p style="margin:24px 0 0;padding-top:16px;border-top:1px solid #dfe7e1;font-size:13px;color:#5b6b62">'
            f'{_FOOTER["ar" if arabic else "en"]}</p></td></tr></table></td></tr></table></body></html>')


def gmail_script_key():
    """Proves to the script that Healix is asking. Made from JWT_SECRET, which it does not reveal."""
    return hmac.new(get_settings().jwt_secret.encode(), b"gmail-script", hashlib.sha256).hexdigest()


def send_now(recipient, subject, body):
    """Raises OSError (requests errors are OSErrors too) or smtplib.SMTPException when sending fails."""
    cfg = get_settings()
    if cfg.email_backend == "brevo":
        requests.post("https://api.brevo.com/v3/smtp/email", timeout=15, headers={"api-key": cfg.brevo_key}, json={
            "sender": {"name": cfg.email_from_name, "email": cfg.email_from}, "to": [{"email": recipient}],
            "subject": subject, "textContent": body, "htmlContent": _html(subject, body)}).raise_for_status()
        return
    if cfg.email_backend == "mailjet":
        # Tracking stays off: it would route the private sign-in links through Mailjet's own redirect
        requests.post("https://api.mailjet.com/v3.1/send", timeout=15, auth=(cfg.mailjet_key, cfg.mailjet_secret), json={
            "Messages": [{"From": {"Name": cfg.email_from_name, "Email": cfg.email_from}, "To": [{"Email": recipient}],
                          "Subject": subject, "TextPart": body, "HTMLPart": _html(subject, body),
                          "TrackClicks": "disabled", "TrackOpens": "disabled"}]}).raise_for_status()
        return
    if cfg.email_backend == "gmail_script":
        # tools/gmail_sender.gs. Google answers 200 even when the script refuses, so read its reply.
        r = requests.post(cfg.gmail_script_url, timeout=30, json={
            "secret": gmail_script_key(), "to": recipient, "subject": subject, "text": body, "html": _html(subject, body)})
        r.raise_for_status()
        try:
            sent = r.json().get("ok") is True
        except (ValueError, AttributeError):
            sent = False
        if not sent:
            raise OSError("The Gmail script did not send the message")
        return
    msg = EmailMessage()
    msg["Subject"], msg["To"] = subject, recipient
    msg["From"] = formataddr((cfg.email_from_name, cfg.email_from or "healix@localhost"))
    msg.set_content(body, charset="utf-8")
    msg.add_alternative(_html(subject, body), subtype="html", charset="utf-8")
    if cfg.email_backend == "file":
        folder = Path(cfg.email_dir)
        folder.mkdir(exist_ok=True)
        (folder / f"{uuid4().hex}.txt").write_text(f"To: {recipient}\nSubject: {subject}\n\n{body}\n", encoding="utf-8")
        return
    if not (cfg.smtp_user and cfg.smtp_password):
        raise smtplib.SMTPException("SMTP is not configured")
    password = cfg.smtp_password.replace(" ", "") if "gmail" in cfg.smtp_host else cfg.smtp_password
    context = ssl.create_default_context()
    if cfg.smtp_port == 465:
        with smtplib.SMTP_SSL(cfg.smtp_host, 465, timeout=15, context=context) as smtp:
            smtp.login(cfg.smtp_user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as smtp:
            smtp.starttls(context=context)
            smtp.login(cfg.smtp_user, password)
            smtp.send_message(msg)


if __name__ == "__main__":      # the value for KEY_HASH in tools/gmail_sender.gs
    print(hashlib.sha256(gmail_script_key().encode()).hexdigest())
