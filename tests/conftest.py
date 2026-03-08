from __future__ import annotations

import pytest

from fastapi_logview.logger import shutdown_logging


@pytest.fixture(autouse=True)
def reset_logging_state():
    shutdown_logging()
    yield
    shutdown_logging()
