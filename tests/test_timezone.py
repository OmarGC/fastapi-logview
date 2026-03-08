from __future__ import annotations

from fastapi_logview.config import FastAPILogviewConfig
from fastapi_logview.models import LogEvent
from fastapi_logview.viewer.service import LogViewerService


def test_viewer_converts_utc_timestamp_to_display_timezone(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = FastAPILogviewConfig(display_timezone="America/Mexico_City")
    service = LogViewerService(config)

    event = LogEvent(
        event_id="evt-1",
        timestamp="2026-03-07T20:33:54.661959Z",
        level="INFO",
        logger_name="payments",
        message="hello",
        service_name="svc",
        environment="test",
    )

    payload = service.to_view_event(event)

    assert payload["timestamp_utc"] == "2026-03-07T20:33:54.661959Z"
    assert payload["timestamp_display"].startswith("2026-03-07T14:33:54.661959")
    assert payload["timestamp_display"].endswith("-06:00")
    assert payload["display_timezone"] == "America/Mexico_City"
