import json
from typing import Any, Callable

from assistant_core.db.connection import transaction
from assistant_core.db.store import DataStore
from assistant_core.services.boundaries import WorkspaceBoundary
from assistant_core.services.calendar_service import detect_clashes, expand_recurring_event
from assistant_core.services.errors import ValidationError
from assistant_core.services.hooks import HookManager
from assistant_core.terms import utc_now_iso


class AssistantService:
    """Application service layer shared by the HTTP API and future agents."""

    def __init__(self, store: DataStore, boundary: WorkspaceBoundary, hooks: HookManager) -> None:
        self.store = store
        self.boundary = boundary
        self.hooks = hooks

    def _run_idempotent(
        self,
        idempotency_key: str | None,
        operation: str,
        fn: Callable[[], dict[str, Any]],
    ) -> tuple[dict[str, Any], bool]:
        if not idempotency_key:
            return fn(), False
        existing = self.store.conn.execute(
            "SELECT result_json FROM idempotency_keys WHERE key = ?;",
            (idempotency_key,),
        ).fetchone()
        if existing is not None:
            return json.loads(existing["result_json"]), True

        result = fn()
        with transaction(self.store.conn):
            self.store.conn.execute(
                "INSERT INTO idempotency_keys (key, operation, result_json, created_at) VALUES (?, ?, ?, ?);",
                (idempotency_key, operation, json.dumps(result, ensure_ascii=False), utc_now_iso()),
            )
        return result, False

    # Notes
    def create_note(
        self, title: str, body: str = "", tags: list[str] | None = None, idempotency_key: str | None = None
    ) -> dict[str, Any]:
        if not title.strip():
            raise ValidationError("Note title cannot be empty.")
        note, _ = self._run_idempotent(
            idempotency_key,
            "create_note",
            lambda: self.store.create_note(title=title, body=body, tags=tags),
        )
        return note

    def get_note(self, note_id: str) -> dict[str, Any]:
        return self.store.get_record("note", note_id)

    def update_note(
        self, note_id: str, updates: dict[str, Any], expected_version: int | None = None
    ) -> dict[str, Any]:
        return self.store.update_record("note", note_id, updates, expected_version=expected_version)

    def delete_note(self, note_id: str) -> dict[str, Any]:
        return self.store.soft_delete("note", note_id)

    # Tasks
    def create_task(
        self,
        title: str,
        description: str = "",
        status: str = "todo",
        priority: int = 2,
        due_at: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        if not title.strip():
            raise ValidationError("Task title cannot be empty.")
        task, replayed = self._run_idempotent(
            idempotency_key,
            "create_task",
            lambda: self.store.create_task(
                title=title, description=description, status=status, priority=priority, due_at=due_at
            ),
        )
        if not replayed:
            self.hooks.emit("task.created", {"task_id": task["id"], "title": task["title"], "status": task["status"]})
        return task

    def get_task(self, task_id: str) -> dict[str, Any]:
        return self.store.get_record("task", task_id)

    def update_task(
        self, task_id: str, updates: dict[str, Any], expected_version: int | None = None
    ) -> dict[str, Any]:
        updated = self.store.update_record("task", task_id, updates, expected_version=expected_version)
        event_name = "task.completed" if updated.get("status") == "done" else "task.updated"
        self.hooks.emit(event_name, {"task_id": updated["id"], "title": updated["title"], "status": updated["status"]})
        return updated

    # Calendar events
    def create_event(
        self,
        title: str,
        start_utc: str,
        end_utc: str,
        timezone: str = "UTC",
        description: str = "",
        recurrence_rule: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        if not title.strip():
            raise ValidationError("Event title cannot be empty.")
        event, replayed = self._run_idempotent(
            idempotency_key,
            "create_event",
            lambda: self.store.create_event(
                title=title,
                start_utc=start_utc,
                end_utc=end_utc,
                timezone=timezone,
                description=description,
                recurrence_rule=recurrence_rule,
            ),
        )
        if not replayed:
            self.hooks.emit("event.created", {"event_id": event["id"], "title": event["title"]})
        return event

    def get_event(self, event_id: str) -> dict[str, Any]:
        return self.store.get_record("event", event_id)

    def update_event(
        self, event_id: str, updates: dict[str, Any], expected_version: int | None = None
    ) -> dict[str, Any]:
        updated = self.store.update_record("event", event_id, updates, expected_version=expected_version)
        self.hooks.emit("event.updated", {"event_id": updated["id"], "title": updated["title"]})
        return updated

    def list_calendar_occurrences(self, range_start_utc: str, range_end_utc: str) -> dict[str, Any]:
        rows = self.store.conn.execute("SELECT * FROM events WHERE deleted_at IS NULL;").fetchall()
        occurrences: list[dict[str, Any]] = []
        for row in rows:
            occurrences.extend(expand_recurring_event(dict(row), range_start_utc, range_end_utc))
        occurrences.sort(key=lambda o: o["occurrence_start_utc"])
        return {
            "occurrences": occurrences,
            "clashes": detect_clashes(occurrences),
        }

    # Files (confined to WorkspaceBoundary)
    def list_files(self, rel_dir: str = "") -> list[str]:
        return self.boundary.list_files(rel_dir)

    def read_file(self, rel_path: str) -> str:
        return self.boundary.read_file(rel_path)

    def write_file(self, rel_path: str, content: str) -> str:
        written = self.boundary.write_file(rel_path, content)
        return str(written)
