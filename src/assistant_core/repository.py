import hashlib
import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from assistant_core.db import connect_db, get_db_path, transaction
from assistant_core.logger import get_logger
from assistant_core.migrations import upgrade
from assistant_core.observability import get_observer
from assistant_core.terms import utc_now_iso

ENTITY_TABLES = {
    "project": "projects",
    "task": "tasks",
    "event": "events",
    "note": "notes",
    "conversation": "conversations",
    "workflow": "workflows",
    "memory": "memory",
}

SEARCHABLE_TYPES = {"note", "task", "message"}


class NotFoundError(LookupError):
    """Raised when a requested record does not exist or was deleted."""


class ConflictError(RuntimeError):
    """Raised when two writers modify the same field concurrently."""


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _compute_hash(prev_hash: str, entity_type: str, entity_id: str, version: int, action: str, snapshot_json: str) -> str:
    payload = f"{prev_hash}|{entity_type}|{entity_id}|{version}|{action}|{snapshot_json}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _sanitize_fts_query(query: str) -> str:
    # Wrap words as quoted tokens so punctuation like ? or : never breaks FTS5
    tokens = re.findall(r"\w+", query, flags=re.UNICODE)
    if not tokens:
        return ""
    return " ".join(f'"{t}"' for t in tokens)


class DataStore:
    """Simple SQLite repository hiding SQL details from the rest of the system."""

    def __init__(self, data_dir: Path, auto_migrate: bool = True) -> None:
        self.data_dir = Path(data_dir)
        self.db_path = get_db_path(self.data_dir)
        self.conn = connect_db(self.db_path)
        self.logger = get_logger("data_store", log_dir=self.data_dir / "logs")
        self.observer = get_observer(data_dir=self.data_dir)
        if auto_migrate:
            upgrade(self.conn)

    def close(self) -> None:
        self.conn.close()

    def _record_history(
        self,
        entity_type: str,
        entity_id: str,
        version: int,
        action: str,
        snapshot: dict[str, Any],
        changed_by: str = "system",
    ) -> None:
        last = self.conn.execute(
            "SELECT record_hash FROM record_history ORDER BY id DESC LIMIT 1;"
        ).fetchone()
        prev_hash = str(last["record_hash"]) if last else ""
        snapshot_json = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
        rec_hash = _compute_hash(prev_hash, entity_type, entity_id, version, action, snapshot_json)
        self.conn.execute(
            """
            INSERT INTO record_history
                (entity_type, entity_id, version, action, snapshot_json, changed_by, changed_at, prev_hash, record_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (entity_type, entity_id, version, action, snapshot_json, changed_by, utc_now_iso(), prev_hash, rec_hash),
        )

    def _sync_search(self, entity_type: str, entity_id: str, title: str, body: str, active: bool = True) -> None:
        if entity_type not in SEARCHABLE_TYPES:
            return
        self.conn.execute(
            "DELETE FROM search_index WHERE entity_type = ? AND entity_id = ?;",
            (entity_type, entity_id),
        )
        if active:
            self.conn.execute(
                "INSERT INTO search_index (entity_type, entity_id, title, body) VALUES (?, ?, ?, ?);",
                (entity_type, entity_id, title, body),
            )

    def _create_record(
        self,
        entity_type: str,
        fields: dict[str, Any],
        changed_by: str = "user",
    ) -> dict[str, Any]:
        table = ENTITY_TABLES[entity_type]
        now = utc_now_iso()
        record_id = fields.pop("id", None) or uuid.uuid4().hex[:12]
        data = {
            "id": record_id,
            **fields,
            "created_at": now,
            "updated_at": now,
            "version": 1,
            "deleted_at": None,
        }
        cols = ", ".join(data.keys())
        placeholders = ", ".join("?" for _ in data)
        with self.observer.track(f"db_create_{entity_type}", details={"id": record_id}):
            with transaction(self.conn):
                self.conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({placeholders});", tuple(data.values()))
                created = dict(self.conn.execute(f"SELECT * FROM {table} WHERE id = ?;", (record_id,)).fetchone())
                self._record_history(entity_type, record_id, 1, "create", created, changed_by=changed_by)
                if entity_type == "note":
                    self._sync_search("note", record_id, created["title"], created["body"])
                elif entity_type == "task":
                    self._sync_search("task", record_id, created["title"], created["description"])
        return created

    def get_record(self, entity_type: str, record_id: str, include_deleted: bool = False) -> dict[str, Any]:
        table = ENTITY_TABLES[entity_type]
        row = self.conn.execute(f"SELECT * FROM {table} WHERE id = ?;", (record_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"{entity_type} '{record_id}' not found.")
        record = dict(row)
        if record["deleted_at"] is not None and not include_deleted:
            raise NotFoundError(f"{entity_type} '{record_id}' was deleted.")
        return record

    def _merge_concurrent_updates(
        self,
        entity_type: str,
        record_id: str,
        expected_version: int,
        current: dict[str, Any],
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        # Compare what changed since expected_version; merge disjoint fields or raise ConflictError
        base_row = self.conn.execute(
            """
            SELECT snapshot_json FROM record_history
            WHERE entity_type = ? AND entity_id = ? AND version = ?
            ORDER BY id DESC LIMIT 1;
            """,
            (entity_type, record_id, expected_version),
        ).fetchone()
        if base_row is None:
            raise ConflictError(
                f"Version conflict on {entity_type} '{record_id}': expected v{expected_version}, found v{current['version']}."
            )
        base = json.loads(base_row["snapshot_json"])
        conflicting_fields: list[str] = []
        for key, new_val in updates.items():
            if current.get(key) != base.get(key) and current.get(key) != new_val:
                conflicting_fields.append(key)
        if conflicting_fields:
            raise ConflictError(
                f"Concurrent edit conflict on {entity_type} '{record_id}' for fields: {conflicting_fields}"
            )
        return updates

    def update_record(
        self,
        entity_type: str,
        record_id: str,
        updates: dict[str, Any],
        expected_version: int | None = None,
        changed_by: str = "user",
    ) -> dict[str, Any]:
        table = ENTITY_TABLES[entity_type]
        with self.observer.track(f"db_update_{entity_type}", details={"id": record_id}):
            with transaction(self.conn):
                current = self.get_record(entity_type, record_id)
                clean_updates = dict(updates)
                if entity_type == "note" and "body" in clean_updates and "word_count" in current:
                    clean_updates["word_count"] = len(str(clean_updates["body"]).split())

                if expected_version is not None and expected_version != current["version"]:
                    clean_updates = self._merge_concurrent_updates(
                        entity_type, record_id, expected_version, current, clean_updates
                    )

                new_version = int(current["version"]) + 1
                clean_updates["updated_at"] = utc_now_iso()
                clean_updates["version"] = new_version

                set_clause = ", ".join(f"{k} = ?" for k in clean_updates)
                values = list(clean_updates.values()) + [record_id]
                self.conn.execute(f"UPDATE {table} SET {set_clause} WHERE id = ?;", tuple(values))

                updated = dict(self.conn.execute(f"SELECT * FROM {table} WHERE id = ?;", (record_id,)).fetchone())
                self._record_history(entity_type, record_id, new_version, "update", updated, changed_by=changed_by)
                if entity_type == "note":
                    self._sync_search("note", record_id, updated["title"], updated["body"])
                elif entity_type == "task":
                    self._sync_search("task", record_id, updated["title"], updated["description"])
        return updated

    def soft_delete(self, entity_type: str, record_id: str, changed_by: str = "user") -> dict[str, Any]:
        table = ENTITY_TABLES[entity_type]
        with self.observer.track(f"db_soft_delete_{entity_type}", details={"id": record_id}):
            with transaction(self.conn):
                current = self.get_record(entity_type, record_id)
                new_version = int(current["version"]) + 1
                now = utc_now_iso()
                self.conn.execute(
                    f"UPDATE {table} SET deleted_at = ?, updated_at = ?, version = ? WHERE id = ?;",
                    (now, now, new_version, record_id),
                )
                deleted = dict(self.conn.execute(f"SELECT * FROM {table} WHERE id = ?;", (record_id,)).fetchone())
                self._record_history(entity_type, record_id, new_version, "soft_delete", deleted, changed_by=changed_by)
                self._sync_search(entity_type, record_id, "", "", active=False)
        return deleted

    def restore_deleted(self, entity_type: str, record_id: str, changed_by: str = "user") -> dict[str, Any]:
        table = ENTITY_TABLES[entity_type]
        with transaction(self.conn):
            current = self.get_record(entity_type, record_id, include_deleted=True)
            new_version = int(current["version"]) + 1
            now = utc_now_iso()
            self.conn.execute(
                f"UPDATE {table} SET deleted_at = NULL, updated_at = ?, version = ? WHERE id = ?;",
                (now, new_version, record_id),
            )
            restored = dict(self.conn.execute(f"SELECT * FROM {table} WHERE id = ?;", (record_id,)).fetchone())
            self._record_history(entity_type, record_id, new_version, "restore", restored, changed_by=changed_by)
            if entity_type == "note":
                self._sync_search("note", record_id, restored["title"], restored["body"])
            elif entity_type == "task":
                self._sync_search("task", record_id, restored["title"], restored["description"])
        return restored

    def hard_delete(self, entity_type: str, record_id: str, purge_history: bool = False) -> None:
        table = ENTITY_TABLES[entity_type]
        with self.observer.track(f"db_hard_delete_{entity_type}", details={"id": record_id, "purge_history": purge_history}):
            with transaction(self.conn):
                current = self.get_record(entity_type, record_id, include_deleted=True)
                if entity_type == "conversation":
                    msg_ids = [
                        r["id"]
                        for r in self.conn.execute(
                            "SELECT id FROM messages WHERE conversation_id = ?;", (record_id,)
                        ).fetchall()
                    ]
                    for mid in msg_ids:
                        self._sync_search("message", mid, "", "", active=False)
                self._sync_search(entity_type, record_id, "", "", active=False)
                self.conn.execute(f"DELETE FROM {table} WHERE id = ?;", (record_id,))
                if purge_history:
                    self.conn.execute(
                        "DELETE FROM record_history WHERE entity_type = ? AND entity_id = ?;",
                        (entity_type, record_id),
                    )
                else:
                    self._record_history(
                        entity_type, record_id, int(current["version"]) + 1, "hard_delete", current, changed_by="system"
                    )

    def get_history(self, entity_type: str, record_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM record_history WHERE entity_type = ? AND entity_id = ? ORDER BY id ASC;",
            (entity_type, record_id),
        ).fetchall()
        results: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["snapshot"] = json.loads(item["snapshot_json"])
            results.append(item)
        return results

    def restore_version(
        self,
        entity_type: str,
        record_id: str,
        target_version: int,
        changed_by: str = "user",
    ) -> dict[str, Any]:
        row = self.conn.execute(
            """
            SELECT snapshot_json FROM record_history
            WHERE entity_type = ? AND entity_id = ? AND version = ?
            ORDER BY id DESC LIMIT 1;
            """,
            (entity_type, record_id, target_version),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Version {target_version} not found for {entity_type} '{record_id}'.")
        snapshot = json.loads(row["snapshot_json"])
        skip_keys = {"id", "created_at", "updated_at", "version"}
        restore_fields = {k: v for k, v in snapshot.items() if k not in skip_keys}
        table = ENTITY_TABLES[entity_type]
        with transaction(self.conn):
            current = self.get_record(entity_type, record_id, include_deleted=True)
            new_version = int(current["version"]) + 1
            restore_fields["updated_at"] = utc_now_iso()
            restore_fields["version"] = new_version
            set_clause = ", ".join(f"{k} = ?" for k in restore_fields)
            self.conn.execute(f"UPDATE {table} SET {set_clause} WHERE id = ?;", tuple(restore_fields.values()) + (record_id,))
            restored = dict(self.conn.execute(f"SELECT * FROM {table} WHERE id = ?;", (record_id,)).fetchone())
            self._record_history(entity_type, record_id, new_version, "restore", restored, changed_by=changed_by)
            if entity_type == "note":
                self._sync_search("note", record_id, restored["title"], restored["body"], active=restored["deleted_at"] is None)
            elif entity_type == "task":
                self._sync_search("task", record_id, restored["title"], restored["description"], active=restored["deleted_at"] is None)
        return restored

    # Convenience entity helpers
    def create_project(self, name: str, description: str = "") -> dict[str, Any]:
        return self._create_record("project", {"name": name, "description": description})

    def create_task(
        self, title: str, description: str = "", project_id: str | None = None, status: str = "todo", priority: int = 2, due_at: str | None = None
    ) -> dict[str, Any]:
        return self._create_record(
            "task",
            {"project_id": project_id, "title": title, "description": description, "status": status, "priority": priority, "due_at": due_at},
        )

    def create_event(
        self,
        title: str,
        start_utc: str,
        end_utc: str,
        timezone: str = "UTC",
        project_id: str | None = None,
        description: str = "",
        recurrence_rule: str | None = None,
    ) -> dict[str, Any]:
        return self._create_record(
            "event",
            {
                "project_id": project_id,
                "title": title,
                "description": description,
                "start_utc": start_utc,
                "end_utc": end_utc,
                "timezone": timezone,
                "recurrence_rule": recurrence_rule,
            },
        )

    def create_note(self, title: str, body: str = "", project_id: str | None = None, tags: list[str] | None = None) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "project_id": project_id,
            "title": title,
            "body": body,
            "tags_json": json.dumps(tags or []),
        }
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(notes);").fetchall()}
        if "word_count" in cols:
            fields["word_count"] = len(body.split())
        return self._create_record("note", fields)

    def create_conversation(self, title: str) -> dict[str, Any]:
        return self._create_record("conversation", {"title": title})

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        model: str | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost: float = 0.0,
    ) -> dict[str, Any]:
        msg_id = uuid.uuid4().hex[:12]
        now = utc_now_iso()
        with transaction(self.conn):
            self.get_record("conversation", conversation_id)
            self.conn.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, model, tokens_in, tokens_out, cost, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (msg_id, conversation_id, role, content, model, tokens_in, tokens_out, cost, now),
            )
            self._sync_search("message", msg_id, "", content)
        return dict(self.conn.execute("SELECT * FROM messages WHERE id = ?;", (msg_id,)).fetchone())

    def get_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC;", (conversation_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def create_workflow(self, name: str, definition: dict[str, Any]) -> dict[str, Any]:
        return self._create_record("workflow", {"name": name, "definition_json": json.dumps(definition)})

    def create_memory(
        self, fact: str, source_type: str = "manual", source_id: str | None = None, confidence: float = 1.0
    ) -> dict[str, Any]:
        return self._create_record(
            "memory",
            {"fact": fact, "source_type": source_type, "source_id": source_id, "confidence": confidence},
        )

    def search_text(self, query: str, entity_type: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        safe_q = _sanitize_fts_query(query)
        if not safe_q:
            return []
        if entity_type:
            rows = self.conn.execute(
                "SELECT entity_type, entity_id, title, body FROM search_index WHERE search_index MATCH ? AND entity_type = ? LIMIT ?;",
                (safe_q, entity_type, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT entity_type, entity_id, title, body FROM search_index WHERE search_index MATCH ? LIMIT ?;",
                (safe_q, limit),
            ).fetchall()
        return [dict(r) for r in rows]
