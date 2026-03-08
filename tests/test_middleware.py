from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastapi_logview import get_log, setup_fastapi_logview
from fastapi_logview.logger import flush_logs


def test_middleware_propagates_request_id_and_context(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    config = setup_fastapi_logview(app, service_name="svc", environment="test")
    logger = get_log("payments")

    @app.get("/ping")
    def ping():
        logger.info("inside request", trace_id="trace-abc", user_id=77)
        return {"ok": True}

    client = TestClient(app)
    response = client.get("/ping", headers={"X-Request-ID": "req-123"})

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req-123"

    flush_logs()
    file_name = f"{datetime.now(timezone.utc).date().isoformat()}.log"
    log_path = config.resolved_log_dir() / file_name

    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]

    inside = next(event for event in events if event["message"] == "inside request")
    assert inside["request_id"] == "req-123"
    assert inside["method"] == "GET"
    assert inside["path"] == "/ping"
    assert inside["trace_id"] == "trace-abc"
    assert inside["user_id"] == 77

    request_done = next(event for event in events if event["message"] == "HTTP request completed")
    assert request_done["status_code"] == 200
    assert request_done["request_id"] == "req-123"
    assert isinstance(request_done["duration_ms"], float)


def test_middleware_generates_request_id_when_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    setup_fastapi_logview(app, service_name="svc", environment="test")

    @app.get("/hello")
    def hello():
        return {"ok": True}

    client = TestClient(app)
    response = client.get("/hello")

    assert response.status_code == 200
    assert "x-request-id" in response.headers
    assert len(response.headers["x-request-id"]) >= 16
