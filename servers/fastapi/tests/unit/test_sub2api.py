import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from services import sub2api


def test_gateway_respects_user_catalog_and_key_scope(monkeypatch):
    monkeypatch.setenv("SUB2API_ORIGIN", "https://gateway.example.test")
    for field in ("SUB2API_GROUP_ID", "SUB2API_MODEL", "SUB2API_IMAGE_MODEL"):
        monkeypatch.delenv(field, raising=False)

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
    monkeypatch.setenv("SUB2API_MODEL", "unlisted")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(sub2api.gateway("1"))
    assert exc.value.status_code == 403
    monkeypatch.delenv("SUB2API_MODEL")
    monkeypatch.setenv("SUB2API_GROUP_ID", "1")
    with pytest.raises(HTTPException):
        asyncio.run(sub2api.gateway("2"))
