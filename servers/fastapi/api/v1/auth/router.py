from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse, RedirectResponse
import httpx
import hashlib
import json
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


@API_V1_AUTH_ROUTER.post("/sub2api/callback")
async def sub2api_callback(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    previous: User | None = Depends(read_user_from_cookie),
):
    if not sub2api.enabled():
        raise HTTPException(status_code=404, detail="Sub2API authentication is disabled")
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
    response.delete_cookie("presenton_sub2api_state", path="/")
    return response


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
