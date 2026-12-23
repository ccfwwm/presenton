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
