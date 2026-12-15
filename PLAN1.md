# Milestone 1 Plan: Foundation and Python Core

## 1. Goal
Build a clean, reproducible Python foundation for the Personal Backend Assistant with multi-source settings, live reload rules, secret-safe logging, a file-based observability system, shared data models, and a working `pytest` suite.

## 2. Risks
- **Secret leaks:** API keys or tokens accidentally written to logs, observability files, or committed to Git.
  - *Mitigation:* Add `.env` and `data/` to `.gitignore`, and filter/mask sensitive keys in both the logger and observability recorder.
- **Corrupted local data:** Spotty connections or sudden exits during a file write can leave half-written JSON.
  - *Mitigation:* Write to a temporary `.tmp` file first and atomically replace the target file using UTF-8 encoding.
- **Unsafe live reloads:** Changing `data_dir` or `api_key` mid-run could split data across folders or break active connections.
  - *Mitigation:* Maintain an explicit allowlist of safe-to-reload settings and reject unsafe changes until restart.
- **Schema drift:** Future updates might break notes or profiles saved on day one.
  - *Mitigation:* Stamp every saved JSON record with `schema_version` and provide defaults when reading older files.

## 3. Assumptions
- Python 3.10+ is used with standard library modules (`json`, `logging`, `pathlib`, `dataclasses`, `datetime`, `uuid`, `re`) plus `pytest` for testing.
- All timestamps are stored in UTC ISO-8601 format so late-night/midnight-crossing events stay consistent across timezones.
- Local data defaults to `./data` in the project root unless overridden by `ASSISTANT_DATA_DIR` or user `settings.json`.
- Cost in observability entries defaults to `0.0` for local non-LLM actions.

## 4. Gaps Identified in the Brief
- **Exact precedence order:** The brief does not dictate which settings source wins; we define: `per-run override > environment variables > settings.json > defaults`.
- **Safe vs. unsafe reload list:** The brief asks for a rule without listing fields; we define `log_level`, `timezone`, `max_retries`, and `theme` as safe, and `data_dir`, `app_env`, and `api_key` as restart-only.
- **Log & observability retention:** No rotation or cleanup policy is specified; for M1 we store daily folders under `data_dir/runs/YYYY-MM-DD/` and append to `data_dir/logs/app.jsonl`.
- **Profile seeding format:** The exact structure for `seed_data/` is unspecified; we standardize on `seed_data/sample/text-snippets-mixed.txt` and 5 files under `seed_data/profile/` (`settings-utterances.txt`, `personas.json`, `profile.json`, `settings-profiles.json`, `vocabulary.json`), seeded idempotently.

## 5. Definition of Done
- A fresh clone can be set up and tested by following `README.md`.
- `.gitignore` blocks `.env`, local data, and logs from Git.
- Settings load from multiple sources with clear validation errors on typos.
- Safe settings reload at runtime without restart; unsafe ones are rejected.
- Logger and global observability system record structured entries with `run_id`, timestamp, duration, cost, and status, with zero secrets exposed.
- `seed_profile.py` idempotently seeds all 6 `seed_data/` files into `data_dir`.
- All `pytest` tests pass.
