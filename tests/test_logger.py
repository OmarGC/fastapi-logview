from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import FastAPI

from fastapi_logview import get_log, setup_fastapi_logview
from fastapi_logview.logger import flush_logs


def test_logger_writes_structured_json_lines(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    config = setup_fastapi_logview(app, service_name="payments-api", environment="test")

    logger = get_log("payments")
    logger.info("hola", trace_id=1, user_id=12, payment_id="pay_123", amount=500)
    flush_logs()

    file_name = f"{datetime.now(timezone.utc).date().isoformat()}.log"
    log_path = config.resolved_log_dir() / file_name
    assert log_path.exists()

    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    payload = json.loads(lines[-1])

    assert payload["message"] == "hola"
    assert payload["level"] == "INFO"
    assert payload["service_name"] == "payments-api"
    assert payload["environment"] == "test"
    assert payload["trace_id"] == 1
    assert payload["user_id"] == 12
    assert payload["extra"]["payment_id"] == "pay_123"
    assert payload["extra"]["amount"] == 500

    normalized_timestamp = payload["timestamp"].replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized_timestamp)
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == timezone.utc.utcoffset(parsed)
