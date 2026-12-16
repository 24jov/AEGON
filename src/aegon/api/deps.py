from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, Request, Response

from aegon.core.audit import AuditLog
from aegon.core.config import Settings
from aegon.core.errors import AuthenticationError, InvalidInputError, RateLimitExceeded
from aegon.core.rate_limit import InMemoryRateLimiter
from aegon.core.tenants import Tenant, TenantRegistry
from aegon.services.alerts import AlertsService
from aegon.services.deepseek import DeepSeekClient
from aegon.services.llm import LLMClient
from aegon.services.pr_review import PRReviewService
from aegon.services.triage import TriageService


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_tenant_registry(request: Request) -> TenantRegistry:
    return request.app.state.tenant_registry


def get_rate_limiter(request: Request) -> InMemoryRateLimiter:
    return request.app.state.rate_limiter


def get_audit_log(request: Request) -> AuditLog:
    return request.app.state.audit_log


def get_llm(request: Request) -> LLMClient:
    return request.app.state.llm


def get_pr_service(request: Request) -> PRReviewService:
    return request.app.state.pr_service


def get_triage_service(request: Request) -> TriageService:
    return request.app.state.triage_service


def get_alerts_service(request: Request) -> AlertsService:
    return request.app.state.alerts_service


def validate_deepseek_key(value: str | None, *, required: bool = False) -> str | None:
    """Return a normalized user-supplied DeepSeek key, or fail clearly."""

    if value is None:
        if required:
            raise InvalidInputError("Enter a DeepSeek API key.", code="missing_deepseek_key")
        return None
    key = value.strip()
    if not key:
        if required:
            raise InvalidInputError("Enter a DeepSeek API key.", code="missing_deepseek_key")
        return None
    if len(key) > 256 or any(character.isspace() for character in key):
        raise InvalidInputError(
            "The DeepSeek API key looks malformed. Paste the key without spaces or line breaks.",
            code="invalid_deepseek_key",
        )
    return key


async def get_request_llm(
    request: Request,
    x_deepseek_api_key: Annotated[str | None, Header(alias="X-DeepSeek-API-Key")] = None,
) -> AsyncIterator[LLMClient]:
    """Use the browser-supplied DeepSeek key for one request when present.

    Otherwise fall back to the server-configured provider (live or mock). The
    per-request client is closed after the response is sent.
    """

    user_key = validate_deepseek_key(x_deepseek_api_key)
    if not user_key:
        yield request.app.state.llm
        return

    client = DeepSeekClient(request.app.state.settings, api_key=user_key)
    try:
        yield client
    finally:
        await client.aclose()


async def get_current_tenant(
    request: Request,
    response: Response,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> Tenant:
    raw_key = (x_api_key or "").strip()
    if not raw_key and authorization:
        scheme, _, credentials = authorization.partition(" ")
        if scheme.lower() == "bearer" and credentials.strip():
            raw_key = credentials.strip()
    if not raw_key:
        raise AuthenticationError("Provide an API key via X-API-Key or Authorization: Bearer.")

    registry: TenantRegistry = request.app.state.tenant_registry
    tenant = registry.authenticate(raw_key)
    if tenant is None:
        raise AuthenticationError("The supplied API key is not recognized.")

    limiter: InMemoryRateLimiter = request.app.state.rate_limiter
    decision = await limiter.hit(tenant.tenant_id, tenant.rate_limit_rpm)
    response.headers["X-RateLimit-Limit"] = str(decision.limit)
    response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
    response.headers["X-RateLimit-Reset"] = str(decision.reset_at)
    if not decision.allowed:
        raise RateLimitExceeded(
            limit=decision.limit,
            retry_after=decision.retry_after,
            reset_at=decision.reset_at,
        )

    request.state.tenant_id = tenant.tenant_id
    return tenant


CurrentTenant = Annotated[Tenant, Depends(get_current_tenant)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
AuditLogDep = Annotated[AuditLog, Depends(get_audit_log)]
