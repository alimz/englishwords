import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class InvalidField(BaseModel):
    field: str
    message: str


class Problem(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    code: str
    request_id: str
    errors: list[InvalidField] | None = None


class AppError(Exception):
    def __init__(
        self, status: int, code: str, detail: str, headers: Mapping[str, str] | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.headers = headers


def problem(
    request: Request, error: AppError, errors: list[InvalidField] | None = None
) -> JSONResponse:
    body = Problem(
        title=HTTPStatus(error.status).phrase,
        status=error.status,
        detail=error.detail,
        code=error.code,
        request_id=getattr(request.state, "request_id", "unavailable"),
        errors=errors,
    )
    return JSONResponse(
        status_code=error.status,
        content=body.model_dump(exclude_none=True),
        media_type="application/problem+json",
        headers={"Cache-Control": "no-store", **(error.headers or {})},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, error: AppError) -> JSONResponse:
        return problem(request, error)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        fields = [
            InvalidField(
                field=".".join(str(part) for part in item["loc"]),
                message="Field is required" if item["type"] == "missing" else "Invalid value",
            )
            for item in error.errors()[:20]
        ]
        return problem(
            request,
            AppError(422, "validation_error", "The request contains invalid values."),
            fields,
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> JSONResponse:
        return problem(
            request,
            AppError(
                error.status_code, "http_error", HTTPStatus(error.status_code).phrase, error.headers
            ),
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        return internal_error(request, error)


def internal_error(request: Request, error: Exception) -> JSONResponse:
    # Database exceptions can include bound values. Keep their messages out of request logs.
    logger.error(
        "unhandled_exception",
        extra={
            "request_id": getattr(request.state, "request_id", None),
            "error_type": type(error).__name__,
        },
    )
    return problem(
        request, AppError(500, "internal_error", "The service could not complete the request.")
    )


def error_documents() -> dict[int | str, dict[str, Any]]:
    errors = (400, 401, 403, 404, 409, 413, 415, 422, 429, 500, 503)
    return {
        status: {
            "model": Problem,
            "description": HTTPStatus(status).phrase,
            "content": {"application/problem+json": {}},
        }
        for status in errors
    }
