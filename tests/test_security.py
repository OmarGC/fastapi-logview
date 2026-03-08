from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from fastapi_logview.security import basic_auth_dependency, ip_allowlist_dependency


def test_basic_auth_dependency_allows_valid_credentials():
    app = FastAPI()
    dep = basic_auth_dependency(username="admin", password="supersecret", realm="fastapi-logview")

    @app.get("/secure", dependencies=[Depends(dep)])
    def secure() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)
    response = client.get("/secure", auth=("admin", "supersecret"))
    assert response.status_code == 200


def test_basic_auth_dependency_rejects_invalid_credentials():
    app = FastAPI()
    dep = basic_auth_dependency(username="admin", password="supersecret", realm="fastapi-logview")

    @app.get("/secure", dependencies=[Depends(dep)])
    def secure() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)
    response = client.get("/secure", auth=("admin", "wrong"))
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == 'Basic realm="fastapi-logview"'


def test_ip_allowlist_dependency_allows_valid_ip():
    app = FastAPI()
    dep = ip_allowlist_dependency(
        allowed_ips=["127.0.0.1"],
        trust_proxy_headers=True,
    )

    @app.get("/secure", dependencies=[Depends(dep)])
    def secure() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)
    response = client.get("/secure", headers={"X-Real-IP": "127.0.0.1"})
    assert response.status_code == 200


def test_ip_allowlist_dependency_rejects_invalid_ip():
    app = FastAPI()
    dep = ip_allowlist_dependency(
        allowed_cidrs=["10.0.0.0/24"],
        trust_proxy_headers=True,
    )

    @app.get("/secure", dependencies=[Depends(dep)])
    def secure() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)
    response = client.get("/secure", headers={"X-Real-IP": "192.168.1.44"})
    assert response.status_code == 403


def test_ip_allowlist_dependency_uses_x_forwarded_for_when_trusted():
    app = FastAPI()
    dep = ip_allowlist_dependency(
        allowed_cidrs=["10.0.0.0/24"],
        trust_proxy_headers=True,
    )

    @app.get("/secure", dependencies=[Depends(dep)])
    def secure() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)
    response = client.get(
        "/secure",
        headers={"X-Forwarded-For": "10.0.0.42, 172.16.0.2"},
    )
    assert response.status_code == 200
