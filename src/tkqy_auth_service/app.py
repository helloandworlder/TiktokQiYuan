from __future__ import annotations

from typing import Any, Callable

from fastapi import FastAPI, Request

from .service import AuthService


def _normalize_payload(raw: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for key, value in raw.items():
        payload[key] = value[-1] if isinstance(value, list) and len(value) == 1 else value
    return payload


def _extract_token(request: Request) -> str | None:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1]
    return request.headers.get("blade-auth") or request.headers.get("x-access-token")


async def _extract_payload(request: Request) -> dict[str, Any]:
    payload = dict(request.query_params)
    if request.method.upper() not in {"POST", "PUT", "PATCH"}:
        return payload

    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        body = await request.json()
        if isinstance(body, dict):
            payload.update(body)
        return payload

    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        payload.update(_normalize_payload(dict(form)))
    return payload


def _register_route(
    app: FastAPI,
    method: str,
    path: str,
    handler: Callable[[dict[str, Any]], dict[str, Any]],
    *,
    with_token: bool = False,
) -> None:
    async def endpoint(request: Request) -> dict[str, Any]:
        payload = await _extract_payload(request)
        if with_token:
            return handler(payload, token=_extract_token(request))
        return handler(payload)

    app.add_api_route(path, endpoint, methods=[method], response_model=None)


def create_app(service: AuthService) -> FastAPI:
    app = FastAPI(title="TKQY Auth Compatibility Service", version="1.0.0")

    _register_route(app, "GET", "/api/account/get_login_qr_data", service.get_login_qr_data)
    _register_route(app, "POST", "/api/account/login", service.login)
    _register_route(app, "GET", "/api/account/check", service.check)
    _register_route(app, "GET", "/api/account/info", service.info, with_token=True)
    _register_route(app, "GET", "/api/account/activate", service.activate)
    _register_route(app, "GET", "/api/account/reset_password", service.reset_password)
    _register_route(app, "GET", "/api/account/get_open_times", service.get_open_times)
    _register_route(app, "GET", "/api/account/exchange", service.exchange)
    _register_route(app, "GET", "/api/account/logout", service.logout, with_token=True)
    _register_route(app, "GET", "/api/account/version", service.version)
    _register_route(app, "POST", "/api/td-user/update-password", service.update_password)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app
