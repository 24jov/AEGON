from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["Operations"])


@router.get("/healthz", summary="Liveness probe")
async def healthz(request: Request) -> dict:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }


@router.get("/readyz", summary="Readiness probe")
async def readyz(request: Request) -> JSONResponse:
    settings = request.app.state.settings
    llm = getattr(request.app.state, "llm", None)
    problems: list[str] = []
    if llm is None:
        problems.append("LLM provider is not initialized")
    if settings.effective_llm_mode == "live" and not settings.has_api_key:
        problems.append("DEEPSEEK_API_KEY is missing")
    ready = not problems
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "llm_mode": llm.mode if llm else settings.effective_llm_mode,
            "model": settings.deepseek_model,
            "base_url": settings.deepseek_base_url,
            "problems": problems,
        },
    )


@router.get("/", include_in_schema=False)
async def root(request: Request) -> dict:
    settings = request.app.state.settings
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/healthz",
    }
