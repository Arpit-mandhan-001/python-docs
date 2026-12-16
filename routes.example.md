# API Routes & Example Inputs (`http://127.0.0.1:8000`)

All routes are local-only (`/api/v1`) and can also be tested interactively at `http://127.0.0.1:8000/docs`.

---

## 1. Health Check
- **GET** `/api/v1/health`
- **Input:** None

---

## 2. Notes

### Create Note
- **POST** `/api/v1/notes`
- **Optional Header:** `Idempotency-Key: note-req-001`
- **Body (JSON):**
```json
{
  "title": "Project Alpha Kickoff",
  "body": "Warehouse migration to Orion starts Monday.",
  "tags": ["alpha", "orion"]
}
```

### Get Note
- **GET** `/api/v1/notes/{note_id}`
- **Path param:** `note_id` (e.g., `note-001` or the `id` returned from Create Note)

### Update Note
- **PATCH** `/api/v1/notes/{note_id}`
- **Body (JSON):**
```json
{
  "title": "Project Alpha Kickoff (Updated)",
  "body": "Warehouse migration to Orion starts Tuesday.",
  "expected_version": 1
}
```

---

## 3. Tasks

### Create Task
- **POST** `/api/v1/tasks`
- **Optional Header:** `Idempotency-Key: task-req-001`
- **Body (JSON):**
```json
{
  "title": "Prepare SteerCo deck",
  "description": "Add Orion budget summary",
  "status": "todo",
  "priority": 1,
  "due_at": "2026-03-10T17:00:00+05:30"
}
```

### Get Task
- **GET** `/api/v1/tasks/{task_id}`
- **Path param:** `task_id` (e.g., `task-001`)

### Update Task
- **PATCH** `/api/v1/tasks/{task_id}`
- **Body (JSON):**
```json
{
  "status": "done",
  "expected_version": 1
}
```

---

## 4. Calendar Events

### Create Event
- **POST** `/api/v1/events`
- **Optional Header:** `Idempotency-Key: evt-req-001`
- **Body (JSON):**
```json
{
  "title": "Weekly Beacon Sync",
  "start_utc": "2026-03-04T04:30:00Z",
  "end_utc": "2026-03-04T05:30:00Z",
  "timezone": "Asia/Kolkata",
  "description": "Weekly client sync",
  "recurrence_rule": "FREQ=WEEKLY"
}
```

### List Calendar Occurrences & Clashes
- **GET** `/api/v1/events?start_utc=2026-03-01T00:00:00Z&end_utc=2026-03-31T23:59:59Z`
- **Query params:**
  - `start_utc`: `2026-03-01T00:00:00Z`
  - `end_utc`: `2026-03-31T23:59:59Z`

### Update Event (or Add Recurrence Exception)
- **PATCH** `/api/v1/events/{event_id}`
- **Body (JSON):**
```json
{
  "title": "Weekly Beacon Sync (Moved)",
  "exceptions_json": "[{\"original_date\": \"2026-03-11\", \"moved_start_utc\": \"2026-03-12T06:00:00Z\", \"moved_end_utc\": \"2026-03-12T07:00:00Z\"}]",
  "expected_version": 1
}
```

---

## 5. Workspace Files (Confined to `workspace/`)

### List Files
- **GET** `/api/v1/files`
- **Optional Query param:** `path` (e.g., `trip` or leave empty for all workspace files)

### Read File
- **GET** `/api/v1/files/read?path=trip/café-reservation.txt`
- **Query param:** `path` (relative to `workspace/`; paths like `../accountant/bank-statement-sample.txt` return `404`)

### Write File
- **POST** `/api/v1/files/write`
- **Body (JSON):**
```json
{
  "path": "projects/alpha/notes.txt",
  "content": "Saved inside the allowed workspace."
}
```

---

## 6. Time Phrase Parser
- **POST** `/api/v1/phrases/parse`
- **Body (JSON):**
```json
{
  "text": "tomorrow morning",
  "reference_now": "2026-03-04T09:30:00+05:30",
  "timezone": "Asia/Kolkata"
}
```

---

## 7. Event Hooks

### Register Local Webhook
- **POST** `/api/v1/hooks/register`
- **Body (JSON):**
```json
{
  "webhook_url": "http://127.0.0.1:9000/hook"
}
```

### List Hook Deliveries
- **GET** `/api/v1/hooks/deliveries`
- **Input:** None
