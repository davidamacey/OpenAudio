"""Engines and sessions: a bounded pool, one session per request or unit of work, and a bound on
every connect, statement and lock wait.

Three engines, because the bounds differ: API requests, workers and CLI jobs (longer), and the
direct connections that hold an advisory lock (no statement or lock timeout). The timeouts are
libpq's `connect_timeout` and PostgreSQL's `statement_timeout` and `lock_timeout`, set per
connection through `options`:
https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-PARAMKEYWORDS
https://www.postgresql.org/docs/18/runtime-config-client.html#GUC-STATEMENT-TIMEOUT
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

# Bounded pool (database.md): a request waiting longer than POOL_TIMEOUT_S gets a 503.
POOL_SIZE = 10
POOL_TIMEOUT_S = 5.0


def _pooled_engine(statement_timeout_s: int, lock_timeout_s: int) -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_size=POOL_SIZE,
        max_overflow=0,
        pool_timeout=POOL_TIMEOUT_S,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={
            "connect_timeout": settings.db_connect_timeout_s,
            "options": (
                f"-c statement_timeout={statement_timeout_s}s -c lock_timeout={lock_timeout_s}s"
            ),
        },
    )


@lru_cache
def get_engine() -> Engine:
    """The API's engine: short statement and lock timeouts."""
    settings = get_settings()
    return _pooled_engine(settings.db_statement_timeout_s, settings.db_lock_timeout_s)


@lru_cache
def get_worker_engine() -> Engine:
    """Workers and CLI jobs: the same pool bounds, longer statement and lock timeouts."""
    settings = get_settings()
    return _pooled_engine(settings.db_worker_statement_timeout_s, settings.db_worker_lock_timeout_s)


@lru_cache
def get_direct_engine() -> Engine:
    """Unpooled autocommit connections with no statement or lock timeout, for advisory locks that
    are waited for and held while other work runs. Closing one releases its lock, and no
    transaction is open on it meanwhile."""
    settings = get_settings()
    return create_engine(
        settings.database_url,
        poolclass=NullPool,
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": settings.db_connect_timeout_s},
    )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


@lru_cache
def _worker_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_worker_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, committed by the service that writes."""
    session = _session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """One unit of work for workers: commit on success, roll back on error, always close."""
    session = _worker_session_factory()()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
