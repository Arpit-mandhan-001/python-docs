from pathlib import Path

from assistant_core.observability import reset_observer
from assistant_core.repository import DataStore


def test_crud_and_linking_delete_rules(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="repo-crud")
    store = DataStore(data_dir=tmp_path)

    project = store.create_project("Alpha", "Main project")
    task = store.create_task("Review budget", project_id=project["id"])
    note = store.create_note("Meeting notes", "Discuss Q2 targets", project_id=project["id"])
    event = store.create_event("Flight", "2026-03-01T23:30:00Z", "2026-03-02T01:30:00Z", timezone="Asia/Kolkata", project_id=project["id"])
    wf = store.create_workflow("Weekly Digest", {"steps": ["collect", "summarize"]})
    mem = store.create_memory("Prefers concise replies", source_type="conversation", source_id="c1", confidence=0.9)

    assert wf["name"] == "Weekly Digest"
    assert mem["confidence"] == 0.9

    # Deleting a project unlinks tasks, notes, and events (SET NULL) instead of deleting them
    store.hard_delete("project", project["id"])
    assert store.get_record("task", task["id"])["project_id"] is None
    assert store.get_record("note", note["id"])["project_id"] is None
    assert store.get_record("event", event["id"])["project_id"] is None

    # Deleting a conversation cascades and deletes its messages
    conv = store.create_conversation("Chat 1")
    store.add_message(conv["id"], "user", "Hello assistant", model="gpt-4o-mini", tokens_in=5, tokens_out=10, cost=0.001)
    assert len(store.get_messages(conv["id"])) == 1
    store.hard_delete("conversation", conv["id"])
    assert store.get_messages(conv["id"]) == []
    store.close()


def test_full_text_search_across_notes_tasks_and_messages(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="repo-fts")
    store = DataStore(data_dir=tmp_path)

    store.create_note("Orion Launch", "Warehouse migration scheduled for Orion project")
    store.create_task("Prepare Orion deck", "Add budget numbers for SteerCo")
    conv = store.create_conversation("Orion Sync")
    store.add_message(conv["id"], "user", "What is the status of Orion?")

    all_hits = store.search_text("Orion?")
    assert len(all_hits) == 3
    assert {h["entity_type"] for h in all_hits} == {"note", "task", "message"}

    note_hits = store.search_text("Orion", entity_type="note")
    assert len(note_hits) == 1
    assert note_hits[0]["title"] == "Orion Launch"
    store.close()
