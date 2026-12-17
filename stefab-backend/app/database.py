"""SQLAlchemy engine, sessions, startup retry and PostgreSQL advisory locks."""

import time
from contextlib import contextmanager
from typing import Dict, Generator, Iterator, Optional

from loguru import logger
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

Base = declarative_base()


def build_database_url(raw_url: Optional[str] = None, sslmode: Optional[str] = None) -> URL:
    """Build a SQLAlchemy URL without baking in provider-specific options.

    - DATABASE_URL is authoritative. If it already contains ``sslmode`` (as Neon
      URLs do), that value is kept.
    - DB_SSLMODE is applied only when explicitly set and not already present.
    """
    url = make_url(raw_url or settings.DATABASE_URL)
    effective_sslmode = settings.DB_SSLMODE if sslmode is None else sslmode

    if effective_sslmode and url.get_backend_name().startswith("postgresql"):
        query = dict(url.query)
        query.setdefault("sslmode", effective_sslmode)
        url = url.set(query=query)
    return url


def _connect_args(url: URL) -> Dict:
    if not url.get_backend_name().startswith("postgresql"):
        return {}
    args = {
        "connect_timeout": settings.DB_CONNECT_TIMEOUT_SECONDS,
        "application_name": settings.DB_APPLICATION_NAME,
    }
    if settings.DB_STATEMENT_TIMEOUT_MS > 0:
        args["options"] = f"-c statement_timeout={settings.DB_STATEMENT_TIMEOUT_MS}"
    return args


def create_database_engine(url: URL, *, pool: bool = True):
    kwargs = {"echo": settings.SQL_ECHO, "future": True}
    if url.get_backend_name().startswith("postgresql"):
        kwargs.update(
            pool_pre_ping=True,
            pool_recycle=settings.DB_POOL_RECYCLE_SECONDS,
            connect_args=_connect_args(url),
        )
        if pool:
            kwargs.update(
                pool_size=settings.DB_POOL_SIZE,
                max_overflow=settings.DB_MAX_OVERFLOW,
                pool_timeout=settings.DB_POOL_TIMEOUT_SECONDS,
            )
    return create_engine(url, **kwargs)


_runtime_url = build_database_url()
engine = create_database_engine(_runtime_url)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator:
    """
    FastAPI dependency yielding a database session and closing it on completion.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def database_host() -> str:
    """Host portion of the runtime URL, without credentials."""
    try:
        url = make_url(settings.DATABASE_URL)
        return f"{url.host or 'unknown'}:{url.port or 5432}/{url.database or ''}"
    except Exception:
        return "unknown"


def check_db_connection() -> bool:
    """
    Health check helper to verify database connectivity.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def wait_for_database(
    max_wait_seconds: Optional[int] = None,
    interval_seconds: Optional[float] = None,
) -> bool:
    """Wait for PostgreSQL to accept connections during application startup.

    Returns True when the database answered. Raises RuntimeError when the
    configured window (60 seconds by default) elapses without a connection.
    """
    max_wait = settings.DB_STARTUP_MAX_WAIT_SECONDS if max_wait_seconds is None else max_wait_seconds
    interval = (
        settings.DB_STARTUP_RETRY_INTERVAL_SECONDS
        if interval_seconds is None
        else interval_seconds
    )
    deadline = time.monotonic() + max_wait
    attempt = 0
    last_error: Optional[Exception] = None

    while True:
        attempt += 1
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            if attempt > 1:
                logger.info(f"Database became available after {attempt} attempts.")
            return True
        except Exception as exc:  # pragma: no cover - depends on live DB
            last_error = exc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(
                    f"Database did not become available within {max_wait}s: {last_error}"
                ) from last_error
            logger.warning(
                f"Database not ready (attempt {attempt}, {remaining:.0f}s left): "
                f"{type(exc).__name__}: {exc}"
            )
            time.sleep(min(interval, remaining))


def database_role_info() -> Dict[str, object]:
    """Return the connected role and whether it has superuser rights."""
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT current_user AS role, "
                    "COALESCE((SELECT rolsuper FROM pg_roles WHERE rolname = current_user), false) AS is_superuser"
                )
            ).mappings().first()
            return dict(row) if row else {}
    except Exception:
        return {}


def verify_runtime_role() -> None:
    """Warn (or fail in strict production mode) if the app uses a superuser."""
    info = database_role_info()
    if not info:
        return
    role = info.get("role")
    is_superuser = bool(info.get("is_superuser"))
    if is_superuser:
        message = (
            f"Application is connected as PostgreSQL superuser '{role}'. "
            "Use the non-superuser role 'stefab_app' for runtime connections."
        )
        if settings.APP_ENV.lower() == "production" and settings.DB_REQUIRE_NON_SUPERUSER:
            raise RuntimeError(message)
        logger.warning(message)
    else:
        logger.info(f"Application database role: {role} (non-superuser).")


# ---------------------------------------------------------------------------
# PostgreSQL advisory locks (multi-worker forecast safety)
# ---------------------------------------------------------------------------

FORECAST_LOCK_NAMESPACE = 0x464F5245  # "FORE"


@contextmanager
def advisory_lock(lock_key: int, timeout_seconds: float) -> Iterator[bool]:
    """Try to acquire a session-level PostgreSQL advisory lock.

    A dedicated connection owns the lock so the request/worker session can
    commit freely. The lock is always released explicitly; if the process dies
    PostgreSQL releases it when the connection drops.
    """
    connection = engine.connect()
    acquired = False
    deadline = time.monotonic() + timeout_seconds
    try:
        while True:
            acquired = bool(
                connection.execute(
                    text("SELECT pg_try_advisory_lock(:lock_key)"),
                    {"lock_key": lock_key},
                ).scalar()
            )
            if acquired:
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(0.2)
        yield acquired
    finally:
        if acquired:
            try:
                connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_key)"),
                    {"lock_key": lock_key},
                )
                connection.commit()
            except Exception as exc:  # pragma: no cover - connection failure
                logger.warning(f"Failed to release advisory lock {lock_key}: {exc}")
                connection.rollback()
        connection.close()


def forecast_lock_key(machine_id: int) -> int:
    """Stable 64-bit advisory lock key for one machine's forecast."""
    return (FORECAST_LOCK_NAMESPACE << 32) | (int(machine_id) & 0xFFFFFFFF)
