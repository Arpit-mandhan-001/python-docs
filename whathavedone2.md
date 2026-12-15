# What I Have Done (Milestone 2 Summary)

Checklist of everything built and verified for **Milestone 2: Data Layer**.

---

## 1. Lasting Local SQLite Storage (`db/connection.py`)
- Configured `<data_dir>/assistant.db` using `pathlib.Path` and M1's configurable `data_dir`.
- Enabled `PRAGMA journal_mode = WAL`, `PRAGMA foreign_keys = ON`, and `busy_timeout = 5000` with an atomic `transaction()` context manager.

## 2. Versioned Schema Migrations & Rollback (`db/migrations.py`)
- Added `schema_migrations` tracking with `upgrade()` and `downgrade()`.
- Implemented `001_initial_schema` (all core and future-ready tables + FTS5 + indexes) and `002_add_notes_word_count` (adds `word_count` and backfills existing notes).

## 3. Clean Data-Access Layer & Reusable Components (`db/store.py`, `db/history.py`)
- Built `DataStore` with typed helpers for projects, tasks, events, notes, conversations, messages, workflows, and memory.
- Integrated M1's `get_logger()` and `get_observer()` into database operations.

## 4. Documented Linking & Deletion Rules
- Enforced `ON DELETE SET NULL` for `projects -> tasks/notes/events` and `ON DELETE CASCADE` for `conversations -> messages`.
- Implemented `soft_delete()`, `restore_deleted()`, and `hard_delete(purge_history=...)`.

## 5. Full-Text Search (SQLite FTS5)
- Added `search_index` (FTS5 virtual table) synced automatically across `notes`, `tasks`, and `messages`.
- Added `_sanitize_fts_query()` so punctuation and special characters never break search queries.

## 6. Change History & Version Restore
- Every create, update, soft delete, and restore writes a JSON snapshot to `record_history` with a SHA-256 `prev_hash` / `record_hash` chain.
- Added `get_history()` and `restore_version()` to restore any earlier state.

## 7. Two-Writer Concurrency & Conflict Handling
- Added optimistic locking (`expected_version`) with field-level merge for disjoint updates and `ConflictError` for same-field collisions.

## 8. Data Retention & Expiry (`db/retention.py`)
- Added `RetentionPolicy`, `list_expiring()` (preview), and `purge_expired(dry_run=True/False)`.

## 9. Isolated Pytest Suite & Documentation
- Added 7 new tests in `tests/milestone-2/` using `tmp_path` (all 18 tests across M1 and M2 pass).
- Added [plan2.md](plan2.md), [explanation2.md](explanation2.md), [readme2.md](readme2.md), and [whathavedone2.md](whathavedone2.md).
