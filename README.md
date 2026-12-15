# Personal Backend Assistant (Milestone 1)

Foundation and Python core: multi-source settings, live reload, secret-safe logging, file-based observability, and profile seeding.

## Quick Setup

1. **Create and activate a virtual environment**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install pinned dependencies**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Set up local environment variables**
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` if you want a custom `ASSISTANT_DATA_DIR` (e.g. an external drive like `E:\assistant-data`). Never commit `.env`.

4. **Seed sample profile data**
   ```powershell
   $env:PYTHONPATH = "src"
   python -m assistant_core.seed_profile
   ```

5. **Run the test suite**
   ```powershell
   $env:PYTHONPATH = "src"
   pytest -v
   ```

## Settings Precedence (Highest to Lowest)
1. **Per-run overrides** (passed in code/CLI for a single run)
2. **Environment variables** (`ASSISTANT_*`)
3. **User config file** (`<data_dir>/settings.json` or custom config path)
4. **Built-in defaults**

## Live Reload Rule
- **Safe to reload without restart:** `log_level`, `timezone`, `max_retries`, `theme`
- **Requires restart:** `data_dir`, `app_env`, `api_key`

## Where Logs & Observability Live
- **Logs:** `<data_dir>/logs/app.jsonl` (human-readable on console, JSON lines in file)
- **Observability runs:** `<data_dir>/runs/<YYYY-MM-DD>/<run_id>.jsonl`
