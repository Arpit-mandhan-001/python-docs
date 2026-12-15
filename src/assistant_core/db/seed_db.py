import json
from pathlib import Path
from typing import Any

from assistant_core.db.store import DataStore
from assistant_core.storage import load_json, save_text

PRIORITY_MAP = {"high": 1, "medium": 2, "low": 3}


def _record_exists(store: DataStore, table: str, record_id: str) -> bool:
    row = store.conn.execute(f"SELECT 1 FROM {table} WHERE id = ?;", (record_id,)).fetchone()
    return row is not None


def _get_or_create_project(store: DataStore, project_name: str | None) -> str | None:
    if not project_name:
        return None
    row = store.conn.execute("SELECT id FROM projects WHERE name = ?;", (project_name,)).fetchone()
    if row is not None:
        return str(row["id"])
    created = store.create_project(project_name)
    return str(created["id"])


def _normalize_priority(raw_priority: Any) -> int:
    if isinstance(raw_priority, int):
        return raw_priority
    return PRIORITY_MAP.get(str(raw_priority).lower().strip(), 2)


def _write_tasks_txt(data_dir: Path, owner: str, tasks: list[dict[str, Any]]) -> Path:
    # Create a plain-text summary of tasks for the user alongside the DB
    lines = [f"Tasks for {owner or 'User'}", "=" * 40]
    for t in tasks:
        due = t.get("due") or t.get("due_at") or "No due date"
        proj = t.get("project") or "General"
        lines.append(f"[{t.get('status', 'todo')}] {t['title']} (Priority: {t.get('priority', 'medium')}, Project: {proj}, Due: {due})")
    out_path = Path(data_dir) / "tasks" / "tasks_summary.txt"
    save_text(out_path, "\n".join(lines) + "\n")
    return out_path


def seed_database(seed_dir: Path, store: DataStore) -> dict[str, int]:
    counts = {"seeded": 0, "skipped": 0}
    seed_dir = Path(seed_dir)

    with store.observer.track("seed_database", details={"seed_dir": str(seed_dir)}):
        # 1. Seed notes
        notes_file = seed_dir / "notes" / "notes.json"
        if notes_file.exists():
            payload = load_json(notes_file)
            owner = str(payload.get("owner") or payload.get("owner_name") or "")
            for item in payload.get("notes", []):
                nid = str(item["id"])
                if _record_exists(store, "notes", nid):
                    counts["skipped"] += 1
                    continue
                store._create_record(
                    "note",
                    {
                        "id": nid,
                        "title": item["title"],
                        "body": item.get("body", ""),
                        "tags_json": json.dumps(item.get("tags", [])),
                        "word_count": len(str(item.get("body", "")).split()),
                        "owner": owner,
                    },
                    changed_by="seed",
                )
                counts["seeded"] += 1

        # 2. Seed tasks and generate separate user tasks txt file
        tasks_file = seed_dir / "tasks" / "tasks.json"
        if tasks_file.exists():
            payload = load_json(tasks_file)
            owner = str(payload.get("owner") or payload.get("owner_name") or "")
            task_items = payload.get("tasks", [])
            for item in task_items:
                tid = str(item["id"])
                if _record_exists(store, "tasks", tid):
                    counts["skipped"] += 1
                    continue
                proj_id = _get_or_create_project(store, item.get("project"))
                store._create_record(
                    "task",
                    {
                        "id": tid,
                        "project_id": proj_id,
                        "title": item["title"],
                        "description": item.get("description", ""),
                        "status": item.get("status", "todo"),
                        "priority": _normalize_priority(item.get("priority", 2)),
                        "due_at": item.get("due"),
                        "tags_json": json.dumps(item.get("tags", [])),
                        "recurrence": item.get("recurrence"),
                        "owner": owner,
                        "source": "seed",
                        "external_id": tid,
                    },
                    changed_by="seed",
                )
                counts["seeded"] += 1
            _write_tasks_txt(store.data_dir, owner, task_items)

        # 3. Seed calendar events
        events_file = seed_dir / "calendar" / "events.json"
        if events_file.exists():
            payload = load_json(events_file)
            for item in payload.get("events", []):
                eid = str(item["id"])
                if _record_exists(store, "events", eid):
                    counts["skipped"] += 1
                    continue
                proj_id = _get_or_create_project(store, item.get("project"))
                store._create_record(
                    "event",
                    {
                        "id": eid,
                        "project_id": proj_id,
                        "title": item["title"],
                        "description": item.get("description", ""),
                        "start_utc": item["start_utc"],
                        "end_utc": item["end_utc"],
                        "timezone": item.get("timezone", "UTC"),
                        "recurrence_rule": item.get("recurrence_rule"),
                        "all_day": 1 if item.get("all_day") else 0,
                        "source": "seed",
                        "external_id": eid,
                    },
                    changed_by="seed",
                )
                counts["seeded"] += 1

        # 4. Seed conversations
        conv_dir = seed_dir / "conversations"
        if conv_dir.exists():
            for conv_file in sorted(conv_dir.glob("*.json")):
                payload = load_json(conv_file)
                cid = str(payload.get("id") or conv_file.stem)
                if _record_exists(store, "conversations", cid):
                    counts["skipped"] += 1
                    continue
                store._create_record(
                    "conversation",
                    {"id": cid, "title": payload.get("title", conv_file.stem)},
                    changed_by="seed",
                )
                for msg in payload.get("messages", []):
                    store.add_message(
                        conversation_id=cid,
                        role=msg.get("role", "user"),
                        content=msg.get("content", ""),
                    )
                counts["seeded"] += 1

    return counts
