"""notifier.py - يرسل إشعارات للتلفون (اختياري): Gmail و/أو ntfy.sh و/أو Telegram

Gmail (إيميل يوصل إشعار بتطبيق Gmail بالتلفون) - بملف .env:
  GMAIL_USER=ايميلج@gmail.com
  GMAIL_APP_PASSWORD=كلمة-مرور-التطبيق (16 حرف، مو كلمة سر الحساب)
  EMAIL_TO=ايميل-المستلم@gmail.com   (اختياري، الافتراضي نفس GMAIL_USER)
  GMAIL_SMTP_PORT=465                (اختياري: غيريه لـ 587 إذا 465 ما اشتغل)

ntfy.sh (أبسط، بدون حساب ولا بوت) - بملف .env:
  NTFY_TOPIC=اسم-سري-طويل-مثل-dania-meds-7f3k9x     (أي اسم، لازم يكون صعب التخمين)
  NTFY_SERVER=https://ntfy.sh                        (اختياري)
  ثم نزلي تطبيق ntfy بالتلفون واشتركي بنفس الاسم.

Telegram (إذا مو محجوب عندج):
  TELEGRAM_BOT_TOKEN=...   TELEGRAM_CHAT_ID=...

إذا فعّلتي الاثنين يوصل على الاثنين. بدون أي واحد ما يسوي شي والتطبيق يشتغل عادي.
الإرسال بخيط خلفي حتى ما يبطّئ الـ scheduler، وأي خطأ بالإنترنت ينتجاهل.
"""

import os
import smtplib
import threading
from email.message import EmailMessage

import requests

TIMEOUT = 10


def _telegram_enabled():
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def _ntfy_enabled():
    return bool(os.environ.get("NTFY_TOPIC"))


def _gmail_enabled():
    return bool(os.environ.get("GMAIL_USER") and os.environ.get("GMAIL_APP_PASSWORD"))


def enabled():
    return _telegram_enabled() or _ntfy_enabled() or _gmail_enabled()


def _send_gmail(text):
    user = os.environ["GMAIL_USER"]
    msg = EmailMessage()
    msg["Subject"] = text.splitlines()[0][:100]
    msg["From"] = user
    msg["To"] = os.environ.get("EMAIL_TO") or user
    msg.set_content(text, charset="utf-8")
    port = int(os.environ.get("GMAIL_SMTP_PORT", "465"))
    password = os.environ["GMAIL_APP_PASSWORD"].replace(" ", "")
    if port == 465:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=TIMEOUT) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP("smtp.gmail.com", port, timeout=TIMEOUT) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)


def _post(text):
    if _gmail_enabled():
        try:
            _send_gmail(text)
        except (OSError, smtplib.SMTPException, ValueError) as e:
            print("notifier (gmail) error:", type(e).__name__)   # بدون كلمة المرور بالرسالة
    if _ntfy_enabled():
        server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
        try:
            requests.post(
                f"{server}/{os.environ['NTFY_TOPIC']}",
                data=text.encode("utf-8"),
                headers={"Priority": "high"},
                timeout=TIMEOUT,
            )
        except requests.RequestException as e:
            print("notifier (ntfy) error:", type(e).__name__)
    if _telegram_enabled():
        try:
            requests.post(
                f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                json={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text},
                timeout=TIMEOUT,
            )
        except requests.RequestException as e:
            print("notifier (telegram) error:", type(e).__name__)   # بدون الـ token بالرسالة


def send(text):
    """يرسل نص للتلفون. يرجع False إذا ما كو أي خدمة مفعّلة."""
    if not enabled():
        return False
    threading.Thread(target=_post, args=(text,), daemon=True).start()
    return True
