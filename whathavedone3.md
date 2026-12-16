# What I Have Done (Milestone 3 Summary)

Checklist of everything built for **Milestone 3: Service Layer and Local API**.

---

## 1. Protocol-Independent Service Layer (`src/assistant_core/services/`)
- Built `AssistantService` holding application rules for notes, tasks, calendar events, and files, backed by M2 `DataStore`.
- Implemented `Idempotency-Key` support using M2's `idempotency_keys` table so retried writes never duplicate records or hooks.

## 2. Strict Workspace Access Boundary (`services/boundaries.py`)
- Confined all file listing, reading, and writing to `allowed_workspaces` (`workspace/`).
- Disallowed sibling folders (`workspace-old/`, `accountant/`, `journal/`) and traversal paths return `404 Not Found` (`BoundaryNotFoundError`) so callers cannot probe them.
- Verified support for spaces, accents (`café-reservation.txt`), non-Latin names (`केरल सूची.txt`), and hidden files (`.hidden-settings`).

## 3. Recurring Events, Exceptions, Clashes & Time Phrases
- Built `expand_recurring_event()` supporting `DAILY`/`WEEKLY`/`MONTHLY` rules, timezone conversion, and `exceptions_json` (moved or cancelled single occurrences).
- Added `detect_clashes()` for overlapping events and `parse_ics_events()` for `.ics` imports.
- Added `parse_time_phrase()` tested against `seed_data/phrases/time-phrases.json`.

## 4. Event Hooks & Delivery Log (`services/hooks.py`)
- Built `HookManager` firing `task.created`, `task.updated`, `task.completed`, `event.created`, and `event.updated` to callbacks/webhooks and logging deliveries to `data/hooks/deliveries.jsonl`.

## 5. Local FastAPI API (`src/assistant_core/api/`)
- Exposed `/api/v1/...` routes with Pydantic schemas and `/docs` Swagger UI, bound strictly to `127.0.0.1:8000`.
- Added sliding-window rate limiting (`120 req/min` -> `429`), request size limit (`5 MB` -> `413`), safe error handlers (`404`, `409`, `422`, `500`), and request-level M1 `Observer` tracking (`X-Run-Id`).

## 6. Tests & Documentation
- Added `tests/milestone-3/` (`test_boundaries_and_files.py`, `test_calendar_and_phrases.py`, `test_service_and_hooks.py`, `test_api_v1.py`).
- Added [plan3.md](plan3.md), [explanation3.md](explanation3.md), [readme3.md](readme3.md), and [whathavedone3.md](whathavedone3.md).
