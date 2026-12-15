import json
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from assistant_core.terms import RunStatus, utc_now_iso

SENSITIVE_KEYS = {"api_key", "token", "secret", "password", "authorization"}


def _strip_secrets(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    clean: dict[str, Any] = {}
    for key, val in details.items():
        if key.lower() in SENSITIVE_KEYS:
            clean[key] = "[REDACTED]"
        else:
            clean[key] = val
    return clean


class Observer:
    """Single global component that tracks what the assistant is doing per run."""

    def __init__(self, data_dir: Path, run_id: str | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.run_id = run_id or uuid.uuid4().hex[:12]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.run_file = self.data_dir / "runs" / today / f"{self.run_id}.jsonl"
        self.run_file.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        action: str,
        status: RunStatus | str = RunStatus.OK,
        duration_ms: float = 0.0,
        cost: float = 0.0,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        status_str = status.value if isinstance(status, RunStatus) else str(status)
        entry = {
            "timestamp": utc_now_iso(),
            "run_id": self.run_id,
            "action": action,
            "status": status_str,
            "duration_ms": round(duration_ms, 2),
            "cost": cost,
            "details": _strip_secrets(details),
        }
        with self.run_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    @contextmanager
    def track(
        self,
        action: str,
        cost: float = 0.0,
        details: dict[str, Any] | None = None,
    ) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
            elapsed_ms = (time.perf_counter() - start) * 1000
            self.record(action=action, status=RunStatus.OK, duration_ms=elapsed_ms, cost=cost, details=details)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            err_details = dict(details or {})
            err_details["error"] = str(exc)
            self.record(action=action, status=RunStatus.ERROR, duration_ms=elapsed_ms, cost=cost, details=err_details)
            raise


_GLOBAL_OBSERVER: Observer | None = None


def get_observer(data_dir: Path | None = None) -> Observer:
    global _GLOBAL_OBSERVER
    if _GLOBAL_OBSERVER is None:
        _GLOBAL_OBSERVER = Observer(data_dir=data_dir or Path("./data"))
    return _GLOBAL_OBSERVER


def reset_observer(data_dir: Path | None = None, run_id: str | None = None) -> Observer:
    # Useful in tests or when starting a brand-new run
    global _GLOBAL_OBSERVER
    _GLOBAL_OBSERVER = Observer(data_dir=data_dir or Path("./data"), run_id=run_id)
    return _GLOBAL_OBSERVER
