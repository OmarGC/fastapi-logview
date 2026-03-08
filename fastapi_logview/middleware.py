from __future__ import annotations

from time import perf_counter
from uuid import uuid4

import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from .config import FastAPILogviewConfig
from .context import clear_request_context, set_request_context, update_request_context
from .logger import get_log


class FastAPILogviewMiddleware(BaseHTTPMiddleware):
    """Capture request-scoped context and request lifecycle logs."""

    def __init__(self, app, config: FastAPILogviewConfig):
        super().__init__(app)
        self.config = config
        self.request_logger = get_log("fastapi.request")

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        start = perf_counter()
        request_id = request.headers.get("X-Request-ID") or uuid4().hex

        set_request_context(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )

        response: Response | None = None
        try:
            response = await call_next(request)
            return response
        except Exception:
            duration_ms = round((perf_counter() - start) * 1000, 3)
            update_request_context(status_code=500, duration_ms=duration_ms)
            structlog.contextvars.bind_contextvars(status_code=500, duration_ms=duration_ms)

            if self.config.enable_request_logging:
                self.request_logger.exception("Unhandled request exception")
            raise
        finally:
            if response is not None:
                duration_ms = round((perf_counter() - start) * 1000, 3)
                update_request_context(
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
                structlog.contextvars.bind_contextvars(
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )

                if self.config.return_request_id_header:
                    response.headers["X-Request-ID"] = request_id

                if self.config.enable_request_logging:
                    self.request_logger.info("HTTP request completed")

            clear_request_context()
            structlog.contextvars.clear_contextvars()
