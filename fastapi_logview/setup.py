from __future__ import annotations

from importlib import resources
from typing import Any
import warnings

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import FastAPILogviewConfig
from .logger import configure_logging
from .middleware import FastAPILogviewMiddleware
from .viewer.routes import create_logs_router


def _mount_viewer_ui(app: FastAPI, config: FastAPILogviewConfig) -> None:
    """Mount `/logs` viewer routes and static assets when UI is enabled."""

    static_mount = f"{config.mount_path}/static"
    if not any(getattr(route, "path", "") == static_mount for route in app.router.routes):
        static_dir = resources.files("fastapi_logview.viewer").joinpath("static")
        app.mount(
            static_mount,
            StaticFiles(directory=str(static_dir)),
            name="fastapi_logview_static",
        )

    app.include_router(
        create_logs_router(config),
        prefix=config.mount_path,
    )


def setup_fastapi_logview(app: FastAPI, **options: Any) -> FastAPILogviewConfig:
    """Configure fastapi-logview integration for a FastAPI app."""

    if "protected" in options:
        raise ValueError(
            "`protected` was removed. Use `viewer_auth_dependency` (set it to a dependency to protect /logs)."
        )

    if "auth_dependency" in options and "viewer_auth_dependency" not in options:
        warnings.warn(
            "`auth_dependency` is deprecated; use `viewer_auth_dependency` instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        options["viewer_auth_dependency"] = options.pop("auth_dependency")

    config = FastAPILogviewConfig(**options)

    if getattr(app.state, "fastapi_logview_initialized", False):
        return app.state.fastapi_logview_config

    app.state.fastapi_logview_config = config
    app.state.fastapi_logview_initialized = True

    if not config.enabled:
        return config

    log_dir = config.resolved_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)

    configure_logging(config)

    app.add_middleware(FastAPILogviewMiddleware, config=config)

    if config.enable_ui:
        _mount_viewer_ui(app, config)

    return config
