# Codebase Explanation (Milestone 1)

A simple file-by-file, function-by-function guide to what each file does and which Python/engineering concepts it uses.

---

## 1. Core Package (`src/assistant_core/`)

### `src/assistant_core/__init__.py`
- **What it does:** Exposes the main classes and functions of `assistant_core` in one place so other modules can import directly from `assistant_core`.
- **Exports (`__all__`):** `ConfigError`, `RunStatus`, `SCHEMA_VERSION`, `Settings`, `get_logger`, `get_observer`, `load_settings`, `reload_settings`, `reset_observer`.
- **Concepts used:** Python package initialization, explicit public API (`__all__`).

---

### `src/assistant_core/terms.py`
- **What it does:** Holds shared constants, enums, and data models used across the whole project so every module speaks the same language.
- **Functions & Classes:**
  - `RunStatus` (`Enum`): Standard run states (`ok`, `error`, `skipped`).
  - `utc_now_iso()`: Returns the current UTC timestamp in ISO-8601 format so late-night/midnight events stay consistent across timezones.
  - `NoteRecord` (`@dataclass`): Standard shape for a saved note (`note_id`, `title`, `body`, `created_at`, `schema_version`).
  - `EventRecord` (`@dataclass`): Standard shape for a scheduled event (`event_id`, `title`, `start_utc`, `end_utc`, `schema_version`).
- **Concepts used:** `enum.Enum` + `str` inheritance, `dataclasses`, `field(default_factory=...)`, timezone-aware `datetime` (UTC), schema versioning (`SCHEMA_VERSION = 1`).

---

### `src/assistant_core/config.py`
- **What it does:** Loads settings from multiple sources in priority order, validates them with clear error messages, masks secrets, and allows safe live-reloading without restarting.
- **Functions & Classes:**
  - `ConfigError` (`ValueError`): Custom exception raised when a setting has a bad value or an unsafe live reload is attempted.
  - `mask_secret(value)`: Hides all but the last 4 characters of a secret string with `*`.
  - `Settings` (`@dataclass`): Holds `app_env`, `data_dir`, `log_level`, `timezone`, `max_retries`, `theme`, and `api_key`.
    - `Settings.validate()`: Checks every setting (including `timezone` via `zoneinfo`/IANA format) and raises `ConfigError` naming the exact wrong setting and valid options.
    - `Settings.safe_dict()`: Returns a dictionary of settings with `api_key` masked.
  - `_read_config_file(config_path)`: Reads a JSON config file using UTF-8 and raises `ConfigError` if the JSON is broken or not an object.
  - `load_settings(config_path, overrides, env_file)`: Uses `python-dotenv` (`load_dotenv(..., override=False)`) to load `.env`, merges settings in strict precedence (`overrides > env vars > config file > defaults`), converts types, and validates.
  - `reload_settings(current, config_path, overrides)`: Updates `SAFE_RELOAD_FIELDS` (`log_level`, `timezone`, `max_retries`, `theme`) in-place without restart, and raises `ConfigError` if `RESTART_ONLY_FIELDS` (`data_dir`, `app_env`, `api_key`) changed.
- **Concepts used:** Configuration precedence, custom exceptions, `dataclasses`, `pathlib.Path`, `os.getenv`, type conversion & validation, secret masking, hot-reload safety rules.

---

### `src/assistant_core/storage.py`
- **What it does:** Reads and writes JSON and plain-text files safely using UTF-8 encoding, atomic writes, and schema version compatibility.
- **Functions:**
  - `save_json(path, data)`: Creates parent folders if missing, stamps `schema_version`, writes to a `.tmp` file first, and atomically replaces the target file so interrupted writes don't corrupt data.
  - `save_text(path, text)`: Writes UTF-8 plain text to a `.tmp` file first and atomically replaces the target file.
  - `load_text(path)`: Reads a UTF-8 plain-text file.
  - `load_json(path)`: Reads a UTF-8 JSON file, verifies it is a JSON object, and fills in `schema_version = 1` if missing from older files.
- **Concepts used:** `pathlib.Path`, UTF-8 encoding (handles emojis/Devanagari/odd characters), atomic file replacement (`tmp_path.replace(path)`), backward-compatible schema versioning.

---

### `src/assistant_core/logger.py`
- **What it does:** Sets up application logging to both the console (human-readable) and a file (machine-readable JSON lines) while automatically redacting secrets.
- **Functions & Classes:**
  - `SecretFilter` (`logging.Filter`):
    - `_redact(text)`: Uses regex (`SECRET_PATTERN`) and known secret strings to replace keys/tokens/passwords with `[REDACTED]`.
    - `filter(record)`: Redacts `record.msg` and `record.args` before any log handler prints or writes them.
  - `JsonLineFormatter` (`logging.Formatter`):
    - `format(record)`: Converts a log record into a single JSON line (`timestamp`, `level`, `logger`, `message`).
  - `get_logger(name, log_dir, level, secrets)`: Creates/configures a logger with a console `StreamHandler` and optional `FileHandler` (`<log_dir>/app.jsonl`), clearing old handlers first to avoid duplicate lines.
- **Concepts used:** Python `logging` module, `logging.Filter`, `logging.Formatter`, regular expressions (`re`), JSON Lines (`.jsonl`), secret redaction.

---

### `src/assistant_core/observability.py`
- **What it does:** Provides one global `Observer` component that records every action in a structured per-run file (`<data_dir>/runs/<YYYY-MM-DD>/<run_id>.jsonl`) without storing secrets or using external tools.
- **Functions & Classes:**
  - `_strip_secrets(details)`: Replaces values for sensitive keys (`api_key`, `token`, `secret`, `password`, `authorization`) with `[REDACTED]`.
  - `Observer`:
    - `__init__(data_dir, run_id)`: Generates a unique `run_id` and sets up the daily run file path.
    - `record(action, status, duration_ms, cost, details)`: Appends one structured JSONL entry with timestamp, `run_id`, status, duration, cost, and sanitized details.
    - `track(action, cost, details)`: Context manager (`with obs.track(...):`) that times the wrapped block and logs `ok` or `error` automatically.
  - `get_observer(data_dir)`: Returns the single global `Observer` instance (singleton).
  - `reset_observer(data_dir, run_id)`: Replaces the global `Observer` instance (useful in tests or starting a fresh run).
- **Concepts used:** Singleton pattern (`_GLOBAL_OBSERVER`), `@contextmanager`, `time.perf_counter()` for accurate timing, `uuid` for unique run IDs, JSONL telemetry.

---

### `src/assistant_core/seed_profile.py`
- **What it does:** Copies the 6 starter files from `seed_data/` into `<data_dir>/` idempotently, while logging and tracking the run.
- **Functions:**
  - `seed_from_sample(sample_dir, data_dir, overwrite=False)`: Loops through `SEED_FILES`, skips files that already exist in `data_dir` (unless `overwrite=True`), and saves new `.json` or `.txt` files atomically using `save_json()` / `save_text()`.
  - `main()`: Loads settings and runs `seed_from_sample()` from `seed_data/` into `settings.data_dir`.
- **Concepts used:** Idempotency (safe to run multiple times without duplicating or overwriting user edits), `pathlib.Path`, integrating `config`, `logger`, `observability`, and `storage`.

---

## 2. Seed Data (`seed_data/`)

- `sample/text-snippets-mixed.txt` — Mixed text snippets (phone numbers, emails, dummy keys, Devanagari digits, IBAN, codenames) for testing.
- `profile/settings-utterances.txt` — Natural-language user utterances for changing assistant settings.
- `profile/personas.json` — Preset and custom assistant personas (`executive-assistant`, `tutor`, `terse-analyst`).
- `profile/profile.json` — User profile details (`title`, `organization`, `location`, `timezone`, `working_hours`, `locale_formats`, `communication_style`).
- `profile/settings-profiles.json` — Mode presets (`deep-work`, `weekend`, `travel`) with quiet hours and notification rules.
- `profile/vocabulary.json` — Custom user shorthand terms (`Orion`, `the pilot`, `SteerCo`, `Dee`, `MAPE`, `Helio`).
- **Concepts used:** Structured JSON and text seed data, separation of sample seed data from live user data.

---

## 3. Automated Tests (`tests/`)

- `tests/conftest.py` — Adds `src/` to `sys.path` so `pytest` can import `assistant_core` cleanly. *(Concept: pytest configuration & `sys.path`)*
- `tests/test_config.py` — Tests settings precedence (`overrides > env > file`), clear error on invalid values, safe vs. unsafe live reload, and API key masking. *(Concept: `pytest.raises`, `monkeypatch`, `tmp_path`)*
- `tests/test_logger.py` — Tests secret redaction and JSONL log file output. *(Concept: unit testing side effects in temp directories)*
- `tests/test_observability.py` — Tests unique `run_id` file creation, secret stripping, and `ok`/`error` status recording via `track()`. *(Concept: context manager & exception testing)*
- `tests/test_storage_and_seed.py` — Tests UTF-8 odd characters/Devanagari/emojis, missing `schema_version` backward compatibility, and idempotent seeding of all 6 `seed_data/` files. *(Concept: regression & idempotency testing)*

---

## 4. Project Setup & Planning Files (Root)

- `PLAN.md` — One-page Milestone 1 plan (goal, risks, assumptions, gaps found in the brief, definition of done).
- `README.md` — Step-by-step setup instructions, settings precedence, live-reload rules, and log/observability paths.
- `pyproject.toml` — Modern Python packaging layout (`src/` discovery) and `pytest` config.
- `pyrightconfig.json` — Tells VS Code / Pylance to look inside `src/` for imports.
- `requirements.txt` — Pinned test dependency (`pytest==8.3.4`).
- `.env.example` — Template for local environment variables without real secrets.
- `.gitignore` — Keeps `.venv/`, `.env`, `data/`, `logs/`, and `runs/` out of Git.
