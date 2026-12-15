from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from assistant_core.observability import reset_observer
from assistant_core.repository import ConflictError, DataStore, NotFoundError
from assistant_core.retention import RetentionPolicy, list_expiring, purge_expired


def test_history_hash_chain_and_restore_version(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="repo-hist")
    store = DataStore(data_dir=tmp_path)

    note = store.create_note("Draft", "Original useful paragraph")
    v2 = store.update_record("note", note["id"], {"body": "Rewritten draft"})
    assert v2["version"] == 2

    restored = store.restore_version("note", note["id"], target_version=1)
    assert restored["version"] == 3
    assert restored["body"] == "Original useful paragraph"

    history = store.get_history("note", note["id"])
    assert len(history) == 3
    assert history[1]["prev_hash"] == history[0]["record_hash"]
    assert history[2]["prev_hash"] == history[1]["record_hash"]
    store.close()


def test_two_writers_disjoint_merge_and_same_field_conflict(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="repo-conflict")
    store = DataStore(data_dir=tmp_path)

    task = store.create_task("Book tickets", description="Check flights", status="todo")
    # Writer A updates status from v1 -> v2
    store.update_record("task", task["id"], {"status": "in_progress"}, expected_version=1, changed_by="job")

    # Writer B still had v1, but only changed description (disjoint field) -> merges cleanly
    merged = store.update_record("task", task["id"], {"description": "Check Indigo flights"}, expected_version=1, changed_by="api")
    assert merged["version"] == 3
    assert merged["status"] == "in_progress"
    assert merged["description"] == "Check Indigo flights"

    # Writer C had v1 and tries to change status (same field Writer A already changed) -> ConflictError
    with pytest.raises(ConflictError, match="status"):
        store.update_record("task", task["id"], {"status": "done"}, expected_version=1, changed_by="stale_tab")
    store.close()


def test_soft_delete_restore_and_retention_purge(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="repo-ret")
    store = DataStore(data_dir=tmp_path)

    note = store.create_note("Old note", "Temporary scratchpad")
    store.soft_delete("note", note["id"])

    with pytest.raises(NotFoundError):
        store.get_record("note", note["id"])

    # Soft-deleted note can be restored
    restored = store.restore_deleted("note", note["id"])
    assert restored["deleted_at"] is None

    # Soft-delete again and backdate deleted_at to simulate 45 days old
    store.soft_delete("note", note["id"])
    old_date = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
    store.conn.execute("UPDATE notes SET deleted_at = ? WHERE id = ?;", (old_date, note["id"]))
    store.conn.commit()

    policy = RetentionPolicy(soft_deleted_days=30, history_days=365)
    preview = list_expiring(store, policy)
    assert len(preview["note"]) == 1

    dry_counts = purge_expired(store, policy, dry_run=True)
    assert dry_counts["note"] == 1
    assert store.get_record("note", note["id"], include_deleted=True) is not None

    real_counts = purge_expired(store, policy, dry_run=False)
    assert real_counts["note"] == 1
    with pytest.raises(NotFoundError):
        store.get_record("note", note["id"], include_deleted=True)
    store.close()
