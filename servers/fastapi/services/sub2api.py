from __future__ import annotations

import asyncio
import base64
import re
import os
import secrets
from dataclasses import dataclass, field
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException
from llmai import get_model_capabilities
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


def _client():
    return httpx.AsyncClient(timeout=httpx.Timeout(30.0), follow_redirects=False)


async def _request(method: str, path: str, *, grant: str | None = None, client=None, **kwargs):
    if client is None:
        async with _client() as client:
            return await _request(method, path, grant=grant, client=client, **kwargs)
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
    api_key: str = field(repr=False)
    model: str
    image_model: str | None
    image_key: str | None = field(repr=False)
    provider: str = "litellm"
    image_protocol: str | None = None
    reasoning_effort: str = "default"
    image_settings: dict[str, str] = field(default_factory=dict)

    def public_config(self) -> dict:
        config = {
            "LLM": self.provider,
            "LLM_REASONING_EFFORT": self.reasoning_effort,
            f"{self.provider.upper()}_MODEL": self.model,
            "DISABLE_IMAGE_GENERATION": not self.image_model,
            "IMAGE_PROVIDER": None,
        }
        if self.provider == "litellm":
            config["LITELLM_BASE_URL"] = self.base_url
        if self.image_model:
            for option, value in self.image_settings.items():
                config[f"SUB2API_IMAGE_{option.upper()}"] = value
            if self.image_protocol == "gemini":
                config.update(IMAGE_PROVIDER="gemini_flash", GOOGLE_IMAGE_MODEL=self.image_model)
            else:
                config.update(IMAGE_PROVIDER="openai_compatible", OPENAI_COMPAT_IMAGE_MODEL=self.image_model)
        return config

    def environment(self) -> dict[str, str]:
        config = {k: str(v) for k, v in self.public_config().items() if v is not None}
        config.update({
            "SUB2API_USER_GATEWAY": "1",
            # Leave automatic generation to the existing smart/standard mode.
            "LLM_REASONING_EFFORT": "" if self.reasoning_effort == "default" else self.reasoning_effort,
            "LLM_REASONING_MODE": "" if self.reasoning_effort == "default" else (
                "disabled" if self.reasoning_effort == "none" else "enabled"
            ),
            "LLM_REASONING_BUDGET_TOKENS": "",
            "DISABLE_THINKING": "false",
            "EXTENDED_REASONING": "false",
            f"{self.provider.upper()}_API_KEY": self.api_key,
            "DISABLE_IMAGE_GENERATION": "false" if self.image_model else "true",
        })
        if self.image_model and self.image_key:
            if self.image_protocol == "gemini":
                config["SUB2API_GOOGLE_IMAGE_KEY"] = self.image_key
            else:
                config["OPENAI_COMPAT_IMAGE_API_KEY"] = self.image_key
                config["OPENAI_COMPAT_IMAGE_BASE_URL"] = self.base_url
                config["SUB2API_IMAGE_PROTOCOL"] = self.image_protocol or "images"
        return config


def _route(platform: str, name: str) -> tuple[str, str] | None:
    """Select the wire protocol using the authorized group, never a browser override."""
    model = name.casefold()
    if platform in {"openai", "composite", "imagevideo"} and re.fullmatch(r"gpt-image-[\w.-]+", model):
        return "image", "media" if platform == "imagevideo" else "images"
    if platform in {"gemini", "antigravity", "composite"} and model.startswith("gemini-"):
        if "image" in model or "nano-banana" in model:
            return "image", "gemini"
    if re.search(r"image|nano-banana|audio|video|whisper|embed|rerank|moderation|tts|sora|transcri|realtime|live-|omni", model):
        return None
    if platform in {"anthropic", "antigravity", "composite"} and model.startswith("claude-"):
        return "text", "anthropic"
    if platform in {"gemini", "antigravity", "composite"} and model.startswith("gemini-"):
        return "text", "google"
    if platform in {"openai", "composite", "grok", "deepseek", "ollama_cloud"} and re.match(
        r"^(?:gpt-[456]|o[134]|deepseek[-.]|grok[-.]|qwen[-.]|kimi[-.]|glm[-.]|doubao[-.]|gemini[-.]|claude[-.]|llama[-.]|mistral[-.]|minimax[-.])", model
    ):
        return "text", "litellm"
    return None


def reasoning_levels(protocol: str, model: str) -> list[str]:
    name = model.casefold()
    if protocol == "anthropic" and re.match(r"^claude-(?:opus|sonnet|haiku|mythos|fable)-5(?:[.-]|$)", name):
        return ["low", "medium", "high", "xhigh", "max"]
    if protocol == "google" and name in {"gemini-4-carbon", "gemini-4-argon"}:
        return ["low", "medium", "high"] if name.endswith("carbon") else ["low", "high"]
    if protocol == "anthropic" and name in {"claude-opus-4-6-thinking", "claude-sonnet-4-6-thinking"}:
        name = name.removesuffix("-thinking")
    provider = protocol
    if protocol == "litellm":
        # Sub2API supports newer Astra/Sol models than the bundled catalog.
        if re.fullmatch(r"gpt-6\.(?:3-astra|2-(?:astra|sol))(?:-\d{4}-\d{2}-\d{2})?", name):
            return ["low", "medium", "high", "xhigh", "max"]
        if name == "gpt-6":
            return ["low", "medium", "high"]
        if name == "deepseek-v4.1-flash":
            name = "deepseek-v4-flash"
        provider = "deepseek" if name.startswith("deepseek-") else "openai"
    caps = get_model_capabilities(name, provider=provider)
    if not caps.reasoning.supported:
        return []
    levels = list(caps.reasoning_levels.value or [])
    if caps.reasoning_levels.source == "inferred":
        # llmai converts these to token budgets on older Gemini and Claude models.
        levels = ["low", "medium", "high"]
    if provider == "google" and "minimal" in levels:
        levels.remove("minimal")  # This SDK encodes both minimal and low as LOW.
    if "none" not in levels and any(option.get("type") == "toggle" for option in caps.raw.get("reasoning_options", [])):
        levels.insert(0, "none")
    return levels


def image_options(protocol: str, model: str) -> dict[str, list[str]]:
    """First entry is the default. Never send GPT quality names to Gemini."""
    name = model.casefold()
    if protocol == "gemini" and re.fullmatch(
        r"gemini-(?:3\.1-flash-image|3-pro-image|nano-banana-2\.1)(?:-preview)?", name
    ):
        return {"resolution": ["1K", "2K", "4K"]}
    if not re.fullmatch(r"gpt-image-(?:1(?:\.5|-mini)?|2(?:\.[56])?)(?:-flare|-sunburst)?(?:-\d{4}-\d{2}-\d{2}|-4k)?", name):
        return {}
    if protocol == "media":
        # Common subset of async gateway profiles, including the stricter 2.5 adapter.
        return {"quality": ["high", "medium"]}
    if protocol != "images":
        return {}
    options = {"quality": ["high", "auto", "low", "medium"]}
    if re.match(r"gpt-image-2\.[56]-(?:flare|sunburst)", name):
        options["quality"].extend(["xhigh", "max"])
    if name.startswith("gpt-image-2.6"):
        options["complexity"] = ["high", "medium", "low", "auto"]
    return options


def default_effort(text: dict | None) -> str:
    return "high" if text and "high" in text["reasoning_levels"] else "default"


def image_preferences(image: dict | None, settings: dict) -> dict[str, str]:
    options = image.get("image_options", {}) if image else {}
    return {key: settings[key] if settings.get(key) in values else values[0]
            for key, values in options.items()}


async def model_catalog(grant: str, group_ids: set[str] | None = None) -> list[dict]:
    catalog = []
    async with _client() as client:
        groups = await _request("GET", "/api/v1/creative-studio/groups", grant=grant, client=client)
        eligible = [
            group for group in groups or []
            if (group_ids is None or str(group["id"]) in group_ids)
            and not (group.get("claude_code_only") and group.get("platform") == "anthropic")
        ]
        # Keep the catalog order stable while awaiting independent read-only listings.
        listings = await asyncio.gather(*(
            _request("GET", f"/api/v1/creative-studio/groups/{group['id']}/models", grant=grant, client=client)
            for group in eligible
        ), return_exceptions=True)
    for group, listing in zip(eligible, listings):
        if isinstance(listing, BaseException):
            raise listing
        gid = str(group["id"])
        platform = group.get("platform", "")
        seen = set()
        for item in listing or []:
            model = item.get("id")
            if not isinstance(model, str) or not model or model in seen:
                continue
            route = _route(platform, model)
            if not route:
                continue
            seen.add(model)
            capability, protocol = route
            catalog.append({
                "group_id": gid, "group_name": group.get("name") or gid,
                "rate_multiplier": group.get("effective_rate_multiplier", group.get("rate_multiplier")),
                "image_rate_multiplier": group.get("image_rate_multiplier"),
                "image_price_1k": group.get("image_price_1k"),
                "id": model, "name": item.get("name") or model,
                "capability": capability, "protocol": protocol,
                "image_options": image_options(protocol, model) if capability == "image" else {},
                "reasoning_levels": reasoning_levels(protocol, model) if capability == "text" else [],
            })
    return catalog


def default_model_preferences(catalog: list[dict]) -> dict:
    text_models = [item for item in catalog if item["capability"] == "text"]
    image_models = [item for item in catalog if item["capability"] == "image"]
    text = next((item for item in text_models if item["id"].casefold() == "gpt-6.3-astra" and item.get("rate_multiplier") == 0.3), None)
    text = text or next(iter(text_models), None)
    image = next((item for item in image_models if item["protocol"] == "images" and item.get("image_price_1k") == 0.04 and item.get("image_rate_multiplier") in (None, 1)), None)
    image = image or next(iter(image_models), None)
    return {
        "text_group_id": text["group_id"] if text else "", "text_model": text["id"] if text else "",
        "image_group_id": image["group_id"] if image else "", "image_model": image["id"] if image else "",
        "reasoning_effort": default_effort(text),
        "image_settings": image_preferences(image, {}),
    }


def selected_model(catalog: list[dict], choices: dict, kind: str) -> dict | None:
    return next((item for item in catalog if item["capability"] == kind
                 and item["group_id"] == str(choices.get(f"{kind}_group_id"))
                 and item["id"] == choices.get(f"{kind}_model")), None)


def effective_preferences(catalog: list[dict], preferences: dict) -> dict:
    choices = {**default_model_preferences(catalog), **preferences}
    text = selected_model(catalog, choices, "text")
    effort = preferences.get("reasoning_effort")
    # Legacy "default" was stored even when the user never touched the control.
    if not text or (effort != "auto" and effort not in text["reasoning_levels"]):
        choices["reasoning_effort"] = default_effort(text)
    image = selected_model(catalog, choices, "image")
    choices["image_settings"] = image_preferences(image, preferences.get("image_settings", {}))
    return choices


async def preference_catalog(grant: str, preferences: dict) -> list[dict]:
    # For saved pairs, recheck just those groups against the current authorization.
    groups = None
    if preferences.get("text_group_id") and preferences.get("image_group_id"):
        groups = {str(preferences["text_group_id"]), str(preferences["image_group_id"])}
    return await model_catalog(grant, groups)


async def gateway(grant: str, preferences: dict | None = None) -> GatewayConfig:
    preferences = preferences or {}
    catalog = await preference_catalog(grant, preferences)
    choices = effective_preferences(catalog, preferences)
    text_choice = selected_model(catalog, choices, "text")
    image_choice = selected_model(catalog, choices, "image")
    if not text_choice:
        raise HTTPException(status_code=403, detail="当前分组未授权所选文本模型，请重新选择可用模型")
    if not image_choice and (choices.get("image_group_id") or choices.get("image_model")):
        raise HTTPException(status_code=403, detail="当前分组未授权所选生图模型，请重新选择可用模型")

    return await resolve_gateway(grant, text_choice, image_choice, choices["reasoning_effort"], choices["image_settings"])


async def resolve_gateway(
    grant: str, text_choice: dict, image_choice: dict | None, effort: str, image_settings: dict,
) -> GatewayConfig:
    if effort == "default":
        effort = default_effort(text_choice)
    elif effort == "auto":
        effort = "default"
    elif effort not in text_choice["reasoning_levels"]:
        raise HTTPException(status_code=400, detail="当前对话模型不支持所选思考档位")

    if not isinstance(image_settings, dict) or image_settings != image_preferences(image_choice, image_settings):
        raise HTTPException(status_code=400, detail="当前生图模型不支持所选画质、构图强度或分辨率")

    async def key(gid: str) -> str:
        payload = await _request("POST", f"/api/v1/creative-studio/groups/{gid}/key?create=1", grant=grant)
        if not payload or not payload.get("key"):
            raise HTTPException(status_code=403, detail="无法获取当前用户的分组专用 Key")
        return payload["key"]

    text_key = await key(text_choice["group_id"])
    image_key = None
    if image_choice:
        image_key = text_key if image_choice["group_id"] == text_choice["group_id"] else await key(image_choice["group_id"])
    return GatewayConfig(
        f"{origin()}/v1", text_key, text_choice["id"],
        image_choice["id"] if image_choice else None, image_key,
        text_choice["protocol"], image_choice["protocol"] if image_choice else None,
        reasoning_effort=effort, image_settings=image_settings,
    )
