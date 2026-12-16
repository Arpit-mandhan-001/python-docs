import json
from pathlib import Path
from typing import Any, Callable

from assistant_core.terms import utc_now_iso


class HookManager:
    """Dispatches task/event change hooks to local callbacks and records deliveries."""

    def __init__(self, data_dir: Path) -> None:
        self.deliveries_file = Path(data_dir) / "hooks" / "deliveries.jsonl"
        self.deliveries_file.parent.mkdir(parents=True, exist_ok=True)
        self._callbacks: list[tuple[str, Callable[[str, dict[str, Any]], None]]] = []
        self._webhooks: list[str] = []

    def register_callback(self, name: str, fn: Callable[[str, dict[str, Any]], None]) -> None:
        self._callbacks.append((name, fn))

    def register_webhook(self, url: str) -> None:
        if url not in self._webhooks:
            self._webhooks.append(url)

    def emit(self, event_name: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        deliveries: list[dict[str, Any]] = []
        for name, fn in self._callbacks:
            status = "delivered"
            error = ""
            try:
                fn(event_name, payload)
            except Exception as exc:
                status = "failed"
                error = str(exc)
            entry = {
                "timestamp": utc_now_iso(),
                "target": f"callback:{name}",
                "event_name": event_name,
                "payload": payload,
                "status": status,
                "error": error,
            }
            self._record_delivery(entry)
            deliveries.append(entry)

        for url in self._webhooks:
            # Record webhook intent locally without requiring outbound network in tests
            entry = {
                "timestamp": utc_now_iso(),
                "target": f"webhook:{url}",
                "event_name": event_name,
                "payload": payload,
                "status": "queued",
                "error": "",
            }
            self._record_delivery(entry)
            deliveries.append(entry)

        return deliveries

    def _record_delivery(self, entry: dict[str, Any]) -> None:
        with self.deliveries_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def list_deliveries(self) -> list[dict[str, Any]]:
        if not self.deliveries_file.exists():
            return []
        lines = self.deliveries_file.read_text(encoding="utf-8").strip().splitlines()
        return [json.loads(line) for line in lines if line.strip()]
