from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import HTTPException
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from fastapi_logview import get_log, setup_fastapi_logview
from fastapi_logview.config import FastAPILogviewConfig
from fastapi_logview.logger import flush_logs


def test_setup_creates_log_dir_and_mounts_viewer(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()

    config = setup_fastapi_logview(app, service_name="svc", environment="test")

    assert config.resolved_log_dir().exists()

    client = TestClient(app)
    response = client.get("/logs")

    assert response.status_code == 200
    assert "fastapi-logview" in response.text


def test_display_timezone_defaults_to_utc_when_none(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()

    config = setup_fastapi_logview(
        app,
        service_name="svc",
        environment="test",
        display_timezone=None,
    )

    assert config.display_timezone == "UTC"


def test_invalid_display_timezone_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()

    try:
        setup_fastapi_logview(
            app,
            service_name="svc",
            environment="test",
            display_timezone="Mars/Olympus_Mons",
        )
    except ValidationError as exc:
        assert "Invalid display_timezone" in str(exc)
    else:
        raise AssertionError("setup_fastapi_logview should reject invalid display_timezone")


def test_enable_ui_false_disables_viewer_routes_but_keeps_core_logging(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()

    config = setup_fastapi_logview(
        app,
        service_name="svc",
        environment="test",
        enable_ui=False,
    )
    logger = get_log("payments")

    @app.get("/ping")
    def ping():
        logger.info("manual log in request", payment_id="pay-1")
        return {"ok": True}

    client = TestClient(app)
    logs_response = client.get("/logs")
    assert logs_response.status_code == 404

    response = client.get("/ping", headers={"X-Request-ID": "req-no-ui"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req-no-ui"

    flush_logs()
    file_name = f"{datetime.now(timezone.utc).date().isoformat()}.log"
    log_path = config.resolved_log_dir() / file_name
    assert log_path.exists()

    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert any(event["message"] == "manual log in request" for event in events)
    assert any(event["message"] == "HTTP request completed" for event in events)


def test_viewer_auth_dependency_allows_access(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()

    async def allow_access() -> None:
        return None

    setup_fastapi_logview(
        app,
        service_name="svc",
        environment="test",
        viewer_auth_dependency=allow_access,
    )

    client = TestClient(app)
    assert client.get("/logs").status_code == 200
    assert client.get("/logs/api/stats").status_code == 200


def test_viewer_auth_dependency_blocks_access(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()

    async def deny_access() -> None:
        raise HTTPException(status_code=403, detail="Forbidden")

    setup_fastapi_logview(
        app,
        service_name="svc",
        environment="test",
        viewer_auth_dependency=deny_access,
    )

    client = TestClient(app)
    assert client.get("/logs").status_code == 403
    assert client.get("/logs/api/stats").status_code == 403


def test_removed_protected_and_auth_dependency_from_config_public_fields():
    fields = FastAPILogviewConfig.model_fields
    assert "viewer_auth_dependency" in fields
    assert "protected" not in fields
    assert "auth_dependency" not in fields


def test_setup_rejects_removed_protected_argument(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()

    try:
        setup_fastapi_logview(
            app,
            service_name="svc",
            environment="test",
            protected=True,
        )
    except ValueError as exc:
        assert "protected" in str(exc)
    else:
        raise AssertionError("setup_fastapi_logview should reject removed `protected` argument")
