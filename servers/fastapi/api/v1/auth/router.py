from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
import httpx
import hashlib
import json
import re
import secrets
from urllib.parse import urlsplit

from api.v1.auth.schemas import AuthCredentialsRequest, LoginCredentialsRequest
from api.v1.auth.assets import is_app_data_path_authorized
from api.v1.auth.principal import resolve_request_principal
from api.v1.auth.users import (
    PASSWORD_HELPER,
    get_jwt_strategy,
    read_user_from_cookie,
    serialize_user,
)
from models.sql.user import User
from models.sql.key_value import KeyValueSqlModel
from services.database import get_async_session
from utils.get_env import is_disable_auth_enabled
from api.v1.auth.config import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    persist_admin_credentials,
)
from api.v1.auth.presenton_oauth import PRESENTON_OAUTH_ROUTER
from services import sub2api


API_V1_AUTH_ROUTER = APIRouter(prefix="/api/v1/auth", tags=["Auth"])
API_V1_AUTH_ROUTER.include_router(PRESENTON_OAUTH_ROUTER)


def normalize_username(username: str) -> str:
    return username.strip()


async def _account_count(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(User)) or 0)


def _secure_request(request: Request) -> bool:
    return (
        request.headers.get("x-forwarded-proto", "").lower() == "https"
        or request.url.scheme == "https"
    )


def _set_login_cookie(response: JSONResponse, token: str, request: Request) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=_secure_request(request),
        samesite="lax",
        path="/",
    )


def _safe_return_to(value: str | None) -> str:
    if not isinstance(value, str) or any(ord(c) < 32 for c in value) or not value.startswith("/") or value.startswith("//"):
        return "/"
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or "\\" in value or "\x00" in value:
        return "/"
    return value


def _external_username(subject: str) -> str:
    return "sub2api:" + hashlib.sha256(subject.encode()).hexdigest()[:48]


def _external_state_cookie(request: Request, state: str, return_to: str) -> dict:
    return {
        "key": "presenton_sub2api_state",
        "value": json.dumps({"state": state, "return_to": return_to}, separators=(",", ":")),
        "max_age": 600,
        "httponly": True,
        "secure": _secure_request(request),
        # The one-time callback is a cross-site POST from Sub2API. The
        # short-lived state cookie therefore needs cross-site delivery.
        "samesite": "none",
        "path": "/",
    }


@API_V1_AUTH_ROUTER.get("/status")
async def get_status(
    session: AsyncSession = Depends(get_async_session),
    user: User | None = Depends(read_user_from_cookie),
):
    if is_disable_auth_enabled():
        return {
            "configured": True,
            "authenticated": True,
            "username": "electron",
            "user_id": None,
            "role": "admin",
        }
    external = sub2api.enabled()
    if external and user and not await sub2api.authorized(user):
        user = None
    configured = external or await _account_count(session) > 0
    return {
        "configured": configured,
        "authenticated": user is not None,
        "username": user.username if user else None,
        "user_id": str(user.id) if user else None,
        "role": "admin" if user and user.is_superuser else ("user" if user else None),
        "external_auth": external,
        "login_url": "/api/v1/auth/sub2api/start" if external else None,
    }


@API_V1_AUTH_ROUTER.get("/sub2api/embed")
async def sub2api_embed(request: Request):
    if not sub2api.enabled():
        raise HTTPException(status_code=404, detail="Sub2API authentication is disabled")
    state = sub2api.new_state()
    response = HTMLResponse(f"""<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\"><title>词元PPT</title>
<style>html,body{{margin:0;height:100%;overflow:hidden;background:#0b1020;color:#eef2ff;font-family:system-ui,sans-serif}}.loader{{height:100%;display:grid;place-items:center;position:relative;overflow:hidden;background:radial-gradient(circle at 50% 35%,#303a8c 0,#11172d 42%,#080b16 100%)}}.loader:before,.loader:after{{content:"";position:absolute;width:34vmax;height:34vmax;border:1px solid #9ca8ff55;border-radius:42% 58% 63% 37%;animation:spin 14s linear infinite}}.loader:after{{width:24vmax;height:24vmax;border-color:#e879f955;animation-direction:reverse;animation-duration:10s}}.card{{position:relative;z-index:1;text-align:center;animation:float 2.2s ease-in-out infinite}}.mark{{width:74px;height:54px;margin:auto;border-radius:14px;background:linear-gradient(135deg,#8b5cf6,#22d3ee);box-shadow:0 16px 50px #8b5cf655;position:relative}}.mark:after{{content:"";position:absolute;inset:10px;border:2px solid #fff9;border-radius:6px}}.dots{{margin-top:24px;display:flex;justify-content:center;gap:7px}}.dots i{{width:7px;height:7px;border-radius:50%;background:#c4b5fd;animation:bounce 1s infinite}}.dots i:nth-child(2){{animation-delay:.15s}}.dots i:nth-child(3){{animation-delay:.3s}}@keyframes spin{{to{{transform:rotate(360deg)}}}}@keyframes float{{50%{{transform:translateY(-8px)}}}}@keyframes bounce{{0%,80%,100%{{transform:scale(.6);opacity:.5}}40%{{transform:scale(1);opacity:1}}}}@media (prefers-reduced-motion:reduce){{*,*:before,*:after{{animation:none!important}}}}</style><main class=loader><div class=card><div class=mark></div><p>正在连接词元PPT工作区</p><div class=dots><i></i><i></i><i></i></div></div></main>
<script nonce="{state}">const state="{state}";for(const target of [{sub2api.origin()!r}])parent.postMessage({{type:"creative-studio:authorize",state}},target)</script></html>""")
    response.set_cookie(**_external_state_cookie(request, state, "/"))
    response.headers["Content-Security-Policy"] = f"default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-{state}'; frame-ancestors {sub2api.origin()}"
    response.headers["Cache-Control"] = "no-store"
    return response


@API_V1_AUTH_ROUTER.get("/sub2api/start")
async def start_sub2api_login(request: Request, return_to: str | None = None, switch: bool = False):
    if not sub2api.enabled():
        raise HTTPException(status_code=404, detail="Sub2API authentication is disabled")
    state = sub2api.new_state()
    safe_return = _safe_return_to(return_to)
    response = RedirectResponse(sub2api.start_url(state, switch), status_code=303)
    cookie = _external_state_cookie(request, state, safe_return)
    response.set_cookie(**cookie)
    return response


@API_V1_AUTH_ROUTER.get("/sub2api/callback")
@API_V1_AUTH_ROUTER.post("/sub2api/callback")
async def sub2api_callback(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    previous: User | None = Depends(read_user_from_cookie),
):
    if not sub2api.enabled():
        raise HTTPException(status_code=404, detail="Sub2API authentication is disabled")
    if request.method == "GET":
        proof = re.fullmatch(r"([A-Za-z0-9_-]{43})\.([A-Za-z0-9_-]{43})", request.headers.get("x-desktop-handoff", ""))
        if (request.headers.get("origin") or request.headers.get("sec-fetch-mode") != "navigate"
                or not proof):
            raise HTTPException(status_code=403, detail="Invalid desktop authorization")
        code, state = proof.groups()
        state_data = {"return_to": "/dashboard"}
    else:
        if request.headers.get("origin") != sub2api.origin():
            raise HTTPException(status_code=403, detail="Invalid authorization origin")
        form = await request.form()
        code = str(form.get("code") or "")
        state = str(form.get("state") or "")
        raw_cookie = request.cookies.get("presenton_sub2api_state", "")
        try:
            state_data = json.loads(raw_cookie)
        except (TypeError, ValueError):
            state_data = {}
        if not code or not state or not isinstance(state_data, dict) or state_data.get("state") != state:
            raise HTTPException(status_code=400, detail="Invalid Sub2API authorization state")
    try:
        grant = await sub2api.exchange(code, state)
        profile = await sub2api.session(grant)
    except HTTPException as exc:
        if exc.status_code == 410:
            return RedirectResponse("/api/v1/auth/sub2api/start", status_code=303)
        raise
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Sub2API 连接失败，请重试") from None
    subject = str(profile["user_id"])
    if previous and previous.sub2api_subject != subject:
        await sub2api.logout(previous.sub2api_grant)
        previous.sub2api_grant = None
        previous.auth_version += 1
        session.add(previous)
    user = await session.scalar(select(User).where(User.sub2api_subject == subject))
    if user is None:
        user = User(
            username=_external_username(subject),
            sub2api_subject=subject,
            sub2api_grant=grant,
            hashed_password=PASSWORD_HELPER.hash(secrets.token_urlsafe(32)),
            is_active=True,
            is_verified=True,
            is_superuser=False,
            auth_version=1,
        )
        session.add(user)
    else:
        if not user.is_active:
            await sub2api.logout(grant)
            raise HTTPException(status_code=403, detail="Sub2API account is disabled")
        await sub2api.logout(user.sub2api_grant)
        user.sub2api_grant = grant
        user.auth_version += 1
    await session.commit()
    await session.refresh(user)
    token = await get_jwt_strategy().write_token(user)
    response = RedirectResponse(_safe_return_to(state_data.get("return_to")), status_code=303)
    _set_login_cookie(response, token, request)
    response.headers["Cache-Control"] = "no-store"
    response.delete_cookie("presenton_sub2api_state", path="/")
    return response


@API_V1_AUTH_ROUTER.get("/sub2api/account")
async def sub2api_account(user: User | None = Depends(read_user_from_cookie)):
    if not user or not user.sub2api_grant:
        raise HTTPException(status_code=401, detail="Unauthorized")
    profile = await sub2api.session(user.sub2api_grant)
    account = await sub2api.account(user.sub2api_grant)
    return JSONResponse({
        "username": account.get("username") or profile.get("email"),
        "email": profile.get("email"),
        "balance": account.get("balance"),
        "recharge_url": f"{sub2api.origin()}/purchase",
        "workbench_url": f"{sub2api.origin()}/creative-studio",
    }, headers={"Cache-Control": "private, no-store"})


def _sub2api_preferences_key(user: User) -> str:
    return f"sub2api-model-preferences:{user.id}"


@API_V1_AUTH_ROUTER.get("/sub2api/models")
async def sub2api_models(
    user: User | None = Depends(read_user_from_cookie),
    session: AsyncSession = Depends(get_async_session),
):
    if not user or not user.sub2api_grant:
        raise HTTPException(status_code=401, detail="Unauthorized")
    catalog = await sub2api.model_catalog(user.sub2api_grant)
    key = _sub2api_preferences_key(user)
    record = await session.scalar(select(KeyValueSqlModel).where(KeyValueSqlModel.key == key))
    preferences = record.value if record and isinstance(record.value, dict) else {}
    defaults = sub2api.default_model_preferences(catalog)
    return JSONResponse({"models": catalog, "preferences": {**defaults, **preferences}}, headers={"Cache-Control": "private, no-store"})


@API_V1_AUTH_ROUTER.put("/sub2api/models")
async def save_sub2api_models(
    request: Request,
    user: User | None = Depends(read_user_from_cookie),
    session: AsyncSession = Depends(get_async_session),
):
    if not user or not user.sub2api_grant:
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        preferences = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid model preferences") from None
    if not isinstance(preferences, dict):
        raise HTTPException(status_code=400, detail="Invalid model preferences")
    catalog = await sub2api.model_catalog(user.sub2api_grant)
    text = next((item for item in catalog if item["group_id"] == str(preferences.get("text_group_id")) and item["id"] == preferences.get("text_model") and sub2api._is_text_model(item["id"])), None)
    image = next((item for item in catalog if item["group_id"] == str(preferences.get("image_group_id")) and item["id"] == preferences.get("image_model") and sub2api._is_image_model(item["id"])), None)
    needs_image = any(sub2api._is_image_model(item["id"]) for item in catalog)
    if not text or (not image and (needs_image or preferences.get("image_model") or preferences.get("image_group_id"))):
        raise HTTPException(status_code=403, detail="所选模型不在当前账号可用目录中")
    value = {"text_group_id": text["group_id"], "text_model": text["id"]}
    if image:
        value.update(image_group_id=image["group_id"], image_model=image["id"])
    key = _sub2api_preferences_key(user)
    record = await session.scalar(select(KeyValueSqlModel).where(KeyValueSqlModel.key == key))
    if record:
        record.value = value
    else:
        session.add(KeyValueSqlModel(key=key, value=value))
    await session.commit()
    return JSONResponse({"preferences": value}, headers={"Cache-Control": "private, no-store"})


@API_V1_AUTH_ROUTER.get("/sub2api/runtime")
async def sub2api_runtime(request: Request):
    gateway = getattr(request.state, "sub2api_gateway", None)
    if not gateway:
        raise HTTPException(status_code=404, detail="Sub2API authentication is disabled")
    return JSONResponse({
        "configured": True,
        "config": {
            "LLM": "litellm",
            "LITELLM_BASE_URL": gateway.base_url,
            "LITELLM_MODEL": gateway.model,
            "DISABLE_IMAGE_GENERATION": not gateway.image_model,
            "IMAGE_PROVIDER": "openai_compatible" if gateway.image_model else None,
            "OPENAI_COMPAT_IMAGE_MODEL": gateway.image_model,
        },
    }, headers={"Cache-Control": "private, no-store"})


@API_V1_AUTH_ROUTER.get("/verify")
async def verify_session(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
):
    if is_disable_auth_enabled():
        return {
            "authenticated": True,
            "username": "electron",
            "role": "admin",
            "method": "local",
        }
    principal, user = await resolve_request_principal(request, session)
    if principal is None or user is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    if sub2api.enabled() and (principal.method != "jwt" or not await sub2api.authorized(user)):
        raise HTTPException(status_code=401, detail="Unauthorized")
    original_uri = request.headers.get("x-original-uri")
    if original_uri and not is_app_data_path_authorized(
        original_uri,
        user_id=principal.user_id,
        is_admin=principal.is_admin,
    ):
        raise HTTPException(status_code=403, detail="Asset access denied")
    return {
        "authenticated": True,
        **serialize_user(user),
        "method": principal.method,
    }


@API_V1_AUTH_ROUTER.post("/setup")
async def setup_credentials(
    body: AuthCredentialsRequest,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
):
    if sub2api.enabled():
        raise HTTPException(status_code=404, detail="Local authentication is disabled")
    if await _account_count(session):
        raise HTTPException(status_code=409, detail="Credentials already configured")

    username = normalize_username(body.username)
    if len(username) < 3:
        raise HTTPException(
            status_code=422,
            detail="Username must be at least 3 characters",
        )
    password_hash = PASSWORD_HELPER.hash(body.password)
    user = User(
        username=username,
        hashed_password=password_hash,
        is_active=True,
        is_verified=True,
        is_superuser=True,
        admin_slot="primary",
        auth_version=1,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Credentials already configured",
        )
    await session.commit()
    await session.refresh(user)
    persist_admin_credentials(username, password_hash)
    return {
        "configured": True,
        "authenticated": False,
        "username": user.username,
        "role": "admin",
    }


@API_V1_AUTH_ROUTER.post("/login")
async def login(
    body: LoginCredentialsRequest,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
):
    if sub2api.enabled():
        raise HTTPException(status_code=404, detail="Local authentication is disabled")
    if not await _account_count(session):
        raise HTTPException(status_code=428, detail="Login setup is required")
    username = normalize_username(body.username)
    user = await session.scalar(
        select(User).where(func.lower(User.username) == username.casefold())
    )
    if user is None or not user.is_active:
        PASSWORD_HELPER.hash(body.password)
        raise HTTPException(status_code=401, detail="Unauthorized")

    verified, replacement_hash = PASSWORD_HELPER.verify_and_update(
        body.password, user.hashed_password
    )
    if not verified:
        raise HTTPException(status_code=401, detail="Unauthorized")
    if replacement_hash:
        user.hashed_password = replacement_hash
        await session.commit()
    token = await get_jwt_strategy().write_token(user)
    response = JSONResponse(
        {
            "configured": True,
            "authenticated": True,
            **serialize_user(user),
        }
    )
    _set_login_cookie(response, token, request)
    return response


@API_V1_AUTH_ROUTER.post("/logout")
async def logout(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    user: User | None = Depends(read_user_from_cookie),
):
    if sub2api.enabled() and user is not None:
        await sub2api.logout(user.sub2api_grant)
        user.sub2api_grant = None
        user.auth_version += 1
        session.add(user)
        await session.commit()
    response = JSONResponse({"success": True, "switch_account": sub2api.enabled()})
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        httponly=True,
        secure=_secure_request(request),
        samesite="lax",
        path="/",
    )
    return response

