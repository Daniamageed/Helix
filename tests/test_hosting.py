"""What changes when the site is hosted: the proxy in front, and email over HTTPS."""

import pytest
import requests

import mailer
from config import ConfigError, Settings, get_settings

SECRET = "s" * 40


def test_only_the_proxy_is_answered_and_only_its_visitor_address_counts(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "proxy_secret", SECRET)
    monkeypatch.setattr(get_settings(), "disable_ip_limits", False)

    def forgot(ip, **headers):
        return client.post("/api/auth/forgot-password", json={"email": "x@example.com"},
                           headers={"x-forwarded-for": ip, **headers}).status_code
    assert forgot("1.1.1.1") == 403 and forgot("1.1.1.1", **{"x-healix-proxy": "wrong"}) == 403
    assert client.get("/api/health").status_code == 200
    via = {"x-healix-proxy": SECRET}
    codes = [forgot("9.9.9.9, 10.0.0.1", **via) for _ in range(11)]
    assert codes == [202] * 10 + [429]                              # one visitor reaches the limit
    assert forgot("8.8.8.8", **via) == 202                          # others are not affected


def test_without_a_proxy_a_claimed_address_is_ignored(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "disable_ip_limits", False)
    codes = [client.post("/api/auth/forgot-password", json={"email": "x@example.com"},
                         headers={"x-forwarded-for": f"1.1.1.{i}"}).status_code for i in range(11)]
    assert codes[-1] == 429


def test_brevo_email(monkeypatch):
    cfg, calls = get_settings(), []
    for k, v in {"email_backend": "brevo", "brevo_key": "key", "email_from": "care@example.com"}.items():
        monkeypatch.setattr(cfg, k, v)

    def post(url, **kw):
        calls.append((url, kw))
        r = requests.Response()
        r.status_code = 201 if len(calls) == 1 else 401
        return r
    monkeypatch.setattr(requests, "post", post)
    mailer.send_now("a@example.com", "Hi", "Open <b>\nhttps://healix.test/x#token=a&b=1")
    url, kw = calls[0]
    assert url == "https://api.brevo.com/v3/smtp/email" and kw["headers"] == {"api-key": "key"}
    assert kw["json"]["to"] == [{"email": "a@example.com"}] and kw["json"]["sender"]["email"] == "care@example.com"
    assert "&lt;b&gt;<br>" in kw["json"]["htmlContent"]
    assert 'href="https://healix.test/x#token=a&amp;b=1"' in kw["json"]["htmlContent"]
    with pytest.raises(OSError):                                     # what the worker catches to try again
        mailer.send_now("a@example.com", "Hi", "x")


def test_mailjet_email(monkeypatch):
    cfg, calls = get_settings(), []
    for k, v in {"email_backend": "mailjet", "mailjet_key": "key", "mailjet_secret": "secret",
                 "email_from": "care@example.com"}.items():
        monkeypatch.setattr(cfg, k, v)

    def post(url, **kw):
        calls.append((url, kw))
        r = requests.Response()
        r.status_code = 200 if len(calls) == 1 else 401
        return r
    monkeypatch.setattr(requests, "post", post)
    mailer.send_now("a@example.com", "Hi", "https://healix.test/x#token=a")
    url, kw = calls[0]
    assert url == "https://api.mailjet.com/v3.1/send" and kw["auth"] == ("key", "secret")
    message, = kw["json"]["Messages"]
    assert message["To"] == [{"Email": "a@example.com"}] and message["From"]["Email"] == "care@example.com"
    assert message["Subject"] == "Hi" and message["TextPart"] == "https://healix.test/x#token=a"
    assert 'href="https://healix.test/x#token=a"' in message["HTMLPart"]
    assert message["TrackClicks"] == message["TrackOpens"] == "disabled"
    with pytest.raises(OSError):
        mailer.send_now("a@example.com", "Hi", "x")


def test_gmail_script_email(monkeypatch):
    cfg, calls = get_settings(), []
    for k, v in {"email_backend": "gmail_script", "gmail_script_url": "https://script.google.com/macros/s/x/exec",
                 "gmail_script_secret": SECRET}.items():
        monkeypatch.setattr(cfg, k, v)
    answers = [b'{"ok":true}', b'{"ok":false}', b"<html>Sign in</html>", b"[]"]

    def post(url, **kw):
        calls.append((url, kw))
        r = requests.Response()
        r.status_code, r._content = 200, answers[len(calls) - 1]
        return r
    monkeypatch.setattr(requests, "post", post)
    mailer.send_now("a@example.com", "Hi", "https://healix.test/x#token=a")
    url, kw = calls[0]
    assert url == cfg.gmail_script_url and kw["json"]["secret"] == SECRET
    assert kw["json"]["to"] == "a@example.com" and kw["json"]["text"] == "https://healix.test/x#token=a"
    for _ in answers[1:]:                                            # a 200 answer is not proof that it was sent
        with pytest.raises(OSError):
            mailer.send_now("a@example.com", "Hi", "x")


def test_production_settings(monkeypatch):
    base = {"APP_ENV": "production", "FRONTEND_URL": "https://healix.test", "ALLOWED_ORIGINS": "https://healix.test",
            "WHATSAPP_API_BASE_URL": "", "DISABLE_IP_LIMITS": "", "EMAIL_BACKEND": "brevo", "BREVO_API_KEY": "k",
            "EMAIL_FROM": "care@example.com", "PROXY_SECRET": SECRET}
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    assert Settings().production
    for k, v in {"EMAIL_BACKEND": "file", "BREVO_API_KEY": "", "PROXY_SECRET": "short"}.items():
        with monkeypatch.context() as m:
            m.setenv(k, v)
            with pytest.raises(ConfigError):
                Settings()
    monkeypatch.setenv("EMAIL_BACKEND", "mailjet")
    monkeypatch.setenv("MAILJET_API_KEY", "k")
    monkeypatch.setenv("MAILJET_SECRET_KEY", "")
    with pytest.raises(ConfigError):
        Settings()
    monkeypatch.setenv("MAILJET_SECRET_KEY", "s")
    assert Settings().email_backend == "mailjet"
    monkeypatch.setenv("EMAIL_BACKEND", "gmail_script")
    monkeypatch.setenv("GMAIL_SCRIPT_SECRET", SECRET)
    monkeypatch.setenv("GMAIL_SCRIPT_URL", "https://script.google.com.evil.example/x")
    with pytest.raises(ConfigError):
        Settings()
    monkeypatch.setenv("GMAIL_SCRIPT_URL", "https://script.google.com/macros/s/x/exec")
    assert Settings().email_backend == "gmail_script"
