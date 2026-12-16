from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from aegon.api.errors import install_exception_handlers
from aegon.api.health import router as health_router
from aegon.api.v1.router import router as v1_router
from aegon.core.audit import AuditLog
from aegon.core.config import Settings, get_settings
from aegon.core.logging import configure_logging
from aegon.core.middleware import RequestContextMiddleware
from aegon.core.rate_limit import InMemoryRateLimiter
from aegon.core.tenants import TenantRegistry
from aegon.services.alerts import AlertsService
from aegon.services.deepseek import DeepSeekClient
from aegon.services.llm import LLMClient
from aegon.services.mock_llm import MockLLMClient
from aegon.services.pr_review import PRReviewService
from aegon.services.triage import TriageService

logger = logging.getLogger("aegon.startup")
WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"


def _wire_services(app: FastAPI, llm: LLMClient) -> None:
    settings: Settings = app.state.settings
    app.state.llm = llm
    app.state.pr_service = PRReviewService(llm, settings)
    app.state.triage_service = TriageService(llm, settings)
    app.state.alerts_service = AlertsService(llm, settings)


def create_app(
    settings: Settings | None = None,
    *,
    llm: LLMClient | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.app_log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "service_started",
            extra={
                "environment": settings.app_env,
                "llm_mode": app.state.llm.mode,
                "base_url": settings.deepseek_base_url,
                "model": settings.deepseek_model,
                "live_api_key_configured": settings.has_api_key,
            },
        )
        if app.state.llm.mode == "mock":
            logger.warning(
                "mock_llm_mode_active",
                extra={
                    "detail": "No DEEPSEEK_API_KEY configured; using the deterministic offline provider."
                },
            )
        if settings.app_env == "production" and settings.dev_api_key.get_secret_value() == "sk-local-dev-change-me":
            logger.warning("default_dev_api_key_in_production")
        try:
            yield
        finally:
            await app.state.llm.aclose()
            logger.info("service_stopped")

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Multi-tenant AI security analysis API: pre-merge code guardrail, "
            "vulnerability triage, and alert correlation. Powered by the official "
            "DeepSeek API (deepseek-flash / DeepSeek-V4.1-Flash-1017)."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings
    app.state.tenant_registry = TenantRegistry.from_settings(settings)
    app.state.rate_limiter = InMemoryRateLimiter()
    app.state.audit_log = AuditLog()
    settings.require_live_config()
    if llm is None:
        llm = DeepSeekClient(settings) if settings.effective_llm_mode == "live" else MockLLMClient()
    _wire_services(app, llm)

    install_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "X-API-Key",
                "X-Request-ID",
                "X-DeepSeek-API-Key",
                "Idempotency-Key",
            ],
            expose_headers=[
                "X-Request-ID",
                "X-DeepSeek-Model",
                "X-LLM-Mode",
                "X-Prompt-Tokens",
                "X-Completion-Tokens",
                "X-Total-Tokens",
                "X-Cache-Hit-Tokens",
                "X-RateLimit-Limit",
                "X-RateLimit-Remaining",
                "X-RateLimit-Reset",
            ],
        )

    if WEB_DIST.is_dir():
        @app.get("/", include_in_schema=False)
        async def root_redirect() -> RedirectResponse:
            return RedirectResponse(url="/app")

    app.include_router(health_router)
    app.include_router(v1_router)

    if WEB_DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="web-assets")

        @app.get("/app", include_in_schema=False)
        @app.get("/app/{path:path}", include_in_schema=False)
        async def web_app(path: str = "") -> FileResponse:
            return FileResponse(WEB_DIST / "index.html")

        @app.get("/favicon.svg", include_in_schema=False)
        async def favicon() -> FileResponse:
            return FileResponse(WEB_DIST / "favicon.svg")

    return app


app = create_app()
