import json
from pathlib import Path

import pytest

from assistant_core.observability import get_observer, reset_observer
from assistant_core.terms import RunStatus


def test_observer_writes_structured_run_file_without_secrets(tmp_path: Path) -> None:
    obs = reset_observer(data_dir=tmp_path, run_id="run-test-001")

    with obs.track("save_note", cost=0.01, details={"api_key": "secret-xyz", "note_id": "n1"}):
        pass

    assert get_observer().run_id == "run-test-001"
    assert obs.run_file.exists()

    entry = json.loads(obs.run_file.read_text(encoding="utf-8").strip())
    assert entry["run_id"] == "run-test-001"
    assert entry["action"] == "save_note"
    assert entry["status"] == RunStatus.OK.value
    assert entry["cost"] == 0.01
    assert "timestamp" in entry
    assert entry["details"]["api_key"] == "[REDACTED]"
    assert entry["details"]["note_id"] == "n1"


def test_observer_records_error_status_on_failure(tmp_path: Path) -> None:
    obs = reset_observer(data_dir=tmp_path, run_id="run-err-002")

    with pytest.raises(RuntimeError, match="boom"):
        with obs.track("failing_step"):
            raise RuntimeError("boom")

    entry = json.loads(obs.run_file.read_text(encoding="utf-8").strip())
    assert entry["status"] == RunStatus.ERROR.value
    assert entry["details"]["error"] == "boom"
