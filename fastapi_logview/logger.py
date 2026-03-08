from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import structlog

from .config import FastAPILogviewConfig
from .context import get_request_context

_LOGGER_ROOT_NAME = "fastapi_logview"
_CONFIGURED = False
_ACTIVE_CONFIG: FastAPILogviewConfig | None = None

_STANDARD_FIELDS = {
    "event_id",
    "timestamp",
    "level",
    "logger_name",
    "message",
    "request_id",
    "service_name",
    "environment",
    "method",
    "path",
    "status_code",
    "duration_ms",
    "trace_id",
    "user_id",
    "span_id",
    "extra",
    "stacktrace",
}


class DailyJsonLineFileHandler(logging.Handler):
    """Write one structured JSON event per line into `YYYY-MM-DD.log` files."""

    def __init__(self, log_dir: Path) -> None:
        super().__init__()
        self.log_dir = log_dir
        self._lock = threading.Lock()
        self._current_path: Path | None = None
        self._stream: Any | None = None

    def _resolve_file_path(self) -> Path:
        date_str = datetime.now(timezone.utc).date().isoformat()
        return self.log_dir / f"{date_str}.log"

    def _ensure_stream(self) -> None:
        target = self._resolve_file_path()
        if self._current_path == target and self._stream is not None:
            return
        if self._stream is not None:
            self._stream.close()
        target.parent.mkdir(parents=True, exist_ok=True)
        self._stream = target.open("a", encoding="utf-8")
        self._current_path = target

    def emit(self, record: logging.LogRecord) -> None:
        try:
            rendered = self.format(record)
            with self._lock:
                self._ensure_stream()
                self._stream.write(f"{rendered}\n")
                self._stream.flush()
        except Exception:
            self.handleError(record)

    def close(self) -> None:
        with self._lock:
            if self._stream is not None:
                self._stream.close()
                self._stream = None
        super().close()


def _merge_request_context(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    context = get_request_context()
    for key, value in context.items():
        event_dict.setdefault(key, value)
    return event_dict


def _normalize_fields(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    if "event" in event_dict:
        event_dict["message"] = event_dict.pop("event")
    if "logger" in event_dict:
        logger_name = event_dict.pop("logger")
        event_dict.setdefault("logger_name", logger_name)
    if "level" in event_dict and isinstance(event_dict["level"], str):
        event_dict["level"] = event_dict["level"].upper()
    return event_dict


def _attach_service_metadata(config: FastAPILogviewConfig):
    def processor(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
        event_dict.setdefault("service_name", config.service_name)
        event_dict.setdefault("environment", config.environment)
        event_dict.setdefault("event_id", uuid4().hex)
        return event_dict

    return processor


def _normalize_stacktrace(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    exception_value = event_dict.pop("exception", None)
    if exception_value:
        event_dict["stacktrace"] = exception_value
    return event_dict


def _move_unknown_fields_to_extra(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    extra_payload = event_dict.get("extra")
    if not isinstance(extra_payload, dict):
        extra_payload = {}

    for key in list(event_dict.keys()):
        if key.startswith("_"):
            continue
        if key in _STANDARD_FIELDS:
            continue
        extra_payload[key] = event_dict.pop(key)

    event_dict["extra"] = extra_payload
    return event_dict


def _shared_processors(config: FastAPILogviewConfig) -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        _merge_request_context,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        _normalize_fields,
        _attach_service_metadata(config),
        structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
        structlog.processors.format_exc_info,
        _normalize_stacktrace,
        _move_unknown_fields_to_extra,
    ]


def configure_logging(config: FastAPILogviewConfig) -> None:
    """Configure console + file handlers for structured logging."""

    global _CONFIGURED, _ACTIVE_CONFIG

    if not config.enabled:
        _ACTIVE_CONFIG = config
        _CONFIGURED = False
        return

    log_dir = config.resolved_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)

    processors = _shared_processors(config)

    logger = logging.getLogger(_LOGGER_ROOT_NAME)
    for handler in list(logger.handlers):
        try:
            handler.close()
        finally:
            logger.removeHandler(handler)
    logger.setLevel(getattr(logging, config.log_level, logging.INFO))
    logger.propagate = False

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            processor=structlog.dev.ConsoleRenderer(colors=True, sort_keys=False),
            foreign_pre_chain=processors,
        )
    )

    file_handler = DailyJsonLineFileHandler(log_dir)
    file_handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            processor=structlog.processors.JSONRenderer(sort_keys=True),
            foreign_pre_chain=processors,
        )
    )

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    structlog.configure(
        processors=[*processors, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    _ACTIVE_CONFIG = config
    _CONFIGURED = True


def _ensure_default_configuration() -> None:
    if _CONFIGURED:
        return
    configure_logging(FastAPILogviewConfig())


class FastAPILogviewLogger:
    """Developer-friendly logger wrapper.

    First positional argument is the message; kwargs are structured metadata.
    """

    def __init__(self, name: str, bound: dict[str, Any] | None = None) -> None:
        self._name = name
        self._logger = structlog.get_logger(_LOGGER_ROOT_NAME).bind(logger_name=name)
        self._bound = bound or {}

    def bind(self, **metadata: Any) -> "FastAPILogviewLogger":
        merged = dict(self._bound)
        merged.update(metadata)
        return FastAPILogviewLogger(name=self._name, bound=merged)

    def debug(self, message: str, **metadata: Any) -> None:
        self._logger.debug(message, **self._bound, **metadata)

    def info(self, message: str, **metadata: Any) -> None:
        self._logger.info(message, **self._bound, **metadata)

    def warning(self, message: str, **metadata: Any) -> None:
        self._logger.warning(message, **self._bound, **metadata)

    def error(self, message: str, **metadata: Any) -> None:
        self._logger.error(message, **self._bound, **metadata)

    def critical(self, message: str, **metadata: Any) -> None:
        self._logger.critical(message, **self._bound, **metadata)

    def exception(self, message: str, **metadata: Any) -> None:
        self._logger.exception(message, **self._bound, **metadata)


def get_log(name: str) -> FastAPILogviewLogger:
    """Return a structured logger scoped by logical name."""

    _ensure_default_configuration()
    return FastAPILogviewLogger(name=name)


def flush_logs() -> None:
    """Flush in-memory log buffers; useful for tests."""

    logger = logging.getLogger(_LOGGER_ROOT_NAME)
    for handler in logger.handlers:
        if hasattr(handler, "flush"):
            handler.flush()


def shutdown_logging() -> None:
    """Close logging handlers and reset global runtime state."""

    global _CONFIGURED, _ACTIVE_CONFIG

    logger = logging.getLogger(_LOGGER_ROOT_NAME)
    for handler in list(logger.handlers):
        try:
            handler.close()
        finally:
            logger.removeHandler(handler)

    structlog.reset_defaults()
    _CONFIGURED = False
    _ACTIVE_CONFIG = None


def get_active_config() -> FastAPILogviewConfig | None:
    return _ACTIVE_CONFIG
