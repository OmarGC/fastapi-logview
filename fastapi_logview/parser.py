from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .models import LogEvent


def parse_json_line(
    line: str,
    *,
    file_name: str,
    line_number: int,
) -> LogEvent | None:
    """Parse one JSON line from a log file into a LogEvent."""

    content = line.strip()
    if not content:
        return None

    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        return None

    if not isinstance(payload, dict):
        return None

    payload.setdefault("event_id", f"{file_name}:{line_number}")
    payload.setdefault("timestamp", "")
    payload.setdefault("level", "INFO")
    payload.setdefault("logger_name", "unknown")
    payload.setdefault("message", "")
    payload.setdefault("service_name", "unknown")
    payload.setdefault("environment", "unknown")
    payload.setdefault("extra", {})

    payload["file_name"] = file_name
    payload["line_number"] = line_number

    try:
        return LogEvent.model_validate(payload)
    except Exception:
        return None


def read_log_file(file_path: Path) -> list[LogEvent]:
    """Parse all valid JSON line events from a .log file."""

    events: list[LogEvent] = []
    if not file_path.exists() or not file_path.is_file():
        return events

    with file_path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            event = parse_json_line(line, file_name=file_path.name, line_number=line_number)
            if event is not None:
                events.append(event)

    return events


def read_many_log_files(file_paths: Iterable[Path]) -> list[LogEvent]:
    """Read and merge events from many files."""

    events: list[LogEvent] = []
    for file_path in file_paths:
        events.extend(read_log_file(file_path))
    return events
