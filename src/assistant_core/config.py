import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from dotenv import load_dotenv

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
VALID_ENVS = {"development", "test", "production"}
VALID_THEMES = {"light", "dark"}

# Only these fields can change at runtime without restarting the app
SAFE_RELOAD_FIELDS = {"log_level", "timezone", "max_retries", "theme", "rate_limit_per_min", "max_request_bytes"}
RESTART_ONLY_FIELDS = {"data_dir", "app_env", "api_key", "api_token", "allowed_workspaces"}


class ConfigError(ValueError):
    """Raised when a setting has an invalid value or unsafe live reload."""


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return "*" * (len(value) - 4) + value[-4:]


@dataclass
class Settings:
    app_env: str = "development"
    data_dir: Path = field(default_factory=lambda: Path("./data"))
    log_level: str = "INFO"
    timezone: str = "UTC"
    max_retries: int = 3
    theme: str = "light"
    api_key: str = ""
    api_token: str = "dev-local-token"
    allowed_workspaces: list[Path] = field(default_factory=list)
    rate_limit_per_min: int = 120
    max_request_bytes: int = 5 * 1024 * 1024

    def validate(self) -> None:
        # Give clear errors pointing to the exact setting that failed
        if self.app_env not in VALID_ENVS:
            raise ConfigError(f"Invalid app_env '{self.app_env}'. Choose from: {sorted(VALID_ENVS)}")
        if self.log_level not in VALID_LOG_LEVELS:
            raise ConfigError(f"Invalid log_level '{self.log_level}'. Choose from: {sorted(VALID_LOG_LEVELS)}")
        if self.theme not in VALID_THEMES:
            raise ConfigError(f"Invalid theme '{self.theme}'. Choose from: {sorted(VALID_THEMES)}")
        if not isinstance(self.max_retries, int) or self.max_retries < 0 or self.max_retries > 10:
            raise ConfigError(f"Invalid max_retries '{self.max_retries}'. Must be an integer between 0 and 10.")
        if not str(self.data_dir).strip():
            raise ConfigError("Invalid data_dir: path cannot be empty.")
        # Validate timezone using IANA tzdata when available, or basic Area/Location format
        if available_timezones():
            try:
                ZoneInfo(self.timezone)
            except ZoneInfoNotFoundError as exc:
                raise ConfigError(f"Invalid timezone '{self.timezone}'. Use an IANA name like 'UTC' or 'Asia/Kolkata'.") from exc
        elif not re.fullmatch(r"UTC|[A-Za-z]+/[A-Za-z_+-]+", self.timezone):
            raise ConfigError(f"Invalid timezone '{self.timezone}'. Use an IANA name like 'UTC' or 'Asia/Kolkata'.")
        if not isinstance(self.rate_limit_per_min, int) or self.rate_limit_per_min < 1:
            raise ConfigError(f"Invalid rate_limit_per_min '{self.rate_limit_per_min}'. Must be >= 1.")
        if not isinstance(self.max_request_bytes, int) or self.max_request_bytes < 1024:
            raise ConfigError(f"Invalid max_request_bytes '{self.max_request_bytes}'. Must be >= 1024.")

    def safe_dict(self) -> dict[str, Any]:
        # Never expose raw api_key or api_token in logs or debug dumps
        return {
            "app_env": self.app_env,
            "data_dir": str(self.data_dir),
            "log_level": self.log_level,
            "timezone": self.timezone,
            "max_retries": self.max_retries,
            "theme": self.theme,
            "api_key": mask_secret(self.api_key),
            "api_token": mask_secret(self.api_token),
            "allowed_workspaces": [str(p) for p in self.allowed_workspaces],
            "rate_limit_per_min": self.rate_limit_per_min,
            "max_request_bytes": self.max_request_bytes,
        }


def _read_config_file(config_path: Path | None) -> dict[str, Any]:
    if not config_path or not config_path.exists():
        return {}
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Broken JSON in config file {config_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Config file {config_path} must contain a JSON object.")
    return raw


def load_settings(
    config_path: Path | None = None,
    overrides: dict[str, Any] | None = None,
    env_file: Path | None = None,
) -> Settings:
    # Load .env from explicit path or cwd without walking up into parent folders
    target_env = env_file if env_file is not None else Path(".env")
    if target_env.exists():
        load_dotenv(dotenv_path=target_env, override=False)

    # Order of precedence: overrides > env vars > config file > defaults
    merged: dict[str, Any] = {
        "app_env": "development",
        "data_dir": "./data",
        "log_level": "INFO",
        "timezone": "UTC",
        "max_retries": 3,
        "theme": "light",
        "api_key": "",
        "api_token": "dev-local-token",
        "allowed_workspaces": [],
        "rate_limit_per_min": 120,
        "max_request_bytes": 5 * 1024 * 1024,
    }

    file_data = _read_config_file(config_path)
    for key in merged:
        if key in file_data:
            merged[key] = file_data[key]

    env_map = {
        "app_env": "ASSISTANT_APP_ENV",
        "data_dir": "ASSISTANT_DATA_DIR",
        "log_level": "ASSISTANT_LOG_LEVEL",
        "timezone": "ASSISTANT_TIMEZONE",
        "max_retries": "ASSISTANT_MAX_RETRIES",
        "theme": "ASSISTANT_THEME",
        "api_key": "ASSISTANT_API_KEY",
        "api_token": "ASSISTANT_API_TOKEN",
        "allowed_workspaces": "ASSISTANT_ALLOWED_WORKSPACES",
        "rate_limit_per_min": "ASSISTANT_RATE_LIMIT_PER_MIN",
        "max_request_bytes": "ASSISTANT_MAX_REQUEST_BYTES",
    }
    for key, env_name in env_map.items():
        val = os.getenv(env_name)
        if val is not None and val != "":
            merged[key] = val

    if overrides:
        for key, val in overrides.items():
            if key not in merged:
                raise ConfigError(f"Unknown setting '{key}'.")
            merged[key] = val

    # Convert types before validation
    merged["log_level"] = str(merged["log_level"]).upper().strip()
    merged["app_env"] = str(merged["app_env"]).lower().strip()
    merged["theme"] = str(merged["theme"]).lower().strip()
    try:
        merged["max_retries"] = int(merged["max_retries"])
        merged["rate_limit_per_min"] = int(merged["rate_limit_per_min"])
        merged["max_request_bytes"] = int(merged["max_request_bytes"])
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"Invalid integer setting: {exc}") from exc

    raw_workspaces = merged["allowed_workspaces"]
    if isinstance(raw_workspaces, str):
        workspaces = [Path(p.strip()) for p in raw_workspaces.split(",") if p.strip()]
    else:
        workspaces = [Path(p) for p in raw_workspaces]

    settings = Settings(
        app_env=merged["app_env"],
        data_dir=Path(merged["data_dir"]),
        log_level=merged["log_level"],
        timezone=str(merged["timezone"]),
        max_retries=merged["max_retries"],
        theme=merged["theme"],
        api_key=str(merged["api_key"]),
        api_token=str(merged["api_token"]),
        allowed_workspaces=workspaces,
        rate_limit_per_min=merged["rate_limit_per_min"],
        max_request_bytes=merged["max_request_bytes"],
    )
    settings.validate()
    return settings


def reload_settings(
    current: Settings,
    config_path: Path | None = None,
    overrides: dict[str, Any] | None = None,
) -> Settings:
    # Re-read settings and block changes that require a full restart
    candidate = load_settings(config_path=config_path, overrides=overrides)

    for field_name in RESTART_ONLY_FIELDS:
        old_val = getattr(current, field_name)
        new_val = getattr(candidate, field_name)
        if old_val != new_val:
            raise ConfigError(
                f"Cannot live-reload '{field_name}' while running; restart required."
            )

    for field_name in SAFE_RELOAD_FIELDS:
        setattr(current, field_name, getattr(candidate, field_name))

    return current
