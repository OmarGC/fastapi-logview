from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FastAPILogviewConfig(BaseModel):
    """Runtime configuration for the fastapi-logview integration."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    enabled: bool = True
    mount_path: str = "/logs"
    log_dir: str | Path = "logs"
    service_name: str = "fastapi-service"
    environment: str = "dev"
    enable_ui: bool = True
    enable_request_logging: bool = True
    return_request_id_header: bool = True
    viewer_auth_dependency: Callable[..., Any] | None = None
    log_level: str = "INFO"
    max_events_per_query: int = Field(default=1000, ge=1)
    display_timezone: str = "UTC"

    @field_validator("mount_path")
    @classmethod
    def validate_mount_path(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("mount_path must start with '/'")
        if len(value) > 1 and value.endswith("/"):
            value = value[:-1]
        return value

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper_value = value.upper()
        if upper_value not in allowed:
            raise ValueError(f"log_level must be one of: {sorted(allowed)}")
        return upper_value

    @field_validator("display_timezone", mode="before")
    @classmethod
    def validate_display_timezone(cls, value: str | None) -> str:
        timezone_name = value or "UTC"
        try:
            ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(
                f"Invalid display_timezone '{timezone_name}'. "
                "Use a valid IANA timezone, e.g. 'UTC' or 'America/Mexico_City'."
            ) from exc
        return timezone_name

    def resolved_log_dir(self, base_dir: Path | None = None) -> Path:
        """Resolve `log_dir` to an absolute path using the current project root."""

        candidate = Path(self.log_dir).expanduser()
        if candidate.is_absolute():
            return candidate
        root = base_dir or Path.cwd()
        return (root / candidate).resolve()
