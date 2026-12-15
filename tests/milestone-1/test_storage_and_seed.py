import json
from pathlib import Path

from assistant_core.observability import reset_observer
from assistant_core.seed_profile import SEED_FILES, seed_from_sample
from assistant_core.storage import load_json, load_text, save_json, save_text


def test_storage_handles_odd_unicode_and_missing_schema_version(tmp_path: Path) -> None:
    note_path = tmp_path / "note.json"
    # Simulate a day-one file saved without schema_version
    note_path.write_text(json.dumps({"title": "Train note 🚆 — café"}), encoding="utf-8")

    loaded = load_json(note_path)
    assert loaded["schema_version"] == 1
    assert loaded["title"] == "Train note 🚆 — café"

    save_json(tmp_path / "saved.json", {"text": "नमस्ते 🚀"})
    reloaded = load_json(tmp_path / "saved.json")
    assert reloaded["text"] == "नमस्ते 🚀"

    save_text(tmp_path / "note.txt", "१२३४ ५६७८ ९०१२ ३४५६")
    assert "१२३४" in load_text(tmp_path / "note.txt")


def test_seed_profile_copies_all_six_seed_files_idempotently(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="seed-test")
    seed_dir = Path(__file__).resolve().parents[2] / "seed_data"

    first_run = seed_from_sample(sample_dir=seed_dir, data_dir=tmp_path)
    assert len(first_run) == 6
    for rel_path in SEED_FILES:
        assert (tmp_path / rel_path).exists()

    # Running seed a second time skips existing files instead of overwriting
    second_run = seed_from_sample(sample_dir=seed_dir, data_dir=tmp_path)
    assert len(second_run) == 0
