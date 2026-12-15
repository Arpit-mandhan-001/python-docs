import json
import logging
import re
from pathlib import Path

from assistant_core.terms import utc_now_iso

# Catch common key/token patterns before anything hits disk or console
SECRET_PATTERN = re.compile(r"(api[_-]?key|token|secret|password)\s*[:=]\s*\S+", re.IGNORECASE)


class SecretFilter(logging.Filter):
    def __init__(self, secrets: list[str] | None = None) -> None:
        super().__init__()
        self.secrets = [s for s in (secrets or []) if s]

    def _redact(self, text: str) -> str:
        cleaned = SECRET_PATTERN.sub(r"\1=[REDACTED]", text)
        for secret in self.secrets:
            if secret in cleaned:
                cleaned = cleaned.replace(secret, "[REDACTED]")
        return cleaned

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self._redact(str(record.msg))
        if record.args:
            record.args = tuple(
                self._redact(str(a)) if isinstance(a, str) else a for a in record.args
            )
        return True


class JsonLineFormatter(logging.Formatter):
    # Machine-friendly JSON line format for log files
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": utc_now_iso(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        return json.dumps(payload, ensure_ascii=False)


def get_logger(
    name: str = "assistant",
    log_dir: Path | None = None,
    level: str = "INFO",
    secrets: list[str] | None = None,
) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    # Clear old handlers so repeated calls don't duplicate log lines
    logger.handlers.clear()

    secret_filter = SecretFilter(secrets=secrets)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    console_handler.addFilter(secret_filter)
    logger.addHandler(console_handler)

    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_dir / "app.jsonl", encoding="utf-8")
        file_handler.setFormatter(JsonLineFormatter())
        file_handler.addFilter(secret_filter)
        logger.addHandler(file_handler)

    return logger
