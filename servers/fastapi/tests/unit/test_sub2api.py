import asyncio
import json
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
        item["reasoning_levels"] = sub2api.reasoning_levels(item["protocol"], item["id"]) if item["capability"] == "text" else []
        item["image_options"] = sub2api.image_options(item["protocol"], item["id"])
    assert sub2api.default_model_preferences(catalog) == {
        "text_group_id": "1",
        "text_model": "gpt-6.3-astra",
        "reasoning_effort": "high",
        "image_settings": {"quality": "high", "complexity": "high"},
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


def test_model_effort_is_validated_before_key_issue_and_scoped_to_account(monkeypatch, tmp_path):
    from unittest.mock import AsyncMock, Mock

    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("SUB2API_ORIGIN", "https://gateway.example.test")
    from api.v1.auth import router

    async def request(method, path, **kwargs):
        if path.endswith("/groups"):
            return [{"id": 1, "platform": "openai"}]
        if path.endswith("/models"):
            return [{"id": "gpt-6.3-astra"}, {"id": "gpt-4o"}]
        assert method == "POST"
        return {"key": "test-scoped"}

    api = AsyncMock(side_effect=request)
    monkeypatch.setattr(sub2api, "_request", api)
    user = SimpleNamespace(id="42", sub2api_grant="grant")
    session = SimpleNamespace(scalar=AsyncMock(return_value=None), add=Mock(), commit=AsyncMock())
    prefs = {"text_group_id": "1", "text_model": "gpt-6.3-astra"}
    def save(**changes):
        req = SimpleNamespace(json=AsyncMock(return_value={**prefs, **changes}))
        return asyncio.run(router.save_sub2api_models(req, user, session))

    for change in [{"reasoning_effort": "none"}, {"reasoning_effort": ["high"]},
                   {"reasoning_effort": "high", "text_model": "gpt-4o"}]:
        with pytest.raises(HTTPException) as error:
            save(**change)
        assert error.value.status_code == 400
    assert all(call.args[0] == "GET" for call in api.await_args_list)
    session.commit.assert_not_awaited()
    response = save(reasoning_effort="xhigh")
    record = session.add.call_args.args[0]
    assert record.key == "sub2api-model-preferences:42"
    assert record.value == {**prefs, "reasoning_effort": "xhigh"}
    assert json.loads(response.body)["config"]["LLM_REASONING_EFFORT"] == "xhigh"
    assert b"test-scoped" not in response.body
    session.scalar.return_value = record
    data = json.loads(asyncio.run(router.sub2api_models(user, session)).body)
    assert data["models"][0]["reasoning_levels"] == ["low", "medium", "high", "xhigh", "max"]
    assert data["models"][1]["reasoning_levels"] == []
    assert data["preferences"]["reasoning_effort"] == "xhigh"
    assert asyncio.run(sub2api.gateway("grant", record.value)).reasoning_effort == "xhigh"
    record.value = {**prefs, "reasoning_effort": "obsolete"}
    assert asyncio.run(sub2api.gateway("grant", record.value)).reasoning_effort == "high"
    assert json.loads(save().body)["preferences"]["reasoning_effort"] == "high"
    assert json.loads(save(reasoning_effort="default").body)["preferences"]["reasoning_effort"] == "high"
    assert json.loads(save(reasoning_effort="auto").body)["preferences"]["reasoning_effort"] == "auto"
    assert asyncio.run(sub2api.gateway("grant", record.value)).reasoning_effort == "default"
    assert json.loads(save(text_model="gpt-4o").body)["preferences"]["reasoning_effort"] == "default"


@pytest.mark.parametrize("provider,model,effort,expected", [
    ("litellm", "gpt-6.3-astra", "default", {}),
    ("anthropic", "claude-opus-5-6", "high", {"thinking": {"type": "adaptive"}, "output_config": {"effort": "high"}}),
    ("anthropic", "claude-sonnet-4-6-thinking", "high", {"thinking": {"type": "adaptive"}, "output_config": {"effort": "high"}}),
    ("litellm", "gpt-6", "high", {"reasoning_effort": "high"}),
    ("litellm", "gpt-6.3-astra", "high", {"reasoning_effort": "high"}),
    ("litellm", "deepseek-v4.1-flash", "high", {"thinking": {"type": "enabled"}, "reasoning_effort": "high"}),
    ("google", "gemini-3.8-flash", "high", {"thinking_level": "HIGH"}),
    ("litellm", "gpt-6.3-astra", "max", {"reasoning_effort": "max"}),
    ("litellm", "gpt-5.4", "none", {"reasoning_effort": "none"}),
    ("litellm", "deepseek-flash", "none", {"thinking": {"type": "disabled"}}),
    ("litellm", "deepseek-flash", "high", {"thinking": {"type": "enabled"}, "reasoning_effort": "high"}),
    ("anthropic", "claude-sonnet-4-6", "none", {"thinking": {"type": "disabled"}}),
    ("anthropic", "claude-sonnet-4-6", "medium", {"thinking": {"type": "adaptive"}, "output_config": {"effort": "medium"}}),
    ("anthropic", "claude-opus-4-7", "xhigh", {"thinking": {"type": "adaptive"}, "output_config": {"effort": "xhigh"}}),
    ("anthropic", "claude-opus-5-6", "low", {"thinking": {"type": "adaptive"}, "output_config": {"effort": "low"}}),
    ("google", "gemini-3.8-flash", "low", {"thinking_level": "LOW"}),
    ("google", "gemini-2.5-flash", "medium", {"thinking_budget": 4096}),
])
def test_effort_reaches_standard_and_smart_streams(monkeypatch, provider, model, effort, expected):
    import httpx
    from llmai.shared import UserMessage, JSONSchemaResponse
    from services.configured_llm import resolve_configured_llm
    from utils.get_env import use_environment_snapshot
    from utils.llm_calls.generate_smart_presentation import get_smart_reasoning_config
    from utils.llm_utils import get_generate_kwargs

    assert effort == "default" or effort in sub2api.reasoning_levels(provider, model)
    origin = "https://gateway.example.test"
    config = sub2api.GatewayConfig(origin + "/v1", "test-text", model, None, None, provider, reasoning_effort=effort)
    bodies = []
    def intercept(self, request):
        bodies.append(json.loads(request.content))
        return httpx.Response(403, json={"error": {"message": "test denial", "code": 403}})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", intercept)
    with use_environment_snapshot({"SUB2API_ORIGIN": origin, "LLM_REASONING_BUDGET_TOKENS": "128",
                                   "EXTENDED_REASONING": "true", **config.environment()}):
        client = resolve_configured_llm().client
    reasoning, supported = get_smart_reasoning_config(model, client)
    assert supported == (effort not in ("none", "default"))
    schema = JSONSchemaResponse(name="response", json_schema={"type": "object", "properties": {}}, strict=False)
    for smart in (False, True):
        kwargs = get_generate_kwargs(client=client, model=model, messages=[UserMessage(content="Hello")],
                                     response_format=None if smart else schema, stream=True,
                                     reasoning=reasoning if smart else None)
        with pytest.raises(Exception):
            list(client.generate(**kwargs))
        assert len(bodies) == 1
        body = bodies.pop()
        if provider == "google":
            thinking = body["generationConfig"]["thinkingConfig"]
            assert expected.items() <= thinking.items()
        else:
            assert {k: body[k] for k in ("thinking", "output_config", "reasoning_effort") if k in body} == expected
        if provider == "anthropic":
            assert body["cache_control"] == {"type": "ephemeral"}
        if provider == "anthropic" and effort != "none" and not smart:
            assert body["tool_choice"] == {"type": "auto"}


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
    gateway = sub2api.GatewayConfig(origin + "/v1", "test-text", "gpt-6.3-astra", "gpt-image-2", "test-image", "litellm", "media", image_settings={"quality": "high"})
    paths = []

    async def handle(self, request):
        assert request.url.host == "gateway.example.test"
        assert request.headers.get("authorization") == "Bearer test-image"
        paths.append(request.url.path)
        if request.method == "POST":
            assert json.loads(request.content)["quality"] == "high"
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
    gateway = sub2api.GatewayConfig(origin + "/v1", "test-text", "gemini-3.8-flash", "gemini-3-pro-image", "test-image", "google", "gemini", image_settings={"resolution": "2K"})
    calls = []

    def handle(self, request):
        content = json.loads(request.content)
        calls.append((request.url.host, request.url.path, request.headers.get("x-goog-api-key"), content["generationConfig"]["imageConfig"]))
        return httpx.Response(403, json={"error": {"message": "test denial", "code": 403}})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    with use_environment_snapshot({"SUB2API_ORIGIN": origin, **gateway.environment()}):
        service = ImageGenerationService(str(tmp_path))
        with pytest.raises(Exception):
            asyncio.run(service.image_gen_func("test", str(tmp_path)))
    assert calls == [("gateway.example.test", "/v1beta/models/gemini-3-pro-image:generateContent", "test-image", {"imageSize": "2K"})]


@pytest.mark.parametrize("model,settings,expected", [
    ("gpt-image-2.5-flare", {"quality": "xhigh"}, {"quality": "xhigh"}),
    ("gpt-image-2.6-sunburst", {"quality": "max", "complexity": "low"}, {"quality": "max", "complexity": "low"}),
    ("gpt-image-2.6-flare", {"quality": "high", "complexity": "auto"}, {"quality": "high"}),
])
def test_sync_image_settings_reach_gateway_on_size_retry(monkeypatch, tmp_path, model, settings, expected):
    import httpx
    from services.image_generation_service import ImageGenerationService
    from utils.get_env import use_environment_snapshot

    gateway = sub2api.GatewayConfig("https://gateway.example.test/v1", "text", "gpt-6", model, "image",
                                   image_protocol="images", image_settings=settings)
    bodies = []

    async def intercept(self, request):
        assert request.headers["authorization"] == "Bearer image"
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            return httpx.Response(400, json={"error": {"message": "unsupported size"}})
        return httpx.Response(200, json={"data": [{"b64_json": "YWJj"}]})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", intercept)
    with use_environment_snapshot(gateway.environment()):
        service = ImageGenerationService(str(tmp_path))
        asyncio.run(service.image_gen_func("test", str(tmp_path), target_size=(800, 450)))
    assert [b["size"] for b in bodies] == ["1536x1024", "1024x1024"]
    for body in bodies:
        assert {key: body[key] for key in ("quality", "complexity") if key in body} == expected


def test_image_settings_scoped_to_authorized_protocol(monkeypatch):
    from unittest.mock import AsyncMock

    api = AsyncMock()
    monkeypatch.setattr(sub2api, "_request", api)
    text = {"group_id": "1", "id": "claude-opus-5-6", "capability": "text", "reasoning_levels": ["high", "medium"]}
    for protocol, model, supported, invalid in [
        ("images", "gpt-image-2.6-flare", {"quality": "high", "complexity": "high"}, {"quality": "4K"}),
        ("media", "gpt-image-2.5", {"quality": "high"}, {"quality": "max"}),
        ("gemini", "gemini-nano-banana-2.1", {"resolution": "1K"}, {"quality": "high"}),
        ("gemini", "gemini-3.1-flash-image-preview", {"resolution": "1K"}, {"resolution": "8K"}),
        ("gemini", "gemini-2.5-flash-image", {}, {"resolution": "4K"}),
    ]:
        image = {"group_id": "2", "id": model, "protocol": protocol, "capability": "image",
                 "image_options": sub2api.image_options(protocol, model)}
        for old, new in [("default", "high"), ("medium", "medium"), ("auto", "auto")]:
            prefs = sub2api.effective_preferences([text, image], {"reasoning_effort": old, "image_settings": invalid})
            assert prefs["reasoning_effort"] == new
            assert prefs["image_settings"] == supported
        with pytest.raises(HTTPException) as exc:
            asyncio.run(sub2api.resolve_gateway("grant", text, image, "high", invalid))
        assert exc.value.status_code == 400
    api.assert_not_awaited()


def test_smart_edit_keeps_claude_prefix_and_effort_across_requests(monkeypatch):
    import httpx
    import uuid
    from llmai.shared import SystemMessage, UserMessage
    from services.chat.context_budget import ChatContextBudget
    from services.chat.service import PresentationChatService
    from services.configured_llm import resolve_configured_llm
    from utils.get_env import use_environment_snapshot

    app = PresentationChatService(None, uuid.uuid4(), None, presentation_type="smart")
    model = "claude-opus-5-6"
    origin = "https://gateway.example.test"
    config = sub2api.GatewayConfig(origin + "/v1", "text", model, None, None, "anthropic", reasoning_effort="high")
    bodies = []

    def capture(self, request):
        bodies.append(json.loads(request.content))
        return httpx.Response(403, json={"error": {"message": "test denial", "code": 403}})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", capture)

    async def run():
        with use_environment_snapshot({"SUB2API_ORIGIN": origin, **config.environment()}):
            client = resolve_configured_llm().client
        for question in ["inspect", "edit"]:
            messages = [SystemMessage(content="stable"), UserMessage(content=question)]
            with pytest.raises(Exception):
                async for _ in app._generate_budgeted(
                    client=client, model=model, messages=messages, budget=ChatContextBudget(200000, 8192),
                    tools=app._tools.get_tool_definitions(), stream=True,
                ):
                    pass

    asyncio.run(run())
    assert len(bodies) == 2
    assert bodies[0]["tools"] == bodies[1]["tools"]
    assert bodies[0]["messages"] != bodies[1]["messages"]
    for body in bodies:
        assert body["system"] == [{"type": "text", "text": "stable", "cache_control": {"type": "ephemeral"}}]
        assert body["cache_control"] == {"type": "ephemeral"}
        assert body["output_config"]["effort"] == "high"
        assert body["thinking"] == {"type": "adaptive"}
