from __future__ import annotations

from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastapi_logview import get_log, setup_fastapi_logview
from fastapi_logview.logger import flush_logs
from fastapi_logview.models import EventQuery
from fastapi_logview.viewer.service import LogViewerService


def test_viewer_service_filters_and_stats(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    config = setup_fastapi_logview(app, service_name="svc", environment="test")
    logger = get_log("payments")

    @app.get("/pay")
    def pay():
        logger.info("payment created", trace_id="trace-1", user_id=10)
        logger.error("payment failed", user_id=10, payment_id="pay-1")
        return {"ok": True}

    client = TestClient(app)
    response = client.get("/pay", headers={"X-Request-ID": "req-parser"})
    assert response.status_code == 200
    flush_logs()

    service = LogViewerService(config)

    files = service.list_files()
    assert files

    request_events = service.get_events(EventQuery(request_id="req-parser", limit=50))
    assert request_events
    assert all(event.request_id == "req-parser" for event in request_events)

    error_events = service.get_events(EventQuery(level="ERROR", limit=50))
    assert any(event.message == "payment failed" for event in error_events)

    stats = service.get_stats()
    assert stats.total_events >= 1
    assert stats.by_level


def test_viewer_endpoints_contract(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    setup_fastapi_logview(
        app,
        service_name="svc",
        environment="test",
        display_timezone="America/Mexico_City",
    )
    logger = get_log("payments")

    @app.get("/run")
    def run():
        logger.info("run event", trace_id="trace-ui", user_id=11)
        return {"ok": True}

    client = TestClient(app)
    client.get("/run", headers={"X-Request-ID": "req-ui"})
    flush_logs()

    files_res = client.get("/logs/api/files")
    assert files_res.status_code == 200
    assert files_res.json()["count"] >= 1

    events_res = client.get("/logs/api/events", params={"request_id": "req-ui"})
    assert events_res.status_code == 200
    assert events_res.json()["count"] >= 1
    assert events_res.json()["display_timezone"] == "America/Mexico_City"
    first = events_res.json()["items"][0]
    assert "timestamp_utc" in first
    assert "timestamp_display" in first
    assert first["display_timezone"] == "America/Mexico_City"
    assert datetime.fromisoformat(first["timestamp_display"]).tzinfo is not None

    stats_res = client.get("/logs/api/stats")
    assert stats_res.status_code == 200
    assert "total_events" in stats_res.json()
    assert stats_res.json()["display_timezone"] == "America/Mexico_City"

    flow_res = client.get("/logs/api/requests/req-ui")
    assert flow_res.status_code == 200
    assert flow_res.json()["count"] >= 1


def test_viewer_source_filter_modes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    setup_fastapi_logview(app, service_name="svc", environment="test")
    logger = get_log("payments")

    @app.get("/business")
    def business():
        logger.info("business event")
        return {"ok": True}

    client = TestClient(app)
    client.get("/business", headers={"X-Request-ID": "req-source"})
    client.get("/logs")
    flush_logs()

    all_res = client.get("/logs/api/events", params={"source": "all", "limit": 2000})
    app_res = client.get("/logs/api/events", params={"source": "app", "limit": 2000})
    viewer_res = client.get("/logs/api/events", params={"source": "viewer", "limit": 2000})

    assert all_res.status_code == 200
    assert app_res.status_code == 200
    assert viewer_res.status_code == 200

    all_items = all_res.json()["items"]
    app_items = app_res.json()["items"]
    viewer_items = viewer_res.json()["items"]

    assert len(all_items) >= len(app_items)
    assert len(all_items) >= len(viewer_items)
    assert all(item.get("source") in {"app", "viewer"} for item in all_items)
    assert all(item.get("source") == "app" for item in app_items)
    assert all(item.get("source") == "viewer" for item in viewer_items)

    assert any((item.get("path") or "").startswith("/logs") for item in viewer_items)
    assert all(not (item.get("path") or "").startswith("/logs") for item in app_items)
    assert app_res.json()["source_applied"] == "app"
    assert viewer_res.json()["source_applied"] == "viewer"


def test_viewer_internal_path_classification(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    config = setup_fastapi_logview(app, service_name="svc", environment="test")
    service = LogViewerService(config)

    assert service._is_viewer_internal_path("/logs")
    assert service._is_viewer_internal_path("/logs/")
    assert service._is_viewer_internal_path("/logs/api/events")
    assert service._is_viewer_internal_path("/logs/static/style.css")
    assert not service._is_viewer_internal_path("/payments")
    assert not service._is_viewer_internal_path(None)
