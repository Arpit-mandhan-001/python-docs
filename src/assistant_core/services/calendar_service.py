import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_tz(tz_name: str) -> timezone | ZoneInfo:
    if tz_name.upper() == "UTC":
        return timezone.utc
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return timezone.utc


def _step_local_date(dt_local: datetime, freq: str) -> datetime:
    if freq == "DAILY":
        return dt_local + timedelta(days=1)
    if freq == "WEEKLY":
        return dt_local + timedelta(weeks=1)
    if freq == "MONTHLY":
        month = dt_local.month + 1
        year = dt_local.year + (month - 1) // 12
        month = ((month - 1) % 12) + 1
        day = min(dt_local.day, 28)
        return dt_local.replace(year=year, month=month, day=day)
    return dt_local + timedelta(weeks=1)


def expand_recurring_event(
    event: dict[str, Any],
    range_start_utc: str,
    range_end_utc: str,
) -> list[dict[str, Any]]:
    start_utc = _parse_iso(event["start_utc"])
    end_utc = _parse_iso(event["end_utc"])
    duration = end_utc - start_utc
    win_start = _parse_iso(range_start_utc)
    win_end = _parse_iso(range_end_utc)

    rule = event.get("recurrence_rule")
    exceptions_raw = event.get("exceptions_json") or "[]"
    exceptions: list[dict[str, Any]] = json.loads(exceptions_raw) if isinstance(exceptions_raw, str) else exceptions_raw
    exception_map = {ex.get("original_date"): ex for ex in exceptions if isinstance(ex, dict)}

    if not rule:
        if end_utc >= win_start and start_utc <= win_end:
            return [{**event, "occurrence_start_utc": start_utc.isoformat(), "occurrence_end_utc": end_utc.isoformat()}]
        return []

    freq_match = re.search(r"FREQ=(DAILY|WEEKLY|MONTHLY)", rule.upper())
    freq = freq_match.group(1) if freq_match else "WEEKLY"
    tz = _get_tz(event.get("timezone", "UTC"))
    local_cursor = start_utc.astimezone(tz)

    occurrences: list[dict[str, Any]] = []
    for _ in range(100):
        occ_start = local_cursor.astimezone(timezone.utc)
        if occ_start > win_end:
            break
        date_key = local_cursor.strftime("%Y-%m-%d")
        ex = exception_map.get(date_key)

        if ex and ex.get("cancelled"):
            local_cursor = _step_local_date(local_cursor, freq)
            continue
        if ex and ex.get("moved_start_utc"):
            occ_start = _parse_iso(ex["moved_start_utc"])
            occ_end = _parse_iso(ex["moved_end_utc"]) if ex.get("moved_end_utc") else occ_start + duration
        else:
            occ_end = occ_start + duration

        if occ_end >= win_start and occ_start <= win_end:
            occurrences.append(
                {
                    **event,
                    "occurrence_start_utc": occ_start.isoformat(),
                    "occurrence_end_utc": occ_end.isoformat(),
                }
            )
        local_cursor = _step_local_date(local_cursor, freq)

    return occurrences


def detect_clashes(occurrences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Return overlapping event pairs (ignoring all-day informational entries if desired)
    clashes: list[dict[str, Any]] = []
    parsed = [
        (occ, _parse_iso(occ["occurrence_start_utc"]), _parse_iso(occ["occurrence_end_utc"]))
        for occ in occurrences
    ]
    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            occ_a, s_a, e_a = parsed[i]
            occ_b, s_b, e_b = parsed[j]
            if s_a < e_b and s_b < e_a:
                clashes.append(
                    {
                        "event_a": occ_a.get("id"),
                        "event_b": occ_b.get("id"),
                        "title_a": occ_a.get("title"),
                        "title_b": occ_b.get("title"),
                        "overlap_start_utc": max(s_a, s_b).isoformat(),
                        "overlap_end_utc": min(e_a, e_b).isoformat(),
                    }
                )
    return clashes


def parse_ics_events(ics_text: str) -> list[dict[str, Any]]:
    # Lightweight VEVENT parser for partner calendar exports
    events: list[dict[str, Any]] = []
    blocks = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", ics_text, flags=re.DOTALL)
    for idx, block in enumerate(blocks, start=1):
        summary = re.search(r"SUMMARY:(.*)", block)
        dtstart = re.search(r"DTSTART(?:;TZID=([^:]+))?:(\d{8}T\d{6}Z?)", block)
        dtend = re.search(r"DTEND(?:;TZID=([^:]+))?:(\d{8}T\d{6}Z?)", block)
        if not dtstart or not dtend:
            continue
        tz_name = dtstart.group(1) or "UTC"
        tz = _get_tz(tz_name)
        s_raw = dtstart.group(2).rstrip("Z")
        e_raw = dtend.group(2).rstrip("Z")
        s_dt = datetime.strptime(s_raw, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc if dtstart.group(2).endswith("Z") else tz)
        e_dt = datetime.strptime(e_raw, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc if dtend.group(2).endswith("Z") else tz)
        events.append(
            {
                "title": summary.group(1).strip() if summary else f"Imported Event {idx}",
                "start_utc": s_dt.astimezone(timezone.utc).isoformat(),
                "end_utc": e_dt.astimezone(timezone.utc).isoformat(),
                "timezone": tz_name,
            }
        )
    return events
