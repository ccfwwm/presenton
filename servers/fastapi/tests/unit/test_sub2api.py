import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from services import sub2api


def test_model_defaults_choose_requested_rate_when_available():
    catalog = [
        {"group_id": "1", "id": "gpt-6.3-astra", "rate_multiplier": 0.3},
        {"group_id": "2", "id": "gpt-6.3-astra", "rate_multiplier": 1.0},
        {"group_id": "4", "id": "gpt-image-2", "image_rate_multiplier": 0.04},
        {"group_id": "5", "id": "gpt-image-2", "image_price_1k": 0.04, "image_rate_multiplier": 2},
        {"group_id": "3", "id": "gpt-image-2.6", "image_price_1k": 0.04},
    ]

    for item in catalog:
        item["capability"], item["protocol"] = sub2api._route("openai", item["id"])
    assert sub2api.default_model_preferences(catalog) == {
        "text_group_id": "1",
        "text_model": "gpt-6.3-astra",
        "image_group_id": "3",
        "image_model": "gpt-image-2.6",
    }


def test_gateway_respects_user_catalog_and_key_scope(monkeypatch):
    monkeypatch.setenv("SUB2API_ORIGIN", "https://gateway.example.test")
    async def request(method, path, *, grant, **kwargs):
        if path.endswith("/session"):
            return {"user_id": grant}
        if path.endswith("/groups"):
            return [{"id": grant, "platform": "openai"}]
        assert f"/groups/{grant}/" in path
        if path.endswith("/models"):
            return [{"id": "gpt-4o"}] + ([{"id": "gpt-image-1"}] if grant == "1" else [])
        assert method == "POST"
        return {"key": f"user-{grant}"}

    monkeypatch.setattr(sub2api, "_request", request)
    first = asyncio.run(sub2api.gateway("1"))
    second = asyncio.run(sub2api.gateway("2"))
    assert first.api_key == first.image_key == "user-1"
    assert second.api_key == "user-2"
    assert second.image_key is None
    assert not asyncio.run(sub2api.authorized(SimpleNamespace(sub2api_grant="1", sub2api_subject="2")))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(sub2api.gateway("1", {"text_group_id": "1", "text_model": "unlisted"}))
    assert exc.value.status_code == 403


def test_desktop_callback_requires_navigation_and_exchanges_once(monkeypatch, tmp_path):
    from unittest.mock import AsyncMock, Mock

    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("SUB2API_ORIGIN", "https://gateway.example.test")
    monkeypatch.setenv("SUB2API_SECRET", "s" * 32)
    from api.v1.auth import router

    code, state = "a" * 43, "b" * 43
    headers = {"sec-fetch-mode": "navigate", "x-desktop-handoff": code + "." + state}
    request = SimpleNamespace(method="GET", headers={}, url=SimpleNamespace(scheme="https"))
    exchange = AsyncMock(return_value="test-grant")
    monkeypatch.setattr(sub2api, "exchange", exchange)
    monkeypatch.setattr(sub2api, "session", AsyncMock(return_value={"user_id": "42"}))
    monkeypatch.setattr(sub2api, "logout", AsyncMock())
    monkeypatch.setattr(router, "get_jwt_strategy", lambda: SimpleNamespace(write_token=AsyncMock(return_value="local-token")))
    db = SimpleNamespace(scalar=AsyncMock(return_value=SimpleNamespace(
        is_active=True, sub2api_subject="42", sub2api_grant=None, auth_version=1)),
        add=Mock(), commit=AsyncMock(), refresh=AsyncMock())

    for invalid in [{}, {**headers, "origin": "https://other.test"}, {**headers, "sec-fetch-mode": "cors"},
                    {**headers, "x-desktop-handoff": "!" * 43 + "." + state}]:
        request.headers = invalid
        with pytest.raises(HTTPException) as error:
            asyncio.run(router.sub2api_callback(request, db, None))
        assert error.value.status_code == 403
    exchange.assert_not_awaited()

    request.headers = headers
    response = asyncio.run(router.sub2api_callback(request, db, None))
    exchange.assert_awaited_once_with(code, state)
    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "test-grant" not in str(response.headers)
    assert response.headers["cache-control"] == "no-store"

@pytest.mark.parametrize("platform,model,expected", [
    ("anthropic", "claude-sonnet-4-6", ("text", "anthropic")),
    ("composite", "claude-haiku-4-5", ("text", "anthropic")),
    ("gemini", "gemini-3.8-flash", ("text", "google")),
    ("openai", "gemini-3.8-flash", ("text", "litellm")),
    ("deepseek", "deepseek-v4-pro", ("text", "litellm")),
    ("gemini", "gemini-3.1-flash-image-preview", ("image", "gemini")),
    ("gemini", "gemini-nano-banana-2.1", ("image", "gemini")),
    ("imagevideo", "gpt-image-2", ("image", "media")),
    ("imagevideo", "gemini-omni-flash", None),
    ("gemini", "gemini-embedding-001", None),
    ("gemini", "gemini-tts", None),
    ("anthropic", "gpt-6.3-astra", None),
])
def test_group_protocol(platform, model, expected):
    assert sub2api._route(platform, model) == expected


@pytest.mark.parametrize("provider,model,path,header", [
    ("anthropic", "claude-sonnet-4-6", "/v1/messages", "x-api-key"),
    ("google", "gemini-3.8-flash", "/v1beta/models/gemini-3.8-flash:streamGenerateContent", "x-goog-api-key"),
    ("litellm", "deepseek-flash", "/v1/chat/completions", "authorization"),
])
def test_native_stream_uses_only_scoped_gateway(monkeypatch, provider, model, path, header):
    import httpx
    from llmai.shared import UserMessage
    from services.configured_llm import resolve_configured_llm
    from utils.get_env import use_environment_snapshot

    origin = "https://gateway.example.test"
    config = sub2api.GatewayConfig(origin + "/v1", "test-text", model, "gemini-3-pro-image", "test-image", provider, "gemini")
    assert "test-text" not in str(config.public_config()) and "test-image" not in repr(config)
    visited = []

    def intercept(self, request):
        visited.append((request.url.host, request.url.path, request.headers.get(header)))
        return httpx.Response(403, json={"error": {"message": "test denial", "code": 403}})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", intercept)
    with use_environment_snapshot({"SUB2API_ORIGIN": origin, **config.environment()}):
        resolved = resolve_configured_llm(use_openai_responses_api=True)
        assert resolved.model == model
        with pytest.raises(Exception):
            list(resolved.client.generate(model=model, messages=[UserMessage(content="Hello")], stream=True))
    assert visited == [("gateway.example.test", path, "Bearer test-text" if provider == "litellm" else "test-text")]


def test_mixed_groups_keep_image_credentials_separate(monkeypatch):
    monkeypatch.setenv("SUB2API_ORIGIN", "https://gateway.example.test")
    async def request(method, path, *, grant, **kwargs):
        if path.endswith("/groups"):
            return [{"id": 1, "platform": "gemini"}, {"id": 2, "platform": "gemini"}]
        first = "/groups/1/" in path
        if path.endswith("/models"):
            return [{"id": "gemini-3.8-flash" if first else "gemini-3-pro-image"}]
        return {"key": "text-only" if first else "image-only"}

    monkeypatch.setattr(sub2api, "_request", request)
    config = asyncio.run(sub2api.gateway("user"))
    assert config.environment()["GOOGLE_API_KEY"] == "text-only"
    assert config.environment()["SUB2API_GOOGLE_IMAGE_KEY"] == "image-only"
    assert not any("API_KEY" in key for key in config.public_config())
    with pytest.raises(HTTPException) as error:
        asyncio.run(sub2api.gateway("user", {"image_group_id": "1", "image_model": "gemini-3-pro-image"}))
    assert error.value.status_code == 403


@pytest.mark.parametrize("external", [True, False])
def test_media_task_download_is_bound_to_gateway_and_task(monkeypatch, tmp_path, external):
    from unittest.mock import AsyncMock
    import httpx
    from services.image_generation_service import ImageGenerationService
    from utils.get_env import use_environment_snapshot

    origin = "https://gateway.example.test"
    gateway = sub2api.GatewayConfig(origin + "/v1", "test-text", "gpt-6.3-astra", "gpt-image-2", "test-image", "litellm", "media")
    paths = []

    async def handle(self, request):
        assert request.url.host == "gateway.example.test"
        assert request.headers.get("authorization") == "Bearer test-image"
        paths.append(request.url.path)
        if request.method == "POST":
            return httpx.Response(202, json={"id": "mt_test", "status": "queued"})
        if request.url.path.endswith("/content"):
            return httpx.Response(200, content=b"generated")
        path = "/v1/tasks/mt_test/artifacts/image1/content"
        return httpx.Response(200, json={"id": "mt_test", "status": "completed", "data": [{
            "type": "image", "available": True, "content_url": "https://other.test" + path if external else path,
        }]})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    with use_environment_snapshot({"SUB2API_ORIGIN": origin, **gateway.environment()}):
        service = ImageGenerationService(str(tmp_path))
        result = service.image_gen_func("test", str(tmp_path))
        if external:
            with pytest.raises(HTTPException):
                asyncio.run(result)
        else:
            from pathlib import Path
            assert Path(asyncio.run(result)).read_bytes() == b"generated"
    assert paths[:2] == ["/v1/images/generations", "/v1/tasks/mt_test"]
    assert len(paths) == (2 if external else 3)


def test_google_image_does_not_use_text_key_or_public_google_endpoint(monkeypatch, tmp_path):
    import httpx
    from services.image_generation_service import ImageGenerationService
    from utils.get_env import use_environment_snapshot

    origin = "https://gateway.example.test"
    gateway = sub2api.GatewayConfig(origin + "/v1", "test-text", "gemini-3.8-flash", "gemini-3-pro-image", "test-image", "google", "gemini")
    calls = []

    def handle(self, request):
        calls.append((request.url.host, request.url.path, request.headers.get("x-goog-api-key")))
        return httpx.Response(403, json={"error": {"message": "test denial", "code": 403}})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    with use_environment_snapshot({"SUB2API_ORIGIN": origin, **gateway.environment()}):
        service = ImageGenerationService(str(tmp_path))
        with pytest.raises(Exception):
            asyncio.run(service.image_gen_func("test", str(tmp_path)))
    assert calls == [("gateway.example.test", "/v1beta/models/gemini-3-pro-image:generateContent", "test-image")]
