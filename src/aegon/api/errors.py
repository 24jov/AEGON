from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from aegon.core.errors import APIError

logger = logging.getLogger("aegon.errors")


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _error(
    *,
    status_code: int,
    code: str,
    message: str,
    request: Request,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload = {
        "error": {
            "code": code,
            "message": message,
            "request_id": _request_id(request),
            "details": details,
        }
    }
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
        return _error(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            request=request,
            details=exc.details,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's RequestValidationError wrapper has changed its errors()
        # signature across releases; map only the fields we expose so raw
        # request input is never echoed back.
        errors = exc.errors()
        details = {
            "errors": [
                {
                    "path": ".".join(str(part) for part in error.get("loc", ())),
                    "type": error.get("type"),
                    "message": error.get("msg"),
                }
                for error in errors[:50]
            ]
        }
        return _error(
            status_code=422,
            code="validation_error",
            message="The request body or parameters failed validation.",
            request=request,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error(
            status_code=exc.status_code,
            code=f"http_{exc.status_code}",
            message=str(exc.detail),
            request=request,
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_error",
            extra={
                "request_id": _request_id(request),
                "tenant_id": getattr(request.state, "tenant_id", None),
                "method": request.method,
                "path": request.url.path,
            },
        )
        return _error(
            status_code=500,
            code="internal_error",
            message="An unexpected internal error occurred.",
            request=request,
        )
