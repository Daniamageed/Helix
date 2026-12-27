"""mailer.py - transactional email through a persistent queue (sent by worker.py)."""

import hashlib
import hmac
import html
import re
import smtplib
import ssl
from email.message import EmailMessage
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
    "changed": {
        "en": ("Your Healix password was changed", "Your password was changed and all other sessions were signed out.\n\nIf this was not you, reset it now: {link}"),
        "ar": ("تم تغيير كلمة مرور Healix", "تم تغيير كلمة المرور وتسجيل الخروج من كل الجلسات الأخرى.\n\nإذا لم تكن أنت، فأعد تعيينها الآن: {link}"),
    },
}


def queue(s, recipient, kind, language, link):
    subject, body = TEXT[kind][language if language in ("en", "ar") else "en"]
    s.add(EmailJob(recipient=recipient, subject=subject, body=body.format(link=link)))


def _html(body):
    text = re.sub(r"(https?://[^\s<]+)", r'<a href="\1">\1</a>', html.escape(body)).replace("\n", "<br>")
    return f'<div dir="auto" style="font:16px/1.6 sans-serif">{text}</div>'


def gmail_script_key():
    """Proves to the script that Healix is asking. Made from JWT_SECRET, which it does not reveal."""
    return hmac.new(get_settings().jwt_secret.encode(), b"gmail-script", hashlib.sha256).hexdigest()


def send_now(recipient, subject, body):
    """Raises OSError (requests errors are OSErrors too) or smtplib.SMTPException when sending fails."""
    cfg = get_settings()
    if cfg.email_backend == "brevo":
        requests.post("https://api.brevo.com/v3/smtp/email", timeout=15, headers={"api-key": cfg.brevo_key}, json={
            "sender": {"name": "Healix", "email": cfg.email_from}, "to": [{"email": recipient}],
            "subject": subject, "textContent": body, "htmlContent": _html(body)}).raise_for_status()
        return
    if cfg.email_backend == "mailjet":
        # Tracking stays off: it would route the private sign-in links through Mailjet's own redirect
        requests.post("https://api.mailjet.com/v3.1/send", timeout=15, auth=(cfg.mailjet_key, cfg.mailjet_secret), json={
            "Messages": [{"From": {"Name": "Healix", "Email": cfg.email_from}, "To": [{"Email": recipient}],
                          "Subject": subject, "TextPart": body, "HTMLPart": _html(body),
                          "TrackClicks": "disabled", "TrackOpens": "disabled"}]}).raise_for_status()
        return
    if cfg.email_backend == "gmail_script":
        # tools/gmail_sender.gs. Google answers 200 even when the script refuses, so read its reply.
        r = requests.post(cfg.gmail_script_url, timeout=30, json={
            "secret": gmail_script_key(), "to": recipient, "subject": subject, "text": body, "html": _html(body)})
        r.raise_for_status()
        try:
            sent = r.json().get("ok") is True
        except (ValueError, AttributeError):
            sent = False
        if not sent:
            raise OSError("The Gmail script did not send the message")
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, cfg.email_from or "healix@localhost", recipient
    msg.set_content(body, charset="utf-8")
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
