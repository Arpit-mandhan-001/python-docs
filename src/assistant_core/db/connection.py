import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


def get_db_path(data_dir: Path) -> Path:
    # Keep the SQLite database inside the user-configurable data directory
    return Path(data_dir) / "assistant.db"


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Allow FastAPI threadpool workers to reuse the connection safely with WAL mode
    conn = sqlite3.connect(str(db_path), timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # Enable WAL mode for crash safety and foreign keys for relational integrity
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    # Commit atomically on success or roll back everything on any failure
    try:
        conn.execute("BEGIN;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
