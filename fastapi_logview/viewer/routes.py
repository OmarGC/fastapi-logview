from __future__ import annotations

from importlib import resources

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from fastapi_logview.config import FastAPILogviewConfig
from fastapi_logview.models import EventQuery
from fastapi_logview.viewer.service import LogViewerService


def _load_viewer_html(mount_path: str) -> str:
    template = resources.files("fastapi_logview.viewer.templates").joinpath("index.html")
    content = template.read_text(encoding="utf-8")
    return content.replace("__MOUNT_PATH__", mount_path)


def create_logs_router(
    config: FastAPILogviewConfig,
) -> APIRouter:
    """Build routes used by `/logs` HTML and API endpoints."""

    dependencies = [Depends(config.viewer_auth_dependency)] if config.viewer_auth_dependency else []
    router = APIRouter(dependencies=dependencies)
    viewer_html = _load_viewer_html(config.mount_path)

    def get_service(request: Request) -> LogViewerService:
        if getattr(request.app.state, "fastapi_logview_service", None) is None:
            request.app.state.fastapi_logview_service = LogViewerService(config)
        return request.app.state.fastapi_logview_service

    @router.get("", response_class=HTMLResponse)
    async def logs_home() -> HTMLResponse:
        return HTMLResponse(viewer_html)

    @router.get("/api/files")
    async def list_files(service: LogViewerService = Depends(get_service)) -> JSONResponse:
        files = [file.model_dump() for file in service.list_files()]
        return JSONResponse(
            {
                "items": files,
                "count": len(files),
                **service.viewer_timezone_payload(),
            }
        )

    @router.get("/api/events")
    async def list_events(
        file: str | None = Query(default=None),
        level: str | None = Query(default=None),
        request_id: str | None = Query(default=None),
        trace_id: str | None = Query(default=None),
        user_id: str | None = Query(default=None),
        search: str | None = Query(default=None),
        source: str = Query(default="app", pattern="^(all|app|viewer)$"),
        limit: int = Query(default=200, ge=1, le=5000),
        offset: int = Query(default=0, ge=0),
        service: LogViewerService = Depends(get_service),
    ) -> JSONResponse:
        query = EventQuery(
            file=file,
            level=level,
            request_id=request_id,
            trace_id=trace_id,
            user_id=user_id,
            search=search,
            source=source,
            limit=limit,
            offset=offset,
        )
        events = [service.to_view_event(event) for event in service.get_events(query)]
        return JSONResponse(
            {
                "items": events,
                "count": len(events),
                "source_applied": source,
                **service.viewer_timezone_payload(),
            }
        )

    @router.get("/api/events/{event_id}")
    async def get_event(
        event_id: str,
        file: str | None = Query(default=None),
        service: LogViewerService = Depends(get_service),
    ) -> JSONResponse:
        event = service.get_event(event_id=event_id, file_name=file)
        if event is None:
            return JSONResponse({"detail": "Event not found"}, status_code=404)
        return JSONResponse(service.to_view_event(event))

    @router.get("/api/requests/{request_id}")
    async def get_request_flow(
        request_id: str,
        file: str | None = Query(default=None),
        source: str = Query(default="app", pattern="^(all|app|viewer)$"),
        service: LogViewerService = Depends(get_service),
    ) -> JSONResponse:
        events = [
            service.to_view_event(event)
            for event in service.get_request_flow(request_id, file_name=file, source=source)
        ]
        return JSONResponse(
            {
                "items": events,
                "count": len(events),
                "source_applied": source,
                **service.viewer_timezone_payload(),
            }
        )

    @router.get("/api/stats")
    async def get_stats(
        file: str | None = Query(default=None),
        source: str = Query(default="app", pattern="^(all|app|viewer)$"),
        service: LogViewerService = Depends(get_service),
    ) -> JSONResponse:
        stats = service.get_stats(file_name=file, source=source)
        return JSONResponse(
            {
                **stats.model_dump(),
                "source_applied": source,
                **service.viewer_timezone_payload(),
            }
        )

    return router
