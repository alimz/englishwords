from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyCookie
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.middleware import MUTATION_METHODS
from app.core.security import SESSION_COOKIE
from app.db.session import Database
from app.integrations.service import Providers
from app.models import AuthSession
from app.services.auth import AuthService

cookie = APIKeyCookie(name=SESSION_COOKIE, scheme_name="SessionCookie", auto_error=False)


@dataclass(frozen=True)
class Resources:
    settings: Settings
    database: Database
    auth: AuthService
    providers: Providers


def resources(request: Request) -> Resources:
    return cast(Resources, request.app.state.resources)


Runtime = Annotated[Resources, Depends(resources)]


async def database(runtime: Runtime) -> AsyncIterator[AsyncSession]:
    async with runtime.database.sessions() as session:
        yield session


Db = Annotated[AsyncSession, Depends(database, scope="function")]


async def auth_session(
    request: Request, db: Db, runtime: Runtime, token: Annotated[str | None, Security(cookie)]
) -> AuthSession:
    return await runtime.auth.authenticate(
        db, token, request.headers.get("X-CSRF-Token"), request.method in MUTATION_METHODS
    )


Authenticated = Annotated[AuthSession, Depends(auth_session, scope="function")]
