from pathlib import Path

from assistant_core.db import DataStore, seed_database
from assistant_core.observability import reset_observer


def test_seed_database_loads_m2_files_idempotently_and_writes_tasks_txt(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="db-seed-test")
    seed_dir = Path(__file__).resolve().parents[2] / "seed_data"
    store = DataStore(data_dir=tmp_path)

    first = seed_database(seed_dir=seed_dir, store=store)
    assert first["seeded"] == 7  # 2 notes + 2 tasks + 2 events + 1 conversation
    assert first["skipped"] == 0

    # Verify user tasks summary txt file was created
    tasks_txt = tmp_path / "tasks" / "tasks_summary.txt"
    assert tasks_txt.exists()
    txt_content = tasks_txt.read_text(encoding="utf-8")
    assert "Meera Iyer" in txt_content
    assert "Prepare Alpha SteerCo deck" in txt_content

    # Verify seeded records are searchable via FTS5
    hits = store.search_text("Orion")
    assert len(hits) >= 2

    # Second run skips all existing records without duplicates
    second = seed_database(seed_dir=seed_dir, store=store)
    assert second["seeded"] == 0
    assert second["skipped"] == 7
    store.close()
