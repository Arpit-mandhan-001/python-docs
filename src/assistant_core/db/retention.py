from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from assistant_core.db.connection import transaction
from assistant_core.db.store import ENTITY_TABLES, DataStore


@dataclass
class RetentionPolicy:
    # Plain-English defaults: purge soft-deleted items after 30 days, old history after 365 days
    soft_deleted_days: int = 30
    history_days: int = 365


def _cutoff_iso(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def list_expiring(store: DataStore, policy: RetentionPolicy | None = None) -> dict[str, list[dict[str, Any]]]:
    policy = policy or RetentionPolicy()
    cutoff_deleted = _cutoff_iso(policy.soft_deleted_days)
    expiring: dict[str, list[dict[str, Any]]] = {}

    for entity_type, table in ENTITY_TABLES.items():
        rows = store.conn.execute(
            f"SELECT id, deleted_at FROM {table} WHERE deleted_at IS NOT NULL AND deleted_at < ?;",
            (cutoff_deleted,),
        ).fetchall()
        if rows:
            expiring[entity_type] = [dict(r) for r in rows]

    cutoff_history = _cutoff_iso(policy.history_days)
    old_history = store.conn.execute(
        "SELECT id, entity_type, entity_id, changed_at FROM record_history WHERE changed_at < ?;",
        (cutoff_history,),
    ).fetchall()
    if old_history:
        expiring["record_history"] = [dict(r) for r in old_history]

    return expiring


def purge_expired(
    store: DataStore,
    policy: RetentionPolicy | None = None,
    dry_run: bool = False,
) -> dict[str, int]:
    policy = policy or RetentionPolicy()
    expiring = list_expiring(store, policy)
    counts = {key: len(items) for key, items in expiring.items()}
    if dry_run or not counts:
        return counts

    cutoff_deleted = _cutoff_iso(policy.soft_deleted_days)
    cutoff_history = _cutoff_iso(policy.history_days)

    with store.observer.track("db_purge_expired", details={"counts": counts}):
        with transaction(store.conn):
            for entity_type, table in ENTITY_TABLES.items():
                if entity_type in expiring:
                    store.conn.execute(
                        f"DELETE FROM {table} WHERE deleted_at IS NOT NULL AND deleted_at < ?;",
                        (cutoff_deleted,),
                    )
            if "record_history" in expiring:
                store.conn.execute(
                    "DELETE FROM record_history WHERE changed_at < ?;",
                    (cutoff_history,),
                )
    return counts
