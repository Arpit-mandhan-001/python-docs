import sqlite3
from typing import Callable

from assistant_core.db.connection import transaction
from assistant_core.terms import utc_now_iso


def _up_001(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'todo',
            priority INTEGER NOT NULL DEFAULT 2,
            due_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY,
            project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            start_utc TEXT NOT NULL,
            end_utc TEXT NOT NULL,
            timezone TEXT NOT NULL DEFAULT 'UTC',
            recurrence_rule TEXT,
            exceptions_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS notes (
            id TEXT PRIMARY KEY,
            project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            tags_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            model TEXT,
            tokens_in INTEGER NOT NULL DEFAULT 0,
            tokens_out INTEGER NOT NULL DEFAULT 0,
            cost REAL NOT NULL DEFAULT 0.0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS workflows (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            definition_json TEXT NOT NULL DEFAULT '{}',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS memory (
            id TEXT PRIMARY KEY,
            fact TEXT NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'manual',
            source_id TEXT,
            confidence REAL NOT NULL DEFAULT 1.0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            file_path TEXT NOT NULL,
            workspace_root TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            indexed_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT
        );

        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            job_type TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            priority INTEGER NOT NULL DEFAULT 5,
            status TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            run_after TEXT NOT NULL,
            missed_policy TEXT NOT NULL DEFAULT 'run_late',
            last_error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS idempotency_keys (
            key TEXT PRIMARY KEY,
            operation TEXT NOT NULL,
            result_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS record_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            action TEXT NOT NULL,
            snapshot_json TEXT NOT NULL,
            changed_by TEXT NOT NULL DEFAULT 'system',
            changed_at TEXT NOT NULL,
            prev_hash TEXT NOT NULL DEFAULT '',
            record_hash TEXT NOT NULL DEFAULT ''
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
            entity_type UNINDEXED,
            entity_id UNINDEXED,
            title,
            body
        );

        CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
        CREATE INDEX IF NOT EXISTS idx_notes_project ON notes(project_id);
        CREATE INDEX IF NOT EXISTS idx_events_project ON events(project_id);
        CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
        CREATE INDEX IF NOT EXISTS idx_history_entity ON record_history(entity_type, entity_id);
        """
    )


def _down_001(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS search_index;
        DROP TABLE IF EXISTS record_history;
        DROP TABLE IF EXISTS idempotency_keys;
        DROP TABLE IF EXISTS jobs;
        DROP TABLE IF EXISTS documents;
        DROP TABLE IF EXISTS memory;
        DROP TABLE IF EXISTS workflows;
        DROP TABLE IF EXISTS messages;
        DROP TABLE IF EXISTS conversations;
        DROP TABLE IF EXISTS notes;
        DROP TABLE IF EXISTS events;
        DROP TABLE IF EXISTS tasks;
        DROP TABLE IF EXISTS projects;
        """
    )


def _up_002(conn: sqlite3.Connection) -> None:
    # Add word_count to notes and backfill existing rows safely
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(notes);").fetchall()}
    if "word_count" not in cols:
        conn.execute("ALTER TABLE notes ADD COLUMN word_count INTEGER NOT NULL DEFAULT 0;")
    rows = conn.execute("SELECT id, body FROM notes;").fetchall()
    for row in rows:
        count = len(str(row["body"]).split())
        conn.execute("UPDATE notes SET word_count = ? WHERE id = ?;", (count, row["id"]))


def _down_002(conn: sqlite3.Connection) -> None:
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(notes);").fetchall()}
    if "word_count" in cols:
        conn.execute("ALTER TABLE notes DROP COLUMN word_count;")


def _up_003(conn: sqlite3.Connection) -> None:
    # Align tasks, notes, events, and documents with seed-data fields
    task_cols = {row["name"] for row in conn.execute("PRAGMA table_info(tasks);").fetchall()}
    if "tags_json" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN tags_json TEXT NOT NULL DEFAULT '[]';")
    if "recurrence" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN recurrence TEXT;")
    if "owner" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN owner TEXT NOT NULL DEFAULT '';")
    if "source" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN source TEXT NOT NULL DEFAULT 'manual';")
    if "external_id" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN external_id TEXT;")

    note_cols = {row["name"] for row in conn.execute("PRAGMA table_info(notes);").fetchall()}
    if "owner" not in note_cols:
        conn.execute("ALTER TABLE notes ADD COLUMN owner TEXT NOT NULL DEFAULT '';")

    event_cols = {row["name"] for row in conn.execute("PRAGMA table_info(events);").fetchall()}
    if "all_day" not in event_cols:
        conn.execute("ALTER TABLE events ADD COLUMN all_day INTEGER NOT NULL DEFAULT 0;")
    if "source" not in event_cols:
        conn.execute("ALTER TABLE events ADD COLUMN source TEXT NOT NULL DEFAULT 'manual';")
    if "external_id" not in event_cols:
        conn.execute("ALTER TABLE events ADD COLUMN external_id TEXT;")

    doc_cols = {row["name"] for row in conn.execute("PRAGMA table_info(documents);").fetchall()}
    if "sensitivity" not in doc_cols:
        conn.execute("ALTER TABLE documents ADD COLUMN sensitivity TEXT NOT NULL DEFAULT 'internal';")


def _down_003(conn: sqlite3.Connection) -> None:
    for table, drop_cols in (
        ("tasks", ("tags_json", "recurrence", "owner", "source", "external_id")),
        ("notes", ("owner",)),
        ("events", ("all_day", "source", "external_id")),
        ("documents", ("sensitivity",)),
    ):
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table});").fetchall()}
        for col in drop_cols:
            if col in existing:
                conn.execute(f"ALTER TABLE {table} DROP COLUMN {col};")


MIGRATIONS: list[tuple[int, str, Callable[[sqlite3.Connection], None], Callable[[sqlite3.Connection], None]]] = [
    (1, "initial_schema", _up_001, _down_001),
    (2, "add_notes_word_count", _up_002, _down_002),
    (3, "add_seed_alignment_fields", _up_003, _down_003),
]


def get_current_version(conn: sqlite3.Connection) -> int:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations';"
    ).fetchone()
    if not exists:
        return 0
    row = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations;").fetchone()
    return int(row["v"])


def upgrade(conn: sqlite3.Connection, target_version: int | None = None) -> list[int]:
    current = get_current_version(conn)
    applied: list[int] = []
    for version, name, up_fn, _ in MIGRATIONS:
        if version <= current:
            continue
        if target_version is not None and version > target_version:
            break
        with transaction(conn):
            up_fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?);",
                (version, name, utc_now_iso()),
            )
        applied.append(version)
    return applied


def downgrade(conn: sqlite3.Connection, target_version: int = 0) -> list[int]:
    current = get_current_version(conn)
    reverted: list[int] = []
    for version, _, _, down_fn in reversed(MIGRATIONS):
        if version > current or version <= target_version:
            continue
        with transaction(conn):
            down_fn(conn)
            if version == 1:
                conn.execute("DROP TABLE IF EXISTS schema_migrations;")
            else:
                conn.execute("DELETE FROM schema_migrations WHERE version = ?;", (version,))
        reverted.append(version)
    return reverted
