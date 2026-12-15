import json
from pathlib import Path

from assistant_core.logger import get_logger


def test_logger_redacts_secrets_and_writes_jsonl(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    logger = get_logger("test_app", log_dir=log_dir, secrets=["super-secret-key-99"])

    logger.info("Connecting with api_key=abc123 and super-secret-key-99")

    log_file = log_dir / "app.jsonl"
    assert log_file.exists()
    line = json.loads(log_file.read_text(encoding="utf-8").strip())
    assert "abc123" not in line["message"]
    assert "super-secret-key-99" not in line["message"]
    assert "[REDACTED]" in line["message"]
