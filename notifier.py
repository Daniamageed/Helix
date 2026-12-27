"""notifier.py - optional single-recipient channels from earlier versions: Telegram and ntfy.sh.

Both use one server-wide destination, so in a multi-user system they may only carry the reminders of the
account named in OWNER_NOTIFY_EMAIL. Everyone else uses WhatsApp or email.
"""

import os

import requests

from config import get_settings

TIMEOUT = 10


def owner_channels(email):
    owner = get_settings().owner_email
    if not owner or email != owner:
        return []
    found = []
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        found.append("telegram")
    if os.environ.get("NTFY_TOPIC"):
        found.append("ntfy")
    return found


def send(channel, text):
    """Raises requests.RequestException on failure."""
    if channel == "telegram":
        r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                          json={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text}, timeout=TIMEOUT)
    else:
        server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
        r = requests.post(f"{server}/{os.environ['NTFY_TOPIC']}", data=text.encode("utf-8"),
                          headers={"Priority": "high"}, timeout=TIMEOUT)
    r.raise_for_status()
