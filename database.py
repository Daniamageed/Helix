"""database.py - PostgreSQL engine, pooled sessions and small shared helpers.

Schema: models.py. Migrations: `alembic upgrade head`.
Rule used everywhere: health data is only ever queried with the authenticated user's id in the WHERE clause.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from threading import Lock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config import get_settings


def utcnow():
    return datetime.now(timezone.utc)


@lru_cache
def get_engine():
    s = get_settings()
    return create_engine(
        s.database_url, pool_size=s.db_pool_size, max_overflow=s.db_max_overflow,
        pool_timeout=10, pool_pre_ping=True, pool_recycle=1800,
        connect_args={"connect_timeout": 5,
                      "options": "-c statement_timeout=15000 -c lock_timeout=5000 -c timezone=UTC"},
    )


_setup = Lock()


@lru_cache
def _factory():
    return sessionmaker(get_engine(), expire_on_commit=False)


@contextmanager
def session():
    """One short transaction: commit on success, roll back on any error. Never hold one across a network call."""
    with _setup:            # threads starting together must share one pool
        make = _factory()
    s = make()
    try:
        yield s
        s.commit()
    except BaseException:
        s.rollback()
        raise
    finally:
        s.close()
