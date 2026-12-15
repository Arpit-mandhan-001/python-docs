from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

SCHEMA_VERSION = 1


class RunStatus(str, Enum):
    OK = "ok"
    ERROR = "error"
    SKIPPED = "skipped"


def utc_now_iso() -> str:
    # Always store timestamps in UTC so midnight crossings stay consistent
    return datetime.now(timezone.utc).isoformat()


@dataclass
class NoteRecord:
    note_id: str
    title: str
    body: str
    created_at: str = field(default_factory=utc_now_iso)
    schema_version: int = SCHEMA_VERSION


@dataclass
class EventRecord:
    event_id: str
    title: str
    start_utc: str
    end_utc: str
    schema_version: int = SCHEMA_VERSION
