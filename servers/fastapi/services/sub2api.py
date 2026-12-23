from __future__ import annotations

import re
import base64
import os
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.sql.key_value import KeyValueSqlModel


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


def start_url(state: str, switch: bool) -> str:
    query = urlencode({
        "application": "presenton",
        "target_origin": public_url(),
        "callback_path": "/api/v1/auth/sub2api/callback",
        "state": state,
        "switch_account": "1" if switch else "0",
    })
    return f"{origin()}/creative-studio?{query}"


def _headers(grant: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {secret()}", "X-Creative-Studio-Application": "presenton"}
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
        status = response.status_code if response.status_code in (400, 401, 403, 409, 410, 429) else 502
        raise HTTPException(status_code=status, detail=detail or "Sub2API request failed")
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


async def account(grant: str) -> dict:
    payload = await _request("GET", "/api/v1/creative-studio/account", grant=grant)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="Sub2API returned an invalid account")
    return payload


async def logout(grant: str | None) -> None:
    if not grant:
        return
    try:
        await _request("POST", "/api/v1/creative-studio/logout", grant=grant)
    except (HTTPException, httpx.HTTPError):
        pass


async def authorized(user) -> bool:
    if not user or not user.sub2api_grant:
        return False
    try:
        profile = await session(user.sub2api_grant)
    except HTTPException as exc:
        if exc.status_code in (401, 403, 410):
            return False
        raise
    return str(profile["user_id"]) == user.sub2api_subject


async def user_preferences(session: AsyncSession, user) -> dict:
    key = f"sub2api-model-preferences:{user.id}"
    record = await session.scalar(select(KeyValueSqlModel).where(KeyValueSqlModel.key == key))
    return record.value if record and isinstance(record.value, dict) else {}


@dataclass(frozen=True)
class GatewayConfig:
    base_url: str
    api_key: str
    model: str
    image_model: str | None
    image_key: str | None


async def model_catalog(grant: str) -> list[dict]:
    groups = await _request("GET", "/api/v1/creative-studio/groups", grant=grant)
    catalog = []
    for group in groups or []:
        gid = str(group["id"])
        listing = await _request("GET", f"/api/v1/creative-studio/groups/{gid}/models", grant=grant)
        catalog.extend({"group_id": gid, "group_name": group.get("name", gid), "rate_multiplier": group.get("effective_rate_multiplier", group.get("rate_multiplier")), "image_rate_multiplier": group.get("image_rate_multiplier"), "image_price_1k": group.get("image_price_1k"), "id": item.get("id", ""), "name": item.get("name") or item.get("id", "")} for item in listing or [] if item.get("id"))
    return catalog


def _is_image_model(name: str) -> bool:
    return bool(re.match(r"^gpt-image-[\w.-]+$", name, re.I))


def _is_text_model(name: str) -> bool:
    return bool(re.match(r"^(?:gpt-[456]|o[134]|deepseek[-.]|grok[-.]|qwen[-.]|kimi[-.]|glm[-.]|doubao[-.]|gemini[-.])", name, re.I)) and not re.search(r"image|vision|nano-banana|audio|video|whisper|rerank|moderation|tts|sora", name, re.I)


def default_model_preferences(catalog: list[dict]) -> dict:
    text_models = [item for item in catalog if _is_text_model(item["id"])]
    image_models = [item for item in catalog if _is_image_model(item["id"])]
    text = next((item for item in text_models if item["id"].casefold() == "gpt-6.3-astra" and item.get("rate_multiplier") == 0.3), None)
    text = text or next(iter(text_models), None)
    image = next((item for item in image_models if item.get("image_price_1k") == 0.04 and item.get("image_rate_multiplier") in (None, 1)), None)
    image = image or next(iter(image_models), None)
    return {"text_group_id": text["group_id"] if text else "", "text_model": text["id"] if text else "", "image_group_id": image["group_id"] if image else "", "image_model": image["id"] if image else ""}


async def gateway(grant: str, preferences: dict | None = None) -> GatewayConfig:
    catalog = await model_catalog(grant)
    choices = {**default_model_preferences(catalog), **(preferences or {})}
    text_choice = next((item for item in catalog if item["group_id"] == str(choices.get("text_group_id")) and item["id"] == choices.get("text_model") and _is_text_model(item["id"])), None)
    image_choice = next((item for item in catalog if item["group_id"] == str(choices.get("image_group_id")) and item["id"] == choices.get("image_model") and _is_image_model(item["id"])), None)
    if not text_choice:
        raise HTTPException(status_code=403, detail="当前分组未授权所选文本模型，请重新选择可用模型")

    async def key(gid: str) -> str:
        payload = await _request("POST", f"/api/v1/creative-studio/groups/{gid}/key?create=1", grant=grant)
        if not payload or not payload.get("key"):
            raise HTTPException(status_code=403, detail="无法获取当前用户的分组专用 Key")
        return payload["key"]

    text_key = await key(text_choice["group_id"])
    image_key = None
    if image_choice:
        image_key = text_key if image_choice["group_id"] == text_choice["group_id"] else await key(image_choice["group_id"])
    return GatewayConfig(f"{origin()}/v1", text_key, text_choice["id"], image_choice["id"] if image_choice else None, image_key)
