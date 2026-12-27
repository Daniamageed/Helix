"""mailer.py - transactional email through a persistent queue (sent by worker.py)."""

import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from uuid import uuid4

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


def send_now(recipient, subject, body):
    """Raises OSError / smtplib.SMTPException when sending fails."""
    cfg = get_settings()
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
