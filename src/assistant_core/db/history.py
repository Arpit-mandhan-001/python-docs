import hashlib
import json
import re
import sqlite3
from typing import Any

from assistant_core.terms import utc_now_iso

SEARCHABLE_TYPES = {"note", "task", "message"}


class NotFoundError(LookupError):
    """Raised when a requested record does not exist or was deleted."""


class ConflictError(RuntimeError):
    """Raised when two writers modify the same field concurrently."""


def compute_history_hash(
    prev_hash: str,
    entity_type: str,
    entity_id: str,
    version: int,
    action: str,
    snapshot_json: str,
) -> str:
    payload = f"{prev_hash}|{entity_type}|{entity_id}|{version}|{action}|{snapshot_json}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_history(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
    version: int,
    action: str,
    snapshot: dict[str, Any],
    changed_by: str = "system",
) -> None:
    last = conn.execute("SELECT record_hash FROM record_history ORDER BY id DESC LIMIT 1;").fetchone()
    prev_hash = str(last["record_hash"]) if last else ""
    snapshot_json = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
    rec_hash = compute_history_hash(prev_hash, entity_type, entity_id, version, action, snapshot_json)
    conn.execute(
        """
        INSERT INTO record_history
            (entity_type, entity_id, version, action, snapshot_json, changed_by, changed_at, prev_hash, record_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (entity_type, entity_id, version, action, snapshot_json, changed_by, utc_now_iso(), prev_hash, rec_hash),
    )


def fetch_history(conn: sqlite3.Connection, entity_type: str, entity_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM record_history WHERE entity_type = ? AND entity_id = ? ORDER BY id ASC;",
        (entity_type, entity_id),
    ).fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["snapshot"] = json.loads(item["snapshot_json"])
        results.append(item)
    return results


def fetch_version_snapshot(
    conn: sqlite3.Connection,
    entity_type: str,
    record_id: str,
    target_version: int,
) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT snapshot_json FROM record_history
        WHERE entity_type = ? AND entity_id = ? AND version = ?
        ORDER BY id DESC LIMIT 1;
        """,
        (entity_type, record_id, target_version),
    ).fetchone()
    if row is None:
        raise NotFoundError(f"Version {target_version} not found for {entity_type} '{record_id}'.")
    return json.loads(row["snapshot_json"])


def merge_concurrent_updates(
    conn: sqlite3.Connection,
    entity_type: str,
    record_id: str,
    expected_version: int,
    current: dict[str, Any],
    updates: dict[str, Any],
) -> dict[str, Any]:
    # Compare changes against the expected_version snapshot; merge disjoint fields or raise ConflictError
    try:
        base = fetch_version_snapshot(conn, entity_type, record_id, expected_version)
    except NotFoundError as exc:
        raise ConflictError(
            f"Version conflict on {entity_type} '{record_id}': expected v{expected_version}, found v{current['version']}."
        ) from exc

    conflicting_fields: list[str] = []
    for key, new_val in updates.items():
        if current.get(key) != base.get(key) and current.get(key) != new_val:
            conflicting_fields.append(key)
    if conflicting_fields:
        raise ConflictError(
            f"Concurrent edit conflict on {entity_type} '{record_id}' for fields: {conflicting_fields}"
        )
    return updates


def sanitize_fts_query(query: str) -> str:
    # Wrap words as quoted tokens so punctuation like ? or : never breaks FTS5
    tokens = re.findall(r"\w+", query, flags=re.UNICODE)
    if not tokens:
        return ""
    return " ".join(f'"{t}"' for t in tokens)


def sync_search_index(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
    title: str,
    body: str,
    active: bool = True,
) -> None:
    if entity_type not in SEARCHABLE_TYPES:
        return
    conn.execute(
        "DELETE FROM search_index WHERE entity_type = ? AND entity_id = ?;",
        (entity_type, entity_id),
    )
    if active:
        conn.execute(
            "INSERT INTO search_index (entity_type, entity_id, title, body) VALUES (?, ?, ?, ?);",
            (entity_type, entity_id, title, body),
        )
