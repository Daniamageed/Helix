"""Runs the whole platform against mock Gemini and WhatsApp servers, on its own database:

    python tests/stack.py --name e2e --api-port 8010

Creates database healix_<name>, starts the mock providers (api port + 1), the API and the worker. Ctrl+C stops all.
"""

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil
import psycopg

ROOT = Path(__file__).parent.parent
ADMIN_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://healix:healix_local_only@127.0.0.1:5434/healix")


def environment(name, api_port, web_port, **extra):
    mock = f"http://127.0.0.1:{api_port + 1}"
    return {**os.environ, "APP_ENV": "test", "DATABASE_URL": f"{ADMIN_URL.rsplit('/', 1)[0]}/healix_{name}",
            "JWT_SECRET": secrets.token_urlsafe(48), "FRONTEND_URL": f"http://localhost:{web_port}",
            "ALLOWED_ORIGINS": f"http://localhost:{web_port},http://127.0.0.1:{web_port}",
            "EMAIL_BACKEND": "file", "EMAIL_DIR": str(ROOT / "dev_outbox" / name),
            "GEMINI_API_KEY": "mock", "GEMINI_MODEL": "gemini-3.8-flash", "GEMINI_API_BASE_URL": mock,
            "OPENFDA_URL": f"{mock}/drug/label.json",
            "WHATSAPP_ACCESS_TOKEN": "mock", "WHATSAPP_PHONE_NUMBER_ID": "111222333",
            "WHATSAPP_APP_SECRET": "mock-app-secret", "WHATSAPP_VERIFY_TOKEN": "mock-verify", "WHATSAPP_BUSINESS_ACCOUNT_ID": "",
            "PUSH_API_BASE_URL": mock, "WHATSAPP_API_BASE_URL": mock, "MOCK_WEBHOOK_URL": f"http://127.0.0.1:{api_port}/api/webhooks/whatsapp",
            "D360_SANDBOX_KEY": "", "D360_SANDBOX_NUMBER": "",
            "ELEVENLABS_API_KEY": "", "ELEVENLABS_WHATSAPP_PHONE_NUMBER_ID": "", "ELEVENLABS_AGENT_ID": "",
            "OWNER_NOTIFY_EMAIL": "", "NTFY_TOPIC": "", "TELEGRAM_BOT_TOKEN": "", "DISABLE_IP_LIMITS": "true",
            "PYTHONUNBUFFERED": "1", **extra}


def reset(name):
    if not name.isidentifier():
        raise SystemExit("--name must be letters, digits and _")
    with psycopg.connect(ADMIN_URL, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "healix_{name}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "healix_{name}"')
    out = ROOT / "dev_outbox" / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)


def wait_for(url, seconds=30):
    for _ in range(seconds * 5):
        try:
            return urllib.request.urlopen(url, timeout=2).read()  # nosec B310 - fixed local http address
        except OSError:
            time.sleep(0.2)
    raise SystemExit(f"{url} did not start")


def start(name, api_port, web_port, api_workers=1, workers=1, **extra):
    """Returns the running processes: [mock, api, worker...]"""
    reset(name)
    env = environment(name, api_port, web_port, **extra)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    uvicorn = [sys.executable, "-m", "uvicorn", "--log-level", "warning", "--host", "127.0.0.1"]
    procs = [subprocess.Popen([*uvicorn, "--port", str(api_port + 1), "tests.mock_providers:app"], cwd=ROOT, env=env),
             subprocess.Popen([*uvicorn, "--port", str(api_port), "--workers", str(api_workers), os.environ.get("STACK_APP", "api:app")], cwd=ROOT, env=env)]
    procs += [subprocess.Popen([sys.executable, "worker.py"], cwd=ROOT, env=env) for _ in range(workers)]
    wait_for(f"http://127.0.0.1:{api_port + 1}/_calls")
    wait_for(f"http://127.0.0.1:{api_port}/api/health")
    return procs


def stop(procs):
    """Children first: on Windows they outlive their parent."""
    found = []
    for p in reversed(procs):
        try:
            root = psutil.Process(p.pid)
            found += [*root.children(recursive=True), root]
        except psutil.NoSuchProcess:
            pass
    for p in found:
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(found, 15)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--name", default="e2e")
    a.add_argument("--api-port", type=int, default=8010)
    a.add_argument("--web-port", type=int, default=3010)
    args = a.parse_args()
    running = start(args.name, args.api_port, args.web_port)
    print(f"ready: API http://127.0.0.1:{args.api_port}, mock providers on {args.api_port + 1}", flush=True)
    try:
        while all(p.poll() is None for p in running):
            time.sleep(0.5)
        raise SystemExit("a process stopped")
    except KeyboardInterrupt:
        pass
    finally:
        stop(running)
