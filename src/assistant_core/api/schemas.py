from typing import Any

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    error: str
    detail: str
    run_id: str | None = None


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    body: str = ""
    tags: list[str] = Field(default_factory=list)


class NoteUpdate(BaseModel):
    title: str | None = None
    body: str | None = None
    expected_version: int | None = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    status: str = "todo"
    priority: int = Field(default=2, ge=1, le=3)
    due_at: str | None = None


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    status: str | None = None
    priority: int | None = Field(default=None, ge=1, le=3)
    expected_version: int | None = None


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    start_utc: str
    end_utc: str
    timezone: str = "UTC"
    description: str = ""
    recurrence_rule: str | None = None


class EventUpdate(BaseModel):
    title: str | None = None
    start_utc: str | None = None
    end_utc: str | None = None
    timezone: str | None = None
    exceptions_json: str | None = None
    expected_version: int | None = None


class FileWriteRequest(BaseModel):
    path: str = Field(min_length=1)
    content: str


class TimePhraseRequest(BaseModel):
    text: str = Field(min_length=1)
    reference_now: str
    timezone: str = "UTC"


class HookRegisterRequest(BaseModel):
    webhook_url: str = Field(min_length=1)


class RecordRead(BaseModel):
    data: dict[str, Any]
