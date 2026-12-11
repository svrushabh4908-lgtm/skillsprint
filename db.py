"""Database connection helpers."""
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import config
from exceptions import DuplicateError, ValidationError

logger = logging.getLogger(__name__)


def get_connection(db_path=None) -> sqlite3.Connection:
    """Open a connection with foreign keys enforced and dict-like rows."""
    path = str(db_path or config.DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection, schema_path: Path = None) -> None:
    """Create all tables and the view (safe to run many times)."""
    path = schema_path or config.SCHEMA_PATH
    conn.executescript(Path(path).read_text())
    conn.commit()
    logger.info("Schema ready from %s", Path(path).name)


@contextmanager
def transaction(conn: sqlite3.Connection):
    """Commit if the block succeeds, roll back if anything fails.

    sqlite3.IntegrityError is turned into our own exceptions so the
    menu can print a clear message.
    """
    try:
        yield conn
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        logger.warning("Rolled back: %s", exc)
        if "UNIQUE" in str(exc):
            raise DuplicateError(f"Duplicate value: {exc}") from exc
        raise ValidationError(f"Database rule broken: {exc}") from exc
    except Exception:
        conn.rollback()
        logger.exception("Rolled back because of an error")
        raise
