"""config.py - all settings come from environment variables (.env). No secret has a usable default."""

import os
from functools import lru_cache

from env import load_env

load_env()


class ConfigError(RuntimeError):
    pass


def _bool(name, default=False):
    value = os.environ.get(name)
    return default if value is None else value.strip().lower() in ("1", "true", "yes", "on")


def _int(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number")


class Settings:
    def __init__(self):
        env = os.environ.get
        self.app_env = env("APP_ENV", "development")
        self.production = self.app_env == "production"

        url = env("DATABASE_URL", "")
        if not url:
            raise ConfigError("DATABASE_URL is not set. See .env.example (PostgreSQL is required).")
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+psycopg://" + url[len(prefix):]
        if not url.startswith("postgresql+psycopg://"):
            raise ConfigError("DATABASE_URL must be a PostgreSQL URL. Import old SQLite data with import_sqlite.py.")
        self.database_url = url
        self.db_pool_size = _int("DB_POOL_SIZE", 10)
        self.db_max_overflow = _int("DB_MAX_OVERFLOW", 10)

        self.jwt_secret = env("JWT_SECRET", "")
        if len(self.jwt_secret) < 32:
            raise ConfigError(
                "JWT_SECRET must be at least 32 characters. Create one with: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        self.access_minutes = _int("ACCESS_TOKEN_MINUTES", 15)
        self.refresh_days = _int("REFRESH_TOKEN_DAYS", 14)

        self.frontend_url = env("FRONTEND_URL", "http://localhost:3000").rstrip("/")
        self.allowed_origins = [
            o.strip().rstrip("/")
            for o in env("ALLOWED_ORIGINS", f"{self.frontend_url},http://127.0.0.1:3000").split(",")
            if o.strip()
        ]
        if self.production and ("*" in self.allowed_origins or not self.frontend_url.startswith("https://")):
            raise ConfigError("In production FRONTEND_URL must be https and ALLOWED_ORIGINS must not contain *")

        # Set when a hosting proxy (Vercel) stands in front: only requests carrying this value are answered, and
        # only then is the visitor address the proxy reports believed.
        self.proxy_secret = env("PROXY_SECRET", "")
        if self.proxy_secret and len(self.proxy_secret) < 32:
            raise ConfigError("PROXY_SECRET must be at least 32 characters")

        # Email. GMAIL_* names from earlier versions still work.
        self.smtp_host = env("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = _int("SMTP_PORT", _int("GMAIL_SMTP_PORT", 465))
        self.smtp_user = env("SMTP_USER") or env("GMAIL_USER") or ""
        self.smtp_password = (
            env("SMTP_PASSWORD") or env("GMAIL_APP_PASSWORD") or env("GMAIL_PASSWORD") or ""
        )
        self.email_from = env("EMAIL_FROM") or self.smtp_user
        self.email_from_name = " ".join(env("EMAIL_FROM_NAME", "").split()) or "Healix"
        # smtp, brevo, mailjet or gmail_script = really send (all but smtp use HTTPS, for hosts that block SMTP); file = write to dev_outbox/
        self.email_backend = env("EMAIL_BACKEND", "smtp" if self.production else "file")
        self.brevo_key = env("BREVO_API_KEY", "")
        self.mailjet_key, self.mailjet_secret = env("MAILJET_API_KEY", ""), env("MAILJET_SECRET_KEY", "")
        self.gmail_script_url = env("GMAIL_SCRIPT_URL", "")
        if self.email_backend not in ("smtp", "brevo", "mailjet", "gmail_script", "file") or (self.production and self.email_backend == "file"):
            raise ConfigError("EMAIL_BACKEND must be smtp, brevo, mailjet or gmail_script in production")
        if self.email_backend == "brevo" and not (self.brevo_key and self.email_from):
            raise ConfigError("EMAIL_BACKEND=brevo needs BREVO_API_KEY and EMAIL_FROM")
        if self.email_backend == "mailjet" and not (self.mailjet_key and self.mailjet_secret and self.email_from):
            raise ConfigError("EMAIL_BACKEND=mailjet needs MAILJET_API_KEY, MAILJET_SECRET_KEY and EMAIL_FROM")
        if self.email_backend == "gmail_script" and not self.gmail_script_url.startswith("https://script.google.com/"):
            raise ConfigError("EMAIL_BACKEND=gmail_script needs GMAIL_SCRIPT_URL")
        self.email_dir = env("EMAIL_DIR", "dev_outbox")

        self.gemini_key = env("GEMINI_API_KEY", "")
        self.gemini_model = env("GEMINI_MODEL", "gemini-3.8-flash")
        self.gemini_base_url = env("GEMINI_API_BASE_URL") or None
        self.openfda_url = env("OPENFDA_URL", "https://api.fda.gov/drug/label.json")
        self.gemini_timeout = _int("GEMINI_TIMEOUT_SECONDS", 30)
        self.gemini_max_concurrency = _int("GEMINI_MAX_CONCURRENCY", 20)
        self.ai_per_minute = _int("AI_REQUESTS_PER_MINUTE", 8)
        self.ai_per_day = _int("AI_REQUESTS_PER_DAY", 100)

        self.wa_token = env("WHATSAPP_ACCESS_TOKEN", "")
        self.wa_phone_id = env("WHATSAPP_PHONE_NUMBER_ID", "")
        self.wa_app_secret = env("WHATSAPP_APP_SECRET", "")
        self.wa_business_id = env("WHATSAPP_BUSINESS_ACCOUNT_ID", "")
        # The longer name is from earlier versions and still works.
        self.wa_verify_token = env("WHATSAPP_VERIFY_TOKEN") or env("WHATSAPP_WEBHOOK_VERIFY_TOKEN") or ""
        self.wa_version = env("WHATSAPP_API_VERSION", "v27.0")
        self.wa_base_url = env("WHATSAPP_API_BASE_URL", "https://graph.facebook.com").rstrip("/")
        self.wa_reminder_template = env("WHATSAPP_REMINDER_TEMPLATE", "medication_reminder")
        self.wa_otp_template = env("WHATSAPP_OTP_TEMPLATE", "healix_verification_code")
        self.wa_lang_en = env("WHATSAPP_TEMPLATE_LANG_EN", "en_US")
        self.wa_lang_ar = env("WHATSAPP_TEMPLATE_LANG_AR", "ar")
        # 360dialog's free test key (an official WhatsApp partner): real messages, but only to the phone that asked
        # for the key and 25 in all. Used only while the Cloud API above is not set up.
        self.wa_test_key = env("D360_SANDBOX_KEY", "")
        self.wa_test_number = env("D360_SANDBOX_NUMBER", "")
        # ElevenLabs (an official WhatsApp partner) sends the same approved templates to every number. Its own window
        # connects the WhatsApp account, so no Meta developer account is needed.
        self.eleven_key = env("ELEVENLABS_API_KEY", "")
        self.eleven_phone_id = env("ELEVENLABS_WHATSAPP_PHONE_NUMBER_ID", "")
        self.eleven_agent_id = env("ELEVENLABS_AGENT_ID", "")

        self.push_base_url = env("PUSH_API_BASE_URL", "").rstrip("/")
        # Stand-in servers for tests and load tests. Real data must only go to the real providers.
        if self.production and (self.gemini_base_url or env("WHATSAPP_API_BASE_URL") or env("OPENFDA_URL") or self.push_base_url):
            raise ConfigError("GEMINI_API_BASE_URL, WHATSAPP_API_BASE_URL, OPENFDA_URL and PUSH_API_BASE_URL are not allowed in production")

        self.grace_minutes = _int("DOSE_GRACE_MINUTES", 30)
        self.reminder_max_late_minutes = _int("REMINDER_MAX_LATE_MINUTES", 30)
        self.plan_days = _int("PLAN_DAYS", 8)
        self.reminder_threads = _int("REMINDER_THREADS", 16)

        # Telegram / ntfy are single-recipient channels, so they serve one account only.
        self.owner_email = env("OWNER_NOTIFY_EMAIL", "").strip().lower()

        self.global_per_minute = _int("API_REQUESTS_PER_MINUTE", 300)
        # Only for load tests from one machine; refused in production.
        self.disable_ip_limits = _bool("DISABLE_IP_LIMITS")
        if self.production and self.disable_ip_limits:
            raise ConfigError("DISABLE_IP_LIMITS is not allowed in production")

    @property
    def whatsapp_route(self):
        """Who carries WhatsApp messages: the first one below whose settings are complete, or None."""
        if self.wa_token and self.wa_phone_id:
            return "meta"
        if self.eleven_key and self.eleven_phone_id and self.eleven_agent_id:
            return "elevenlabs"
        if self.wa_test_key and (self.wa_test_number or not self.production):   # a public site must name the number
            return "test"
        return None


@lru_cache
def get_settings():
    return Settings()
