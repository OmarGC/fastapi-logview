from __future__ import annotations

from contextvars import ContextVar
from typing import Any


_REQUEST_CONTEXT: ContextVar[dict[str, Any]] = ContextVar(
    "fastapi_logview_request_context",
    default={},
)


def get_request_context() -> dict[str, Any]:
    """Return a copy of the current request context."""

    return dict(_REQUEST_CONTEXT.get())


def set_request_context(**values: Any) -> None:
    """Replace request context values for the current context var scope."""

    _REQUEST_CONTEXT.set({k: v for k, v in values.items() if v is not None})


def update_request_context(**values: Any) -> None:
    """Merge extra values into request context for the current request."""

    ctx = get_request_context()
    for key, value in values.items():
        if value is not None:
            ctx[key] = value
    _REQUEST_CONTEXT.set(ctx)


def clear_request_context() -> None:
    """Clear request-scoped context values."""

    _REQUEST_CONTEXT.set({})
