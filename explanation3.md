# Milestone 3 Explanation: Service Layer and Local API

A file-by-file and function-by-function guide to Milestone 3.

---

## 1. `src/assistant_core/services/` — Application Service Layer (Protocol-Independent)

### `services/errors.py`
- Defines domain exceptions (`ValidationError`, `UnauthorizedError`, `BoundaryNotFoundError`, `RateLimitError`, `PayloadTooLargeError`) separate from HTTP status codes.

### `services/boundaries.py`
- `WorkspaceBoundary`:
  - `resolve_path(raw_path)`: Resolves paths strictly with `Path.resolve()` and verifies containment inside `allowed_roots`. Raises `BoundaryNotFoundError` (`404`) for anything outside.
  - `list_files(rel_dir)`, `read_file(rel_path)`, `write_file(rel_path, content)`: Confined file operations supporting UTF-8, non-Latin names, spaces, accents, and hidden files.

### `services/calendar_service.py`
- `expand_recurring_event(event, range_start_utc, range_end_utc)`: Expands `DAILY`/`WEEKLY`/`MONTHLY` recurrences in the event's local timezone and applies `exceptions_json` (moved or cancelled single occurrences).
- `detect_clashes(occurrences)`: Finds overlapping event pairs.
- `parse_ics_events(ics_text)`: Parses `.ics` `VEVENT` blocks into UTC-normalized event dicts.

### `services/time_phrases.py`
- `parse_time_phrase(text, reference_now, timezone_name)`: Resolves human phrases (`"today at 5pm"`, `"tomorrow morning"`, `"next Friday at 10:00"`, `"in 2 hours"`) into local and UTC ISO timestamps.

### `services/hooks.py`
- `HookManager`:
  - `register_callback(name, fn)` / `register_webhook(url)`: Registers local listeners.
  - `emit(event_name, payload)`: Runs callbacks, queues webhook intents, and logs every delivery to `<data_dir>/hooks/deliveries.jsonl`.
  - `list_deliveries()`: Returns the recorded hook delivery log.

### `services/assistant_service.py`
- `AssistantService`: Unified CRUD for notes, tasks, events, and files using M2's `DataStore`, `idempotency_keys` (`_run_idempotent`), `expected_version`, and `HookManager`.

---

## 2. `src/assistant_core/api/` — Local FastAPI Layer

### `api/schemas.py`
- Pydantic models separating Create, Update, and Read payloads (`NoteCreate`, `NoteUpdate`, `TaskCreate`, `TaskUpdate`, `EventCreate`, `EventUpdate`, `FileWriteRequest`, `TimePhraseRequest`, `HookRegisterRequest`).

### `api/middleware.py`
- `InMemoryRateLimiter`: Sliding-window per-caller limiter (`120 req/min` default -> `429`).
- `enforce_rate_limit(...)`: Applies the per-caller rate limit on operational routes.
- `request_guard_and_observability(...)`: Enforces `max_request_bytes` (`5 MB` -> `413`), adds `X-API-Version: 1` and `X-Run-Id`, and records every request in M1's `Observer`.
- `register_exception_handlers(app)`: Maps domain errors to safe JSON errors (`404`, `409`, `422`, `500`) without leaking stack traces.

### `api/v1_routes.py` & `api/app.py`
- Versioned `/api/v1/...` routes for health, notes, tasks, events, files, phrases, and hooks.
- `create_app(...)` wires `Settings`, `DataStore`, `WorkspaceBoundary`, `HookManager`, and `AssistantService`.
- `run_server()` binds strictly to `127.0.0.1:8000`.
