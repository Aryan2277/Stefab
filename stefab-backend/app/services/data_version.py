"""Single-row data version used to namespace caches and detect stale output."""

from loguru import logger
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.cache_service import invalidate_all_cache


def get_data_version(db: Session) -> int:
    """Read the current data version from the database."""
    value = db.execute(text("SELECT version FROM data_version WHERE id = 1")).scalar()
    return int(value) if value is not None else 1


def bump_data_version(db: Session) -> int:
    """Increment the counter inside the caller's transaction.

    The caller MUST commit the surrounding transaction. Because the update and
    the data write share one transaction, other workers see either both or
    neither, never a new cache version with old data.
    """
    db.execute(
        text(
            "INSERT INTO data_version (id, version) VALUES (1, 1) "
            "ON CONFLICT (id) DO NOTHING"
        )
    )
    value = db.execute(
        text(
            "UPDATE data_version "
            "SET version = version + 1, updated_at = now() "
            "WHERE id = 1 RETURNING version"
        )
    ).scalar()
    if value is None:
        raise RuntimeError("data_version row is missing")
    return int(value)


def invalidate_data_cache() -> int:
    """Delete cached payloads after a data change has been committed."""
    deleted = invalidate_all_cache()
    logger.info(f"Cache invalidated after data change ({deleted} Redis keys removed).")
    return deleted
