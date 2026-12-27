"""start.py - entry point on a hosting platform: updates the tables, then becomes the API or the worker.

SERVICE=api (default) or SERVICE=worker. Locally, run uvicorn and worker.py directly instead.
"""

import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import text

import catalog
import database as db


def migrate():
    """The API and the worker start together, so a database lock lets only one change the tables at a time."""
    with db.get_engine().connect() as c:
        c.execute(text("SET statement_timeout = 0"))
        c.execute(text("SET lock_timeout = 0"))
        c.execute(text("SELECT pg_advisory_lock(4351)"))
        try:
            command.upgrade(Config("alembic.ini"), "head")
        finally:
            c.execute(text("SELECT pg_advisory_unlock(4351)"))
            c.invalidate()                    # its changed timeouts must not return to the pool


def fill_catalog():
    try:
        if not catalog.count_drugs():
            print(f"Drug names downloaded: {catalog.sync_catalog()}")
    except Exception as e:  # noqa: BLE001  (suggestions only; the next start tries again)
        print(f"Drug names were not downloaded: {type(e).__name__}")


def main():
    service = os.environ.get("SERVICE", "api")
    if service not in ("api", "worker"):
        sys.exit("SERVICE must be api or worker")
    migrate()
    if service == "worker":
        fill_catalog()
        args = ["worker.py"]
    else:
        args = ["-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", os.environ.get("PORT", "8000"),
                "--no-server-header", "--no-access-log"]
    db.get_engine().dispose()
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, *args])


if __name__ == "__main__":
    main()
