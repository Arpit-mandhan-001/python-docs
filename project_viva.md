# Milestone 1 Viva & Project Evaluation Guide

Use this sheet to answer any **Foundation and Python Core (M1)** evaluation or viva question—with the exact **file**, **function**, **how it works**, and **why**.

---

## 1. Deliverables Breakdown (What, How, File & Function)

### 1.1 Reproducible Setup & Secret Hygiene
- **What is done:** Anyone can clone the repo, create a `.venv`, install pinned dependencies, copy `.env.example` to `.env`, seed data, and run `pytest`.
- **How it is done:**
  - `README.md` documents the exact PowerShell commands.
  - `requirements.txt` pins `pytest==8.3.4` and `python-dotenv==1.0.1`.
  - `pyproject.toml` configures `src/` package layout and `pytest` discovery (`pythonpath = ["src"]`).
  - `.gitignore` excludes `.env`, `.venv/`, `data/`, `logs/`, `runs/`, and `__pycache__/`.
  - `.env.example` provides safe placeholder keys without real secrets.

### 1.2 Multi-Source Settings with Precedence & Clear Errors
- **What is done:** Settings load from 4 sources with a strict winner order, and any invalid value raises a clear `ConfigError`.
- **File & Functions:** `src/assistant_core/config.py`
  - `load_settings(config_path, overrides, env_file)`:
    1. **Defaults** (`development`, `./data`, `INFO`, `UTC`, `3`, `light`, `""`)
    2. **Config file** (`_read_config_file(config_path)`)
    3. **Environment variables** (`load_dotenv(dotenv_path=target_env, override=False)` + `os.getenv("ASSISTANT_*")`)
    4. **Per-run overrides** (`overrides` dict passed in code)
    - **Winner order (highest → lowest):** `overrides > env vars > config file > defaults`.
  - `Settings.validate()`: Checks `app_env`, `log_level`, `theme`, `max_retries` (0–10), `data_dir` (non-empty), and `timezone` (`ZoneInfo` / IANA format). Raises `ConfigError` naming the exact wrong field and valid options.

### 1.3 Live Reload Without Restart (Safe vs. Unsafe Rule)
- **What is done:** Safe settings update in-memory while running; dangerous settings are blocked and require a restart.
- **File & Functions:** `src/assistant_core/config.py`
  - `SAFE_RELOAD_FIELDS = {"log_level", "timezone", "max_retries", "theme"}`
  - `RESTART_ONLY_FIELDS = {"data_dir", "app_env", "api_key"}`
  - `reload_settings(current, config_path, overrides)`: Re-reads settings via `load_settings()`, raises `ConfigError("Cannot live-reload '<field>' while running; restart required.")` if any `RESTART_ONLY_FIELDS` changed, and updates `SAFE_RELOAD_FIELDS` in place.

### 1.4 User-Choosable Local Data Location & Safe Storage
- **What is done:** Users can move their data folder anywhere (e.g., an external drive) by changing `ASSISTANT_DATA_DIR` or `data_dir`.
- **File & Functions:** `src/assistant_core/storage.py`
  - `save_json(path, data)` & `save_text(path, text)`: Uses `pathlib.Path`, creates parent folders, writes UTF-8 to a `.tmp` file first, and calls `tmp_path.replace(path)` (atomic write).
  - `load_json(path)` & `load_text(path)`: Reads UTF-8 safely and backfills `schema_version = 1` on older JSON files.

### 1.5 Secret-Safe Logging
- **What is done:** Logs help debug issues without leaking passwords, tokens, or API keys.
- **File & Functions:** `src/assistant_core/logger.py`
  - `SecretFilter`:
    - `_redact(text)`: Uses `SECRET_PATTERN` regex (`api_key`, `token`, `secret`, `password` with `:` or `=`) plus explicit `secrets=[...]` to replace values with `[REDACTED]`.
    - `filter(record)`: Redacts `record.msg` and `record.args` before any handler writes them.
  - `JsonLineFormatter.format(record)`: Writes structured JSON lines (`timestamp`, `level`, `logger`, `message`) to `<data_dir>/logs/app.jsonl`.
  - `get_logger(name, log_dir, level, secrets)`: Attaches console `StreamHandler` (human-readable) + `FileHandler` (JSONL).

### 1.6 Global Observability System (No External Tools)
- **What is done:** One global `Observer` records every run's actions into a structured daily folder with a unique `run_id`.
- **File & Functions:** `src/assistant_core/observability.py`
  - `Observer(data_dir, run_id)`: Generates a unique 12-char `run_id` (`uuid.uuid4().hex[:12]`) and writes to `<data_dir>/runs/<YYYY-MM-DD>/<run_id>.jsonl`.
  - `Observer.record(action, status, duration_ms, cost, details)`: Logs UTC `timestamp`, `run_id`, `action`, `status` (`ok`/`error`/`skipped`), `duration_ms`, `cost`, and sanitized `details`.
  - `Observer.track(action, cost, details)`: `@contextmanager` using `time.perf_counter()` to automatically record `ok` or `error` + duration.
  - `_strip_secrets(details)`: Replaces values for keys in `SENSITIVE_KEYS` (`api_key`, `token`, `secret`, `password`, `authorization`) with `[REDACTED]`.
  - `get_observer()` / `reset_observer()`: Global singleton accessor and test resetter.

### 1.7 Shared Terms & Idempotent Seed Data
- **What is done:** Shared models and an idempotent seeder for all 6 files in `seed_data/`.
- **Files & Functions:**
  - `src/assistant_core/terms.py`: `SCHEMA_VERSION = 1`, `RunStatus`, `utc_now_iso()`, `NoteRecord`, `EventRecord`.
  - `src/assistant_core/seed_profile.py`: `seed_from_sample(sample_dir, data_dir, overwrite=False)` copies `SEED_FILES` (`sample/text-snippets-mixed.txt` + 5 files in `profile/`) into `data_dir`, skipping existing files unless `overwrite=True`.

### 1.8 Automated Test Suite (`pytest`)
- **Files:** `tests/conftest.py`, `tests/test_config.py`, `tests/test_logger.py`, `tests/test_observability.py`, `tests/test_storage_and_seed.py` (11 tests total, all passing).

---

## 2. Story & Real-World Situations (Issue → How It Is Solved)

| Story / Situation | What the Issue Is | How Our Code Solves It (File & Function) |
|---|---|---|
| **Priya makes a typo in one setting** (`log_level = "LOUD"` or bad `timezone`) | Without validation, the app either crashes cryptically later or silently ignores the typo. | `Settings.validate()` in `config.py` checks every field immediately on load and raises `ConfigError` naming the exact wrong setting and allowed options. |
| **Priya moves her data to an external drive** (`E:\assistant-data`) | Hardcoded relative paths break when disk space runs out and data is moved. | `data_dir` in `config.py` is configurable via `ASSISTANT_DATA_DIR` or `settings.json`; all modules use `pathlib.Path` relative to `settings.data_dir`. |
| **Late-night flight landing after midnight** | Local timestamps become ambiguous across midnight or timezones. | `utc_now_iso()` in `terms.py` stores all timestamps in UTC ISO-8601 (`datetime.now(timezone.utc)`), while `timezone` (`Asia/Kolkata`) is stored in `profile.json` / `Settings`. |
| **Editing a note on a train with spotty connection** | A crash or interrupted write mid-save can leave a half-written, corrupted JSON file. | `save_json()` and `save_text()` in `storage.py` write to a `.tmp` file first and atomically swap it via `tmp_path.replace(path)`. Works 100% offline. |
| **Pasting long text with odd characters** (`seed_data/sample/text-snippets-mixed.txt`) | Devanagari digits (`१२३४ ५६७८`), emojis (`🚆`), em-dashes, and accented letters cause `UnicodeEncodeError` or `\uXXXX` mangling on Windows. | Every file read/write in `storage.py`, `config.py`, `logger.py`, and `observability.py` explicitly uses `encoding="utf-8"` and `json.dumps(..., ensure_ascii=False)`. |
| **Colleague Tomas borrows Priya's laptop** | Plain-text keys in logs, `safe_dict()`, observability files, or Git would expose Priya's secrets. | `.gitignore` blocks `.env` & `data/`; `Settings.safe_dict()` masks `api_key` (`mask_secret()`); `SecretFilter` in `logger.py` and `_strip_secrets()` in `observability.py` replace secrets with `[REDACTED]`. |
| **Tightening a setting mid-month without restarting** | Restarting loses in-progress work; blindly reloading `data_dir` mid-run corrupts state. | `reload_settings()` in `config.py` updates `SAFE_RELOAD_FIELDS` live and blocks `RESTART_ONLY_FIELDS` with a clear `"restart required"` error. |
| **Two releases later, day-one note still has to open** | Adding new fields to models breaks older JSON files saved without those fields. | `NoteRecord`, `EventRecord`, and `save_json()` stamp `schema_version = 1`, and `load_json()` in `storage.py` backfills `schema_version = 1` for older files. |
| **Months later, a teammate clones the repo to debug a bug** | Without structured run traces, the teammate cannot tell what happened during a failing run. | `Observer` in `observability.py` groups all steps of a run by `run_id` inside `data_dir/runs/<YYYY-MM-DD>/<run_id>.jsonl` with duration, status, and errors. |
| **Running `seed_profile` more than once** | Re-seeding could duplicate entries or wipe changes Priya made to her profile. | `seed_from_sample()` in `seed_profile.py` checks `if dest.exists() and not overwrite: continue` (idempotent). |

---

## 3. "What to Notice" Checklist (Evaluator Questions)

1. **Locale, working hours, and timezone in `seed_data/profile/profile.json`:**
   - What "normal" looks like for Priya: `location: "Bengaluru, India"`, `language: "en-IN"`, `timezone: "Asia/Kolkata"`, `working_hours: Mon–Fri 10:00–18:00`, `currency: "INR"`, `number_grouping: "lakh-crore"`.
   - `Settings.validate()` validates `timezone`, and `utc_now_iso()` keeps internal storage timezone-safe.

2. **Which values in `seed_data/sample/text-snippets-mixed.txt` should NOT appear in logs or Git:**
   - Dummy API/AWS keys (`sk-FAKE-9f8e7d6c5b4a39281716`, `AKIAFAKEFAKEFAKE1234`), card numbers & CVV (`4111 1111 1111 1111`), Aadhaar (`1234 5678 9012`), PAN (`ABCDE1234F`), Passport (`Z1234567`), and IBAN (`GB82 WEST ...`).
   - `.gitignore` keeps `data/`, `logs/`, `runs/`, and `.env` out of Git; `SecretFilter` and `_strip_secrets()` redact key/token/password fields.

3. **Plausible settings & ways people change them (`settings-profiles.json` & `settings-utterances.txt`):**
   - `settings-profiles.json` defines `deep-work`, `weekend`, and `travel` modes.
   - `settings-utterances.txt` shows natural-language requests (like *"Switch to Deep Work mode"* or *"Turn on quiet hours"*) that later milestones will parse into `load_settings()` / `reload_settings()` calls.

4. **Stretch goals implemented:**
   - **Per-run overrides without editing files:** `load_settings(overrides={...})`.
   - **Logs for both people and tools:** Human-readable console logs + JSONL file (`data/logs/app.jsonl`).
   - **Easy-to-find observability & logs:** Documented in `README.md`, `EXPLANATION.md`, and stored predictably under `<data_dir>/logs/` and `<data_dir>/runs/<YYYY-MM-DD>/`.

---

## 4. Quick Viva Q&A

- **Q: Why did you choose `overrides > env > file > defaults`?**
  - *A:* Temporary per-run overrides should always win for debugging/testing; environment variables (`.env`) hold machine-specific paths and secrets; `settings.json` holds user preferences; defaults are the safe fallback.
- **Q: Why is `data_dir` NOT safe to live-reload?**
  - *A:* Changing `data_dir` mid-run would cause logs, observability runs, and saved files to split across two different folders.
- **Q: Why atomic writes (`.tmp` + `replace`) instead of `open(..., "w")`?**
  - *A:* If the process crashes or power drops mid-write, `open(..., "w")` leaves a truncated, broken JSON file. Writing to `.tmp` and replacing ensures the file is either the complete old version or the complete new version.
- **Q: Why did you isolate `tests/test_config.py` with `isolate_env`?**
  - *A:* Because `load_dotenv()` reads the developer's local `.env` in the repo root, which would override `tmp_path/settings.json` in tests. `isolate_env` runs each test in `tmp_path` with `ASSISTANT_*` cleared.
