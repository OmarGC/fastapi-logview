from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class LogEvent(BaseModel):
    """Structured log event schema (v1)."""

    model_config = ConfigDict(extra="allow")

    event_id: str
    timestamp: str
    level: str
    logger_name: str
    message: str
    request_id: str | None = None
    service_name: str
    environment: str
    method: str | None = None
    path: str | None = None
    status_code: int | None = None
    duration_ms: float | None = None
    trace_id: str | int | None = None
    user_id: str | int | None = None
    span_id: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
    stacktrace: str | None = None
    file_name: str | None = None
    line_number: int | None = None


class EventQuery(BaseModel):
    """Filters for searching events from JSON Lines files."""

    file: str | None = None
    level: str | None = None
    request_id: str | None = None
    trace_id: str | None = None
    user_id: str | None = None
    limit: int = Field(default=200, ge=1, le=5000)
    offset: int = Field(default=0, ge=0)
    search: str | None = None
    source: Literal["all", "app", "viewer"] = "app"


class LogFileInfo(BaseModel):
    """Metadata for each available log file."""

    name: str
    size_bytes: int
    modified_at: str


class LogStats(BaseModel):
    """Aggregated statistics for viewer cards/charts."""

    total_events: int
    by_level: dict[str, int]
    unique_request_ids: int
    unique_trace_ids: int
    unique_user_ids: int
