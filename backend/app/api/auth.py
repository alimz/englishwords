from fastapi import APIRouter, Request, Response

from app.api.dependencies import Authenticated, Db, Runtime
from app.core.security import SESSION_COOKIE, clear_cookies
from app.schemas import Credentials, ProfileUpdate, Registration, UserView
from app.services.auth import change_name, profile

router = APIRouter()


@router.post("/auth/register", status_code=201, tags=["auth"])
async def register(
    payload: Registration, request: Request, response: Response, db: Db, runtime: Runtime
) -> UserView:
    await runtime.auth.limit(request.client.host if request.client else "unknown", payload.email)
    user, tokens = await runtime.auth.register(db, payload, request.cookies.get(SESSION_COOKIE))
    tokens.set_cookies(response, runtime.settings)
    return user


@router.post("/auth/login", tags=["auth"])
async def login(
    payload: Credentials, request: Request, response: Response, db: Db, runtime: Runtime
) -> UserView:
    await runtime.auth.limit(request.client.host if request.client else "unknown", payload.email)
    user, tokens = await runtime.auth.login(db, payload, request.cookies.get(SESSION_COOKIE))
    tokens.set_cookies(response, runtime.settings)
    return user


@router.post("/auth/logout", status_code=204, tags=["auth"])
async def logout(response: Response, db: Db, auth: Authenticated, runtime: Runtime) -> None:
    await runtime.auth.logout(db, auth)
    clear_cookies(response, runtime.settings)


@router.get("/auth/me", tags=["auth"])
@router.get("/users/me", tags=["users"])
async def current_user(db: Db, auth: Authenticated) -> UserView:
    return await profile(db, auth.user_id)


@router.patch("/users/me", tags=["users"])
async def update_profile(payload: ProfileUpdate, db: Db, auth: Authenticated) -> UserView:
    return await change_name(db, auth.user_id, payload.fullname)
