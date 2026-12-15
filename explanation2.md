# Milestone 2 Explanation: Data Layer

A file-by-file and function-by-function guide to the Milestone 2 implementation and the concepts used.

---

## 1. `src/assistant_core/db.py` — SQLite Connection & Transactions
- **What it does:** Opens `<data_dir>/assistant.db` with safe concurrency and crash-recovery settings.
- **Functions:**
  - `get_db_path(data_dir)`: Returns `<data_dir>/assistant.db` using `pathlib.Path`.
  - `connect_db(db_path)`: Creates parent directories, connects with `sqlite3.Row` factory, and sets `WAL` mode, `synchronous = NORMAL`, `foreign_keys = ON`, and `busy_timeout = 5000`.
  - `transaction(conn)`: Context manager that begins a transaction, commits on success, and rolls back on any exception.
- **Concepts used:** SQLite PRAGMAs, WAL journaling, atomic ACID transactions, `@contextmanager`.

---

## 2. `src/assistant_core/migrations.py` — Schema Versioning & Rollback
- **What it does:** Manages database schema changes over time (`upgrade` and `downgrade`) while preserving user data.
- **Functions:**
  - `_up_001(conn)` / `_down_001(conn)`: Creates/drops the initial tables (`projects`, `tasks`, `events`, `notes`, `conversations`, `messages`, `workflows`, `memory`, `documents`, `jobs`, `idempotency_keys`, `record_history`, `search_index` FTS5, `schema_migrations`) and indexes.
  - `_up_002(conn)` / `_down_002(conn)`: Adds `word_count` to `notes` and backfills word counts for existing notes; reverses the column in `down()`.
  - `get_current_version(conn)`: Reads the highest applied migration version from `schema_migrations`.
  - `upgrade(conn, target_version)`: Runs pending `up` migrations inside transactions and records them.
  - `downgrade(conn, target_version)`: Reverts applied migrations in reverse order inside transactions.
- **Concepts used:** Versioned schema migrations, forward data backfills, transactional DDL/DML, rollback support.

---

## 3. `src/assistant_core/repository.py` — Data-Access Layer (`DataStore`)
- **What it does:** Provides a clean Python API over SQLite so later milestones never write raw SQL. Integrates M1 `get_logger()` and `get_observer()`.
- **Classes & Helpers:**
  - `NotFoundError` & `ConflictError`: Explicit domain exceptions for missing/deleted records and concurrent edit collisions.
  - `_compute_hash(...)`: Computes a SHA-256 hash chained with `prev_hash` for tamper-evident history rows.
  - `_sanitize_fts_query(query)`: Extracts word tokens and quotes them so punctuation never breaks SQLite FTS5 `MATCH`.
  - `DataStore`:
    - `create_project`, `create_task`, `create_event`, `create_note`, `create_conversation`, `add_message`, `get_messages`, `create_workflow`, `create_memory`: Typed helpers for creating records.
    - `get_record(entity_type, record_id, include_deleted)`: Fetches a single record and enforces soft-delete visibility.
    - `update_record(entity_type, record_id, updates, expected_version, changed_by)`: Updates a record, increments `version`, writes `record_history`, and syncs FTS5.
    - `_merge_concurrent_updates(...)`: Compares changes against the `expected_version` snapshot in `record_history`; merges disjoint field edits or raises `ConflictError` if both writers edited the same field.
    - `soft_delete(...)` / `restore_deleted(...)`: Sets or clears `deleted_at` and updates FTS5 visibility.
    - `hard_delete(..., purge_history)`: Permanently removes a record (and optionally purges its `record_history`).
    - `get_history(...)` / `restore_version(...)`: Reads version history and restores any earlier snapshot as a new version.
    - `search_text(query, entity_type, limit)`: Runs full-text search via `search_index` (FTS5) across notes, tasks, and messages.
- **Concepts used:** Repository pattern, optimistic concurrency control, field-level merge, FTS5 full-text search, cryptographic hash chaining, soft vs. hard deletion.

---

## 4. `src/assistant_core/retention.py` — Data Retention & Expiry
- **What it does:** Defines how long soft-deleted records and history entries are kept and safely purges expired data.
- **Classes & Functions:**
  - `RetentionPolicy`: Dataclass holding `soft_deleted_days` (default 30) and `history_days` (default 365).
  - `list_expiring(store, policy)`: Returns a preview of all records and history rows past the retention cutoff.
  - `purge_expired(store, policy, dry_run)`: Deletes expired rows in a single transaction (or returns counts only when `dry_run=True`), tracked via `Observer`.
- **Concepts used:** Policy objects, dry-run safety pattern, UTC date arithmetic (`timedelta`).

---

## 5. `tests/milestone-2/` — Automated Tests (Isolated via `tmp_path`)
- `test_db_and_migrations.py`: Verifies WAL mode, foreign keys, transaction rollback, and `001 -> 002 -> 001` migration data preservation.
- `test_repository_and_search.py`: Verifies CRUD, `SET NULL` vs. `CASCADE` deletion rules, and FTS5 search across notes, tasks, and messages.
- `test_history_conflicts_and_retention.py`: Verifies hash-chained history + `restore_version`, disjoint merge vs. `ConflictError`, soft delete/restore, and `list_expiring` / `purge_expired`.
