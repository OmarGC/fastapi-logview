from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi_logview.config import FastAPILogviewConfig
from fastapi_logview.models import EventQuery, LogEvent, LogFileInfo, LogStats
from fastapi_logview.parser import read_log_file


class LogViewerService:
    """Read, filter and aggregate structured log files for the viewer API."""

    def __init__(self, config: FastAPILogviewConfig):
        self.config = config
        self.log_dir = config.resolved_log_dir()
        self.display_tz = ZoneInfo(config.display_timezone)

    def list_files(self) -> list[LogFileInfo]:
        if not self.log_dir.exists():
            return []

        files = sorted(self.log_dir.glob("*.log"), reverse=True)
        output: list[LogFileInfo] = []
        for file_path in files:
            stat = file_path.stat()
            output.append(
                LogFileInfo(
                    name=file_path.name,
                    size_bytes=stat.st_size,
                    modified_at=datetime.fromtimestamp(
                        stat.st_mtime,
                        tz=timezone.utc,
                    ).isoformat(),
                )
            )
        return output

    def get_events(self, query: EventQuery) -> list[LogEvent]:
        events = self._load_events(query.file)
        filtered = [event for event in events if self._matches(event, query)]

        filtered.sort(key=lambda e: (e.timestamp, e.file_name or "", e.line_number or 0), reverse=True)
        return filtered[query.offset : query.offset + min(query.limit, self.config.max_events_per_query)]

    def get_event(self, event_id: str, file_name: str | None = None) -> LogEvent | None:
        events = self._load_events(file_name)
        for event in events:
            if event.event_id == event_id:
                return event
        return None

    def get_request_flow(
        self,
        request_id: str,
        file_name: str | None = None,
        source: str = "app",
    ) -> list[LogEvent]:
        events = self._load_events(file_name)
        events = self._apply_source_filter(events, source=source)
        request_events = [event for event in events if event.request_id == request_id]
        request_events.sort(key=lambda e: (e.timestamp, e.file_name or "", e.line_number or 0))
        return request_events

    def get_stats(self, file_name: str | None = None, source: str = "app") -> LogStats:
        events = self._load_events(file_name)
        events = self._apply_source_filter(events, source=source)

        by_level = Counter(event.level for event in events)
        request_ids = {event.request_id for event in events if event.request_id}
        trace_ids = {str(event.trace_id) for event in events if event.trace_id is not None}
        user_ids = {str(event.user_id) for event in events if event.user_id is not None}

        return LogStats(
            total_events=len(events),
            by_level=dict(by_level),
            unique_request_ids=len(request_ids),
            unique_trace_ids=len(trace_ids),
            unique_user_ids=len(user_ids),
        )

    def to_view_event(self, event: LogEvent) -> dict[str, Any]:
        """Transform persisted event into a viewer payload with display timezone values."""

        payload = event.model_dump()
        timestamp_utc, timestamp_display = self._convert_timestamp(event.timestamp)
        payload["timestamp_utc"] = timestamp_utc
        payload["timestamp_display"] = timestamp_display
        payload["display_timezone"] = self.config.display_timezone
        payload["source"] = self.classify_event_source(event)
        return payload

    def viewer_timezone_payload(self) -> dict[str, str]:
        return {
            "display_timezone": self.config.display_timezone,
            "default_source": "app",
        }

    def classify_event_source(self, event: LogEvent) -> str:
        return "viewer" if self._is_viewer_internal_path(event.path) else "app"

    def _load_events(self, file_name: str | None = None) -> list[LogEvent]:
        files = self._select_files(file_name)
        events: list[LogEvent] = []
        for file_path in files:
            events.extend(read_log_file(file_path))
        return events

    def _select_files(self, file_name: str | None = None) -> list[Path]:
        if not self.log_dir.exists():
            return []

        if file_name:
            candidate = self.log_dir / file_name
            return [candidate] if candidate.exists() else []

        return sorted(self.log_dir.glob("*.log"), reverse=True)

    @staticmethod
    def _matches(event: LogEvent, query: EventQuery) -> bool:
        source = query.source or "app"
        event_is_viewer = LogViewerService._is_viewer_internal_path(event.path)
        if source == "app" and event_is_viewer:
            return False
        if source == "viewer" and not event_is_viewer:
            return False

        if query.level and event.level.upper() != query.level.upper():
            return False
        if query.request_id and event.request_id != query.request_id:
            return False
        if query.trace_id and str(event.trace_id) != query.trace_id:
            return False
        if query.user_id and str(event.user_id) != query.user_id:
            return False

        if query.search:
            needle = query.search.lower()
            haystack = f"{event.message} {event.logger_name} {event.extra}".lower()
            if needle not in haystack:
                return False

        return True

    @staticmethod
    def _is_viewer_internal_path(path: str | None) -> bool:
        if not path:
            return False
        return path.startswith("/logs")

    def _apply_source_filter(self, events: list[LogEvent], source: str) -> list[LogEvent]:
        if source == "all":
            return events
        if source == "viewer":
            return [event for event in events if self._is_viewer_internal_path(event.path)]
        return [event for event in events if not self._is_viewer_internal_path(event.path)]

    def _convert_timestamp(self, timestamp_value: str) -> tuple[str | None, str | None]:
        if not timestamp_value:
            return (None, None)

        utc_dt = self._parse_utc_timestamp(timestamp_value)
        if utc_dt is None:
            return (timestamp_value, timestamp_value)

        timestamp_utc = utc_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        timestamp_display = utc_dt.astimezone(self.display_tz).isoformat()
        return (timestamp_utc, timestamp_display)

    @staticmethod
    def _parse_utc_timestamp(timestamp_value: str) -> datetime | None:
        normalized = timestamp_value.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(normalized)
        except ValueError:
            return None

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
