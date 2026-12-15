import json
from pathlib import Path

import pytest

from assistant_core.config import ConfigError, load_settings, reload_settings


@pytest.fixture(autouse=True)
def isolate_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Keep tests independent from the developer's local .env or shell variables
    monkeypatch.chdir(tmp_path)
    for key in (
        "ASSISTANT_APP_ENV",
        "ASSISTANT_DATA_DIR",
        "ASSISTANT_LOG_LEVEL",
        "ASSISTANT_TIMEZONE",
        "ASSISTANT_MAX_RETRIES",
        "ASSISTANT_THEME",
        "ASSISTANT_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)


def test_precedence_override_beats_env_and_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "settings.json"
    cfg.write_text(json.dumps({"log_level": "WARNING", "theme": "dark"}), encoding="utf-8")
    monkeypatch.setenv("ASSISTANT_LOG_LEVEL", "ERROR")

    settings = load_settings(config_path=cfg, overrides={"log_level": "DEBUG"})

    assert settings.log_level == "DEBUG"
    assert settings.theme == "dark"


def test_invalid_setting_gives_clear_error(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.json"
    cfg.write_text(json.dumps({"log_level": "LOUD"}), encoding="utf-8")

    with pytest.raises(ConfigError, match="log_level"):
        load_settings(config_path=cfg)


def test_live_reload_safe_setting_updates_without_restart(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.json"
    cfg.write_text(json.dumps({"log_level": "INFO", "max_retries": 2}), encoding="utf-8")
    current = load_settings(config_path=cfg)

    cfg.write_text(json.dumps({"log_level": "DEBUG", "max_retries": 5}), encoding="utf-8")
    updated = reload_settings(current, config_path=cfg)

    assert updated.log_level == "DEBUG"
    assert updated.max_retries == 5


def test_live_reload_rejects_unsafe_data_dir_change(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.json"
    cfg.write_text(json.dumps({"data_dir": str(tmp_path / "one")}), encoding="utf-8")
    current = load_settings(config_path=cfg)

    cfg.write_text(json.dumps({"data_dir": str(tmp_path / "two")}), encoding="utf-8")
    with pytest.raises(ConfigError, match="restart required"):
        reload_settings(current, config_path=cfg)


def test_safe_dict_masks_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASSISTANT_API_KEY", "sk-secret-123456")
    settings = load_settings()

    dumped = settings.safe_dict()
    assert "sk-secret-123456" not in str(dumped)
    assert dumped["api_key"].endswith("3456")


def test_invalid_timezone_raises_clear_error() -> None:
    with pytest.raises(ConfigError, match="timezone"):
        load_settings(overrides={"timezone": "NotATimezone"})
