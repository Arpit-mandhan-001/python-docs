import json
from pathlib import Path

from assistant_core.services.calendar_service import detect_clashes, expand_recurring_event, parse_ics_events
from assistant_core.services.time_phrases import parse_time_phrase


def test_recurring_event_with_moved_and_cancelled_exceptions() -> None:
    weekly = {
        "id": "evt-weekly",
        "title": "Team Sync",
        "start_utc": "2026-03-04T04:30:00Z",
        "end_utc": "2026-03-04T05:30:00Z",
        "timezone": "Asia/Kolkata",
        "recurrence_rule": "FREQ=WEEKLY",
        "exceptions_json": json.dumps([
            {"original_date": "2026-03-11", "moved_start_utc": "2026-03-12T06:00:00Z", "moved_end_utc": "2026-03-12T07:00:00Z"},
            {"original_date": "2026-03-18", "cancelled": True},
        ]),
    }

    occurrences = expand_recurring_event(weekly, "2026-03-01T00:00:00Z", "2026-03-25T23:59:59Z")
    starts = [o["occurrence_start_utc"] for o in occurrences]

    assert "2026-03-04T04:30:00+00:00" in starts
    assert "2026-03-12T06:00:00+00:00" in starts
    assert all("2026-03-18" not in s for s in starts)
    assert len(occurrences) == 3


def test_clash_detection_and_ics_import() -> None:
    ics = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:Partner Review
DTSTART:20260304T050000Z
DTEND:20260304T060000Z
END:VEVENT
END:VCALENDAR"""
    imported = parse_ics_events(ics)
    assert len(imported) == 1
    assert imported[0]["title"] == "Partner Review"

    clashes = detect_clashes([
        {"id": "e1", "title": "A", "occurrence_start_utc": "2026-03-04T04:30:00+00:00", "occurrence_end_utc": "2026-03-04T05:30:00+00:00"},
        {"id": "e2", "title": "B", "occurrence_start_utc": "2026-03-04T05:00:00+00:00", "occurrence_end_utc": "2026-03-04T06:00:00+00:00"},
    ])
    assert len(clashes) == 1
    assert clashes[0]["event_a"] == "e1"


def test_time_phrases_from_seed_file() -> None:
    phrases_path = Path(__file__).resolve().parents[2] / "seed_data" / "phrases" / "time-phrases.json"
    data = json.loads(phrases_path.read_text(encoding="utf-8"))

    resolved = [parse_time_phrase(p["text"], data["reference_now"], data["timezone"]) for p in data["phrases"]]
    assert resolved[0]["resolved_local"].startswith("2026-03-04T17:00:00")
    assert resolved[1]["resolved_local"].startswith("2026-03-05T09:00:00")
    assert resolved[2]["resolved_local"].startswith("2026-03-06T10:00:00")
    assert resolved[3]["resolved_local"].startswith("2026-03-04T11:30:00")
