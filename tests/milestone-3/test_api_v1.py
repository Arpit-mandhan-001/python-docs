import json
from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from assistant_core.api.app import create_app  # noqa: E402
from assistant_core.config import Settings  # noqa: E402
from assistant_core.db import DataStore  # noqa: E402
from assistant_core.observability import reset_observer  # noqa: E402


def _make_client(tmp_path: Path, rate_limit: int = 120, max_bytes: int = 5 * 1024 * 1024) -> tuple[TestClient, Path]:
    ws = tmp_path / "files" / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    (tmp_path / "files" / "accountant").mkdir(parents=True, exist_ok=True)
    (tmp_path / "files" / "accountant" / "secret.txt").write_text("private", encoding="utf-8")

    cfg = Settings(
        data_dir=tmp_path,
        allowed_workspaces=[ws],
        rate_limit_per_min=rate_limit,
        max_request_bytes=max_bytes,
    )
    obs = reset_observer(data_dir=tmp_path, run_id="api-test-001")
    store = DataStore(data_dir=tmp_path)
    app = create_app(settings=cfg, store=store)
    return TestClient(app), obs.run_file


def test_api_boundary_idempotency_conflict_and_observability(tmp_path: Path) -> None:
    client, run_file = _make_client(tmp_path)

    # Disallowed sibling folder -> 404 (hides existence)
    assert client.get("/api/v1/files/read", params={"path": "../accountant/secret.txt"}).status_code == 404

    # Idempotent create
    r1 = client.post("/api/v1/notes", json={"title": "Trip", "body": "Pack bags"}, headers={"Idempotency-Key": "k1"})
    r2 = client.post("/api/v1/notes", json={"title": "Trip", "body": "Pack bags"}, headers={"Idempotency-Key": "k1"})
    assert r1.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert r1.headers["X-API-Version"] == "1"

    # Stale update -> 409 Conflict
    note_id = r1.json()["id"]
    client.patch(f"/api/v1/notes/{note_id}", json={"body": "Updated", "expected_version": 1})
    stale = client.patch(f"/api/v1/notes/{note_id}", json={"body": "Stale", "expected_version": 1})
    assert stale.status_code == 409

    # Observability recorded HTTP requests
    entries = [json.loads(line) for line in run_file.read_text(encoding="utf-8").splitlines()]
    assert any(e["action"] == "http_request" for e in entries)


def test_api_rate_limit_and_size_limit(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path, rate_limit=2, max_bytes=1024)

    assert client.get("/api/v1/files").status_code == 200
    assert client.get("/api/v1/files").status_code == 200
    assert client.get("/api/v1/files").status_code == 429

    big_payload = {"title": "Big", "body": "x" * 2048}
    assert client.post("/api/v1/notes", json=big_payload).status_code == 413


def test_all_v1_routes_work_offline_without_network(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)

    # Health & Hooks register
    assert client.get("/api/v1/health").status_code == 200
    assert client.post("/api/v1/hooks/register", json={"webhook_url": "http://127.0.0.1:9000/cb"}).status_code == 200

    # Notes GET
    n = client.post("/api/v1/notes", json={"title": "Offline Note", "body": "Saved locally"}).json()
    assert client.get(f"/api/v1/notes/{n['id']}").json()["title"] == "Offline Note"

    # Tasks POST, GET, PATCH
    t = client.post("/api/v1/tasks", json={"title": "Local Task"}).json()
    assert client.get(f"/api/v1/tasks/{t['id']}").status_code == 200
    t_upd = client.patch(f"/api/v1/tasks/{t['id']}", json={"status": "done", "expected_version": 1})
    assert t_upd.status_code == 200
    assert t_upd.json()["status"] == "done"

    # Events POST, GET (recurring + clash), PATCH
    e1 = client.post(
        "/api/v1/events",
        json={
            "title": "Weekly Sync",
            "start_utc": "2026-03-04T04:30:00Z",
            "end_utc": "2026-03-04T05:30:00Z",
            "timezone": "Asia/Kolkata",
            "recurrence_rule": "FREQ=WEEKLY",
        },
    )
    assert e1.status_code == 201
    e1_id = e1.json()["id"]
    assert client.patch(f"/api/v1/events/{e1_id}", json={"title": "Weekly Alpha Sync", "expected_version": 1}).status_code == 200

    client.post(
        "/api/v1/events",
        json={"title": "Overlapping Call", "start_utc": "2026-03-04T05:00:00Z", "end_utc": "2026-03-04T06:00:00Z"},
    )
    cal = client.get("/api/v1/events", params={"start_utc": "2026-03-01T00:00:00Z", "end_utc": "2026-03-15T23:59:59Z"})
    assert cal.status_code == 200
    assert len(cal.json()["occurrences"]) >= 3
    assert len(cal.json()["clashes"]) >= 1

    # Files write & read
    assert client.post("/api/v1/files/write", json={"path": "notes/local.txt", "content": "offline ok"}).status_code == 200
    assert client.get("/api/v1/files/read", params={"path": "notes/local.txt"}).json()["content"] == "offline ok"

    # Time phrase parser
    phrase = client.post(
        "/api/v1/phrases/parse",
        json={"text": "tomorrow morning", "reference_now": "2026-03-04T09:30:00+05:30", "timezone": "Asia/Kolkata"},
    )
    assert phrase.status_code == 200
    assert phrase.json()["resolved_local"].startswith("2026-03-05T09:00:00")

    # Hooks deliveries recorded from task/event changes
    deliveries = client.get("/api/v1/hooks/deliveries")
    assert deliveries.status_code == 200
    assert len(deliveries.json()["deliveries"]) >= 1
