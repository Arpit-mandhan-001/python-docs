# Personal Backend Assistant (Milestone 2: Data Layer)

Lasting local SQLite storage with schema migrations, a repository layer, FTS5 full-text search, change history, conflict handling, and retention rules.

## Database Location
- Stored at `<data_dir>/assistant.db` (defaults to `./data/assistant.db`, or any path set in `ASSISTANT_DATA_DIR`).
- Uses SQLite `WAL` mode and `foreign_keys = ON`.

## Linking & Deletion Rules
- **Deleting a project:** Sets `project_id = NULL` on linked tasks, notes, and events so user records are preserved.
- **Deleting a conversation:** Cascades and deletes all messages inside that conversation.
- **Soft vs. Hard delete:** `soft_delete()` hides records (`deleted_at` timestamp) so they can be restored; `hard_delete(purge_history=True)` permanently removes both the record and its history.

## Two-Writer Conflict Rule
- Every editable record has an integer `version`.
- If two writers edit **different fields** from the same base version, both changes are merged cleanly.
- If two writers edit the **same field** to different values, `ConflictError` is raised instead of silently overwriting.

## Retention Rules
- Default `RetentionPolicy`: soft-deleted items expire after **30 days**; `record_history` entries expire after **365 days**.
- Use `list_expiring()` to preview what will be removed and `purge_expired(dry_run=False)` to delete safely.

## Running All Tests (M1 + M2)
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
All tests use `tmp_path` and never touch real user data in `data/`.
