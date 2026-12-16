# Personal Backend Assistant (Milestone 3: Service Layer and Local API)

Local-first service layer and FastAPI HTTP API (`/api/v1`) over calendar, tasks, notes, and confined workspace files.

## Installing Dependencies
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Running the Local API Server
```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m assistant_core.main
```
- Binds strictly to `127.0.0.1:8000` (not exposed on Wi-Fi).
- Interactive browser docs: `http://127.0.0.1:8000/docs`
- Example payloads for every route: [routes.example.md](routes.example.md)

## API Versioning & Deprecation Plan
- Current version: `/api/v1/...` (every response includes `X-API-Version: 1`).
- When `/api/v2` is introduced, `/api/v1` will return `Deprecation: true` and `Sunset` headers for at least one milestone before removal.

## Limits & Security Defaults
- **Rate limit:** `120` requests/minute per token (`429 Too Many Requests`).
- **Max request size:** `5 MB` (`413 Payload Too Large`).
- **Workspace boundary:** Only folders in `allowed_workspaces` (default `<data_dir>/files/workspace`) are visible; anything outside returns `404 Not Found`.

## Running Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
