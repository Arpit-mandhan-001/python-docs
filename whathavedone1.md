# What I Have Done (Milestone 1 Summary)

A quick checklist of everything built and verified for **Milestone 1: Foundation and Python Core**.

---

## 1. Reproducible Project Setup & Git Hygiene
- Added [README.md](README.md) with step-by-step setup instructions (`venv`, dependencies, `.env`, seeding, and `pytest`).
- Added [pyproject.toml](pyproject.toml), [pyrightconfig.json](pyrightconfig.json), and [requirements.txt](requirements.txt) for clean `src/` packaging and pinned test dependencies.
- Added [.env.example](.env.example) as a safe template and [.gitignore](.gitignore) to keep `.venv/`, `.env`, `data/`, `logs/`, and `runs/` out of Git.

## 2. Multi-Source Settings & Validation
- Built `load_settings()` in `src/assistant_core/config.py` with clear precedence:
  **Per-run overrides > Environment variables (`ASSISTANT_*`) > `settings.json` > Built-in defaults**.
- Added `Settings.validate()` (including `timezone` validation via `zoneinfo`/IANA format) so typos or bad values raise a clear `ConfigError` naming the exact wrong setting and allowed values.
- Added `mask_secret()` and `Settings.safe_dict()` so `api_key` is never exposed in plain text.

## 3. Live Reload Without Restart
- Built `reload_settings()` in `src/assistant_core/config.py` with an explicit rule:
  - **Safe to reload live:** `log_level`, `timezone`, `max_retries`, `theme`
  - **Requires restart:** `data_dir`, `app_env`, `api_key` (raises `ConfigError` if changed mid-run)

## 4. User-Choosable Data Location & Atomic Storage
- Made `data_dir` configurable via `ASSISTANT_DATA_DIR` or `settings.json` (supports moving data to an external drive).
- Built `save_json()` and `load_json()` in `src/assistant_core/storage.py` using `pathlib.Path`, UTF-8 encoding (handles emojis and special characters), atomic `.tmp` writes, and `schema_version` defaults for backward compatibility.

## 5. Secret-Safe Logging
- Built `get_logger()` in `src/assistant_core/logger.py` with human-readable console logs and machine-readable JSONL logs at `<data_dir>/logs/app.jsonl`.
- Added `SecretFilter` using regex and configured secret matching to replace API keys, tokens, and passwords with `[REDACTED]`.

## 6. Global Observability System (No External Tools)
- Built `Observer` and `get_observer()` in `src/assistant_core/observability.py` as one global component used across the project.
- Generates a unique `run_id` per run and stores structured entries (`timestamp`, `run_id`, `action`, `status`, `duration_ms`, `cost`, `details`) under `<data_dir>/runs/<YYYY-MM-DD>/<run_id>.jsonl`.
- Strips sensitive keys (`api_key`, `token`, `secret`, `password`, `authorization`) before writing.

## 7. Shared Project Terms
- Defined `SCHEMA_VERSION`, `RunStatus`, `utc_now_iso()`, `NoteRecord`, and `EventRecord` in `src/assistant_core/terms.py` using UTC timestamps for timezone/midnight safety.

## 8. Sample Profile & Idempotent Seeding
- Created 5 sample JSON files in `sample_profile/` (`settings.json`, `utterances.json`, `persona.json`, `profiles.json`, `vocabulary.json`).
- Built `seed_from_sample()` in `src/assistant_core/seed_profile.py` with **seed idempotency** (`overwrite=False` by default) so running the seed script multiple times skips existing files instead of duplicating or overwriting user edits.

## 9. Testing & Documentation
- Wrote 4 `pytest` test files in `tests/` covering config precedence/validation/reload, secret redaction, observability tracking, UTF-8/schema compatibility, and idempotent seeding.
- Wrote the one-page plan in [PLAN.md](PLAN.md) (risks, assumptions, gaps found in the brief, definition of done) and the full file-by-file walkthrough in [EXPLANATION.md](EXPLANATION.md).
