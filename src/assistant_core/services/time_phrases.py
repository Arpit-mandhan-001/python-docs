import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _resolve_tz(tz_name: str) -> timezone | ZoneInfo:
    if tz_name.upper() == "UTC":
        return timezone.utc
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if tz_name == "Asia/Kolkata":
            return timezone(timedelta(hours=5, minutes=30))
        return timezone.utc


def _parse_time_part(raw_time: str) -> tuple[int, int]:
    match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", raw_time.lower())
    if not match:
        return 9, 0
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    ampm = match.group(3)
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    return hour, minute


def parse_time_phrase(text: str, reference_now: str, timezone_name: str = "UTC") -> dict[str, str]:
    # Resolve human date phrases relative to reference_now and return UTC + local ISO
    tz = _resolve_tz(timezone_name)
    ref = datetime.fromisoformat(reference_now)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=tz)
    else:
        ref = ref.astimezone(tz)

    lower = text.lower().strip()
    target = ref

    if lower.startswith("in "):
        m = re.search(r"in\s+(\d+)\s+(minute|minutes|hour|hours|day|days)", lower)
        if m:
            val = int(m.group(1))
            unit = m.group(2)
            if "minute" in unit:
                target = ref + timedelta(minutes=val)
            elif "hour" in unit:
                target = ref + timedelta(hours=val)
            else:
                target = ref + timedelta(days=val)
    elif "tomorrow" in lower:
        base = ref + timedelta(days=1)
        if "morning" in lower:
            target = base.replace(hour=9, minute=0, second=0, microsecond=0)
        elif "at " in lower:
            h, m = _parse_time_part(lower.split("at ", 1)[1])
            target = base.replace(hour=h, minute=m, second=0, microsecond=0)
        else:
            target = base.replace(hour=9, minute=0, second=0, microsecond=0)
    elif "today" in lower and "at " in lower:
        h, m = _parse_time_part(lower.split("at ", 1)[1])
        target = ref.replace(hour=h, minute=m, second=0, microsecond=0)
    elif "next " in lower:
        weekdays = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
        for name, wd in weekdays.items():
            if name in lower:
                days_ahead = (wd - ref.weekday()) % 7
                if days_ahead == 0:
                    days_ahead = 7
                base = ref + timedelta(days=days_ahead)
                h, m = _parse_time_part(lower.split("at ", 1)[1]) if "at " in lower else (9, 0)
                target = base.replace(hour=h, minute=m, second=0, microsecond=0)
                break

    return {
        "phrase": text,
        "resolved_local": target.isoformat(),
        "resolved_utc": target.astimezone(timezone.utc).isoformat(),
    }
