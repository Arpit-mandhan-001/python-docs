from fastapi import APIRouter, Depends, Header, Query, Request

from assistant_core.api.middleware import enforce_rate_limit
from assistant_core.api.schemas import (
    EventCreate,
    EventUpdate,
    FileWriteRequest,
    HookRegisterRequest,
    NoteCreate,
    NoteUpdate,
    TaskCreate,
    TaskUpdate,
    TimePhraseRequest,
)
from assistant_core.services.assistant_service import AssistantService
from assistant_core.services.time_phrases import parse_time_phrase

router = APIRouter(prefix="/api/v1", tags=["v1"])


def get_service(request: Request) -> AssistantService:
    return request.app.state.service


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "api_version": "v1"}


# Notes
@router.post("/notes", status_code=201, dependencies=[Depends(enforce_rate_limit)])
def create_note(
    payload: NoteCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    service: AssistantService = Depends(get_service),
):
    return service.create_note(
        title=payload.title, body=payload.body, tags=payload.tags, idempotency_key=idempotency_key
    )


@router.get("/notes/{note_id}", dependencies=[Depends(enforce_rate_limit)])
def get_note(note_id: str, service: AssistantService = Depends(get_service)):
    return service.get_note(note_id)


@router.patch("/notes/{note_id}", dependencies=[Depends(enforce_rate_limit)])
def update_note(note_id: str, payload: NoteUpdate, service: AssistantService = Depends(get_service)):
    updates = payload.model_dump(exclude_none=True, exclude={"expected_version"})
    return service.update_note(note_id, updates, expected_version=payload.expected_version)


# Tasks
@router.post("/tasks", status_code=201, dependencies=[Depends(enforce_rate_limit)])
def create_task(
    payload: TaskCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    service: AssistantService = Depends(get_service),
):
    return service.create_task(
        title=payload.title,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        due_at=payload.due_at,
        idempotency_key=idempotency_key,
    )


@router.get("/tasks/{task_id}", dependencies=[Depends(enforce_rate_limit)])
def get_task(task_id: str, service: AssistantService = Depends(get_service)):
    return service.get_task(task_id)


@router.patch("/tasks/{task_id}", dependencies=[Depends(enforce_rate_limit)])
def update_task(task_id: str, payload: TaskUpdate, service: AssistantService = Depends(get_service)):
    updates = payload.model_dump(exclude_none=True, exclude={"expected_version"})
    return service.update_task(task_id, updates, expected_version=payload.expected_version)


# Calendar Events
@router.post("/events", status_code=201, dependencies=[Depends(enforce_rate_limit)])
def create_event(
    payload: EventCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    service: AssistantService = Depends(get_service),
):
    return service.create_event(
        title=payload.title,
        start_utc=payload.start_utc,
        end_utc=payload.end_utc,
        timezone=payload.timezone,
        description=payload.description,
        recurrence_rule=payload.recurrence_rule,
        idempotency_key=idempotency_key,
    )


@router.get("/events", dependencies=[Depends(enforce_rate_limit)])
def list_events(
    start_utc: str = Query(...),
    end_utc: str = Query(...),
    service: AssistantService = Depends(get_service),
):
    return service.list_calendar_occurrences(start_utc, end_utc)


@router.patch("/events/{event_id}", dependencies=[Depends(enforce_rate_limit)])
def update_event(event_id: str, payload: EventUpdate, service: AssistantService = Depends(get_service)):
    updates = payload.model_dump(exclude_none=True, exclude={"expected_version"})
    return service.update_event(event_id, updates, expected_version=payload.expected_version)


# Files (confined to WorkspaceBoundary)
@router.get("/files", dependencies=[Depends(enforce_rate_limit)])
def list_files(path: str = Query(default=""), service: AssistantService = Depends(get_service)):
    return {"files": service.list_files(path)}


@router.get("/files/read", dependencies=[Depends(enforce_rate_limit)])
def read_file(path: str = Query(...), service: AssistantService = Depends(get_service)):
    return {"path": path, "content": service.read_file(path)}


@router.post("/files/write", dependencies=[Depends(enforce_rate_limit)])
def write_file(payload: FileWriteRequest, service: AssistantService = Depends(get_service)):
    written = service.write_file(payload.path, payload.content)
    return {"path": payload.path, "saved_to": written}


# Time Phrases
@router.post("/phrases/parse", dependencies=[Depends(enforce_rate_limit)])
def parse_phrase(payload: TimePhraseRequest):
    return parse_time_phrase(payload.text, payload.reference_now, payload.timezone)


# Event Hooks
@router.post("/hooks/register", dependencies=[Depends(enforce_rate_limit)])
def register_hook(payload: HookRegisterRequest, service: AssistantService = Depends(get_service)):
    service.hooks.register_webhook(payload.webhook_url)
    return {"registered": payload.webhook_url}


@router.get("/hooks/deliveries", dependencies=[Depends(enforce_rate_limit)])
def list_hook_deliveries(service: AssistantService = Depends(get_service)):
    return {"deliveries": service.hooks.list_deliveries()}
