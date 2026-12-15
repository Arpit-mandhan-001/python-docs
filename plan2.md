# Milestone 2 Plan: Data Layer

## 1. Goal
Give the assistant lasting, local-first SQLite storage inside `<data_dir>/assistant.db` with safe schema migrations, a clean data-access layer, full-text search, change history with version restore, two-writer conflict handling, and plain-English retention rules.

## 2. Risks
- **Database corruption on sudden power loss:** Battery dying mid-write can leave SQLite half-updated.
  - *Mitigation:* Enable `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, and wrap all multi-step writes in atomic transactions.
- **Schema upgrades breaking existing user data:** Adding columns or tables could wipe or break older records.
  - *Mitigation:* Track applied versions in `schema_migrations`, use `ALTER TABLE` / data-backfill migrations (`002_add_notes_word_count`), and provide `downgrade()` functions.
- **Two writers overwriting each other silently:** A background job and an interactive request updating the same record could lose changes.
  - *Mitigation:* Enforce optimistic locking via the `version` column; merge disjoint field updates automatically and raise `ConflictError` when the same field conflicts.
- **Accidental data loss on delete:** Deleting a project could unexpectedly wipe linked notes or tasks.
  - *Mitigation:* Document and enforce `ON DELETE SET NULL` for `projects -> tasks/notes/events` and `ON DELETE CASCADE` only for `conversations -> messages`.

## 3. Assumptions
- SQLite (Python `sqlite3` standard library) is the only database used, per project ground rules.
- Every record uses a UUID-based string primary key, UTC ISO-8601 timestamps, an integer `version`, and a nullable `deleted_at` column for soft delete.
- Retention defaults are `soft_deleted_days = 30` and `history_days = 365`, configurable via `RetentionPolicy`.

## 4. Gaps Identified in the Brief
- **Conflict resolution strategy:** The brief asks for a justifiable rule for two writers; we chose optimistic locking with field-level merge for disjoint changes and `ConflictError` for same-field collisions.
- **Exact retention periods:** The brief leaves retention durations open; we chose 30 days for soft-deleted items and 365 days for change history, with a `dry_run` preview.
- **Linking and deletion semantics:** We explicitly chose `SET NULL` on project deletion and `CASCADE` on conversation deletion so user notes and tasks are never lost by surprise.
- **Future milestone readiness:** Added columns/tables needed by M3–M9 (`idempotency_keys`, `jobs`, `documents`, `workflows`, `memory`, `prev_hash`/`record_hash` in `record_history`) so later milestones build cleanly without breaking M2.

## 5. Definition of Done
- `assistant.db` is created inside `data_dir` with WAL mode and foreign keys enabled.
- Migrations can `upgrade()` and `downgrade()` safely without losing existing notes.
- `DataStore` provides CRUD, FTS5 search across notes/tasks/messages, history + `restore_version()`, soft/hard delete, and two-writer conflict handling.
- `list_expiring()` and `purge_expired()` preview and safely delete expired data.
- All tests in `tests/milestone-1/` and `tests/milestone-2/` pass using `tmp_path` without touching real user data.
