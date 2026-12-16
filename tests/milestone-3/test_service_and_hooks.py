from pathlib import Path

import pytest

from assistant_core.db import ConflictError, DataStore
from assistant_core.observability import reset_observer
from assistant_core.services import AssistantService, HookManager, WorkspaceBoundary


def test_service_idempotency_hooks_and_optimistic_lock(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="svc-test")
    store = DataStore(data_dir=tmp_path)
    boundary = WorkspaceBoundary(allowed_roots=[tmp_path / "workspace"])
    hooks = HookManager(data_dir=tmp_path)

    seen_events: list[str] = []
    hooks.register_callback("test_script", lambda name, _payload: seen_events.append(name))
    hooks.register_webhook("http://127.0.0.1:9999/hook")

    svc = AssistantService(store=store, boundary=boundary, hooks=hooks)

    # Repeated idempotency key creates the task once and fires the hook once
    t1 = svc.create_task("Submit report", idempotency_key="req-123")
    t2 = svc.create_task("Submit report", idempotency_key="req-123")
    assert t1["id"] == t2["id"]
    assert seen_events == ["task.created"]

    # Completing task triggers task.completed hook
    svc.update_task(t1["id"], {"status": "done"}, expected_version=1)
    assert "task.completed" in seen_events
    assert len(hooks.list_deliveries()) >= 2

    # Stale version update raises ConflictError
    with pytest.raises(ConflictError):
        svc.update_task(t1["id"], {"status": "todo"}, expected_version=1)

    store.close()
