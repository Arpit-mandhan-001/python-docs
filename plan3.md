# Milestone 3 Plan: Service Layer and Local API

## 1. Goal
Expose calendar, tasks, notes, and confined file operations through a clean service layer (`services/`) and a local-only FastAPI HTTP API (`api/`), protected by a single local token, workspace boundaries, rate/size limits, idempotency keys, and request-level observability.

## 2. Risks
- **Path traversal or probing disallowed folders:** A caller could request `../accountant/` or `../journal/` to read or probe private files.
  - *Mitigation:* `WorkspaceBoundary` resolves paths with `Path.resolve()`, checks containment under `allowed_workspaces`, and returns `404 Not Found` to hide existence.
- **Duplicate writes on script retries:** Restarting an import script halfway could duplicate notes, tasks, or events.
  - *Mitigation:* Support `Idempotency-Key` backed by M2's `idempotency_keys` table.
- **Stale updates from old tabs:** An open browser tab could overwrite newer edits.
  - *Mitigation:* Enforce `expected_version` optimistic locking via M2, returning `409 Conflict`.
- **Network exposure on shared Wi-Fi:** Binding to `0.0.0.0` would expose the local API to others on the same network.
  - *Mitigation:* Bind strictly to `127.0.0.1` and require `api_token` on all operational endpoints.

## 3. Assumptions
- `fastapi`, `uvicorn`, and `httpx` are installed from `requirements.txt` for running the server and API tests.
- Default limits are `120 requests/minute` per token (`429`) and `5 MB` max request body (`413`), configurable in `Settings`.
- API versioning uses `/api/v1/...` with an `X-API-Version: 1` response header and a clear deprecation plan before removing old versions.

## 4. Gaps Identified in the Brief
- **Disallowed folder status code:** Decided `404 Not Found` rather than `403` so callers cannot probe whether `accountant/` or `journal/` exist.
- **Rate and payload limits:** Decided `120 req/min` and `5 MB` max body as practical defaults for local scripts.
- **Hook delivery mechanism:** Decided in-process callbacks plus local webhook registration with a persisted delivery log (`data/hooks/deliveries.jsonl`) so tests stay offline.

## 5. Definition of Done
- `services/` holds all business rules independently of FastAPI.
- `api/` exposes `/api/v1` endpoints with Swagger docs (`/docs`), token auth, rate/size limits, safe error handling, and M1 observability.
- Recurring events with exceptions, clash detection, and time-phrase parsing work across timezones.
- All M1, M2, and M3 tests pass without network access.
