from __future__ import annotations

from ipaddress import ip_address, ip_network
from secrets import compare_digest
from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials


def basic_auth_dependency(
    *,
    username: str,
    password: str,
    realm: str = "fastapi-logview",
) -> Callable[[HTTPBasicCredentials | None], None]:
    """Create a FastAPI dependency that protects routes with HTTP Basic auth."""

    security = HTTPBasic(auto_error=False)
    authenticate_header = {"WWW-Authenticate": f'Basic realm="{realm}"'}

    async def dependency(
        credentials: HTTPBasicCredentials | None = Depends(security),
    ) -> None:
        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers=authenticate_header,
            )

        valid_username = compare_digest(credentials.username, username)
        valid_password = compare_digest(credentials.password, password)
        if not (valid_username and valid_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
                headers=authenticate_header,
            )

    return dependency


def ip_allowlist_dependency(
    *,
    allowed_ips: list[str] | None = None,
    allowed_cidrs: list[str] | None = None,
    trust_proxy_headers: bool = False,
) -> Callable[[Request], None]:
    """Create a dependency that allows access only from configured IPs/CIDRs."""

    allowed_ip_set = {ip_address(value) for value in (allowed_ips or [])}
    allowed_networks = [ip_network(value, strict=False) for value in (allowed_cidrs or [])]

    def extract_client_ip(request: Request) -> str | None:
        if trust_proxy_headers:
            x_forwarded_for = request.headers.get("X-Forwarded-For")
            if x_forwarded_for:
                first = x_forwarded_for.split(",")[0].strip()
                if first:
                    return first

            x_real_ip = request.headers.get("X-Real-IP")
            if x_real_ip:
                return x_real_ip.strip()

        if request.client and request.client.host:
            return request.client.host
        return None

    async def dependency(request: Request) -> None:
        raw_ip = extract_client_ip(request)
        if not raw_ip:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Client IP not allowed",
            )

        try:
            client_ip = ip_address(raw_ip)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Client IP not allowed",
            ) from exc

        if client_ip in allowed_ip_set:
            return
        if any(client_ip in network for network in allowed_networks):
            return

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client IP not allowed",
        )

    return dependency
