from __future__ import annotations

import base64
import os
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def enabled() -> bool:
    return bool(_env("SUB2API_ORIGIN") and _env("SUB2API_SECRET"))


def origin() -> str:
    value = _env("SUB2API_ORIGIN").rstrip("/")
    if not value.startswith(("http://", "https://")):
        raise HTTPException(status_code=500, detail="SUB2API_ORIGIN is invalid")
    return value


def public_url() -> str:
    value = _env("PRESENTON_PUBLIC_URL", "https://ppt.aicodeme.xyz").rstrip("/")
    if not value.startswith(("http://", "https://")):
        raise HTTPException(status_code=500, detail="PRESENTON_PUBLIC_URL is invalid")
    return value


def secret() -> str:
    value = _env("SUB2API_SECRET")
    if len(value) < 32:
        raise HTTPException(status_code=500, detail="SUB2API_SECRET is not configured")
    return value


def new_state() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def start_url(state: str, return_to: str) -> str:
    query = urlencode({
        "application": "presenton",
        "target_origin": public_url(),
        "callback_path": "/api/v1/auth/sub2api/callback",
        "state": state,
        "return_to": return_to,
    })
    return f"{origin()}/creative-studio?{query}"


def _headers(grant: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {secret()}"}
    if grant:
        headers["X-Creative-Studio-Grant"] = grant
    return headers


async def _request(method: str, path: str, *, grant: str | None = None, **kwargs):
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0), follow_redirects=False) as client:
        response = await client.request(
            method,
            f"{origin()}{path}",
            headers={**_headers(grant), **kwargs.pop("headers", {})},
            **kwargs,
        )
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if not response.is_success:
        detail = payload.get("message") if isinstance(payload, dict) else None
        raise HTTPException(status_code=502, detail=detail or "Sub2API request failed")
    return payload.get("data", payload) if isinstance(payload, dict) else payload


async def exchange(code: str, state: str) -> str:
    payload = await _request(
        "POST",
        "/api/v1/creative-studio/exchange",
        json={"code": code, "state": state},
    )
    grant = payload.get("grant") if isinstance(payload, dict) else None
    if not isinstance(grant, str) or not grant:
        raise HTTPException(status_code=502, detail="Sub2API returned an invalid grant")
    return grant


async def session(grant: str) -> dict:
    payload = await _request("GET", "/api/v1/creative-studio/session", grant=grant)
    if not isinstance(payload, dict) or not payload.get("user_id"):
        raise HTTPException(status_code=502, detail="Sub2API returned an invalid session")
    return payload


async def logout(grant: str | None) -> None:
    if not grant:
        return
    try:
        await _request("POST", "/api/v1/creative-studio/logout", grant=grant)
    except HTTPException:
        pass


@dataclass(frozen=True)
class GatewayConfig:
    base_url: str
    api_key: str
    model: str
    image_model: str | None


async def gateway(grant: str) -> GatewayConfig:
    groups = await _request("GET", "/api/v1/creative-studio/groups", grant=grant)
    if not isinstance(groups, list) or not groups:
        raise HTTPException(status_code=403, detail="当前账号没有可用的 Sub2API 分组")
    wanted = _env("SUB2API_GROUP_ID")
    group = next((item for item in groups if str(item.get("id")) == wanted), None) if wanted else groups[0]
    if not isinstance(group, dict) or not group.get("id"):
        raise HTTPException(status_code=403, detail="当前账号无权使用配置的 Sub2API 分组")
    group_id = str(group["id"])
    key_payload = await _request(
        "POST", f"/api/v1/creative-studio/groups/{group_id}/key?create=1", grant=grant
    )
    api_key = key_payload.get("key") if isinstance(key_payload, dict) else None
    if not isinstance(api_key, str) or not api_key:
        raise HTTPException(status_code=403, detail="无法获取当前用户的 Sub2API 专用 Key")
    model_payload = await _request(
        "GET", f"/api/v1/creative-studio/groups/{group_id}/models", grant=grant
    )
    models = model_payload.get("data", []) if isinstance(model_payload, dict) else model_payload
    names = [item.get("id") for item in models if isinstance(item, dict) and item.get("id")]
    requested = _env("SUB2API_MODEL")
    text_model = requested if requested and requested in names else next(
        (name for name in names if not any(token in name.lower() for token in ("image", "vision", "video", "audio"))),
        names[0] if names else "",
    )
    image_model = _env("SUB2API_IMAGE_MODEL") or next(
        (name for name in names if any(token in name.lower() for token in ("image", "imagen", "flux"))),
        None,
    )
    if not text_model:
        raise HTTPException(status_code=403, detail="当前 Sub2API 分组没有可用文本模型")
    return GatewayConfig(f"{origin()}/v1", api_key, text_model, image_model)
