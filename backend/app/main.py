import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from anyio import sleep
from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.dependencies import Resources
from app.api.router import router
from app.core.config import Settings
from app.core.errors import error_documents, register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import CSP, RequestMiddleware
from app.db.session import create_database
from app.integrations.service import Providers
from app.services.auth import AuthService, prune_auth_records
from app.services.study import prune_study_records

logger = logging.getLogger(__name__)
PREFIX = "/api/v1"


async def maintain(resources: Resources) -> None:
    while True:
        await sleep(60)
        try:
            await prune_auth_records(resources.database.sessions)
            await prune_study_records(resources.database.sessions)
        except (SQLAlchemyError, OSError) as error:
            logger.warning("maintenance_failed", extra={"error_type": type(error).__name__})


def create_app(
    settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(config.log_level, config.app_env == "production")
        database = create_database(
            config.database_url, config.db_pool_size, config.db_max_overflow, config.db_pool_timeout
        )
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(
                    config.external_read_timeout, connect=config.external_connect_timeout
                ),
                limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
                follow_redirects=False,
                trust_env=False,
                transport=transport,
                headers={
                    "User-Agent": f"Englishwords/{config.app_version}",
                    "Accept-Encoding": "identity",
                },
            ) as client:
                # Build the password verifier on this event loop so its capacity limiter belongs to it.
                resources = Resources(
                    config,
                    database,
                    AuthService(database.sessions, config),
                    Providers(config, client),
                )
                app.state.resources = resources
                maintenance = (
                    asyncio.create_task(maintain(resources)) if config.app_env != "test" else None
                )
                try:
                    yield
                finally:
                    if maintenance is not None:
                        maintenance.cancel()
                        await asyncio.gather(maintenance, return_exceptions=True)
                    await resources.providers.close()
        finally:
            await database.engine.dispose()

    app = FastAPI(
        title=config.app_name,
        version=config.app_version,
        lifespan=lifespan,
        openapi_url=f"{PREFIX}/openapi.json",
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
    )
    app.include_router(router, prefix=PREFIX, responses=error_documents())
    default_openapi = app.openapi

    def openapi() -> dict[str, Any]:
        schema = default_openapi()
        for path in schema["paths"].values():
            for method, operation in path.items():
                for response in operation.get("responses", {}).values():
                    media = response.get("content", {})
                    if "application/problem+json" in media and "application/json" in media:
                        media["application/problem+json"] = media.pop("application/json")
                if method in {"post", "put", "patch", "delete"}:
                    parameters = operation.setdefault("parameters", [])
                    if operation.get("security") and not any(
                        p["name"] == "X-CSRF-Token" for p in parameters
                    ):
                        parameters.append(
                            {
                                "name": "X-CSRF-Token",
                                "in": "header",
                                "required": True,
                                "schema": {"type": "string"},
                                "description": "Value of the ew_csrf cookie.",
                            }
                        )
        return schema

    app.openapi = openapi  # type: ignore[method-assign]
    register_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.trusted_hosts)
    app.add_middleware(RequestMiddleware, settings=config)

    if config.app_env != "production":

        @app.get(f"{PREFIX}/docs", include_in_schema=False)
        async def swagger() -> HTMLResponse:
            response = get_swagger_ui_html(
                openapi_url=f"{PREFIX}/openapi.json", title=f"{config.app_name} API"
            )
            response.headers["Content-Security-Policy"] = (
                CSP + "; script-src 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'unsafe-inline' https://cdn.jsdelivr.net; img-src data: https://fastapi.tiangolo.com; connect-src 'self'"
            )
            return response

    return app


app = create_app()
