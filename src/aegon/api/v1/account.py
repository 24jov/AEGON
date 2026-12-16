from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request

from aegon.api.deps import CurrentTenant, validate_deepseek_key
from aegon.schemas.account import DeepSeekKeyStatus, MeResponse
from aegon.schemas.common import TenantSummary
from aegon.services.deepseek import DeepSeekClient

router = APIRouter()


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Authenticated tenant and runtime",
    description="Returns the tenant identity, plan, runtime mode, and available policy profiles.",
)
async def me(
    request: Request,
    tenant: CurrentTenant,
    x_deepseek_api_key: Annotated[str | None, Header(alias="X-DeepSeek-API-Key")] = None,
) -> MeResponse:
    settings = request.app.state.settings
    user_key = validate_deepseek_key(x_deepseek_api_key)
    return MeResponse(
        tenant=TenantSummary(tenant_id=tenant.tenant_id, plan=tenant.plan),
        mode="live" if user_key else request.app.state.llm.mode,
        base_url=settings.deepseek_base_url,
        zdr_default=tenant.zdr_default,
        rate_limit_rpm=tenant.rate_limit_rpm,
        policy_profiles=sorted(tenant.policies),
    )


@router.post(
    "/account/deepseek/verify",
    response_model=DeepSeekKeyStatus,
    summary="Verify a DeepSeek API key",
    description=(
        "Validate a browser-supplied DeepSeek key against the official API using "
        "the Models endpoint. No inference tokens are spent; the key is not stored."
    ),
)
async def verify_deepseek_key(
    request: Request,
    tenant: CurrentTenant,
    x_deepseek_api_key: Annotated[str | None, Header(alias="X-DeepSeek-API-Key")] = None,
) -> DeepSeekKeyStatus:
    key = validate_deepseek_key(x_deepseek_api_key, required=True)
    if key is None:  # pragma: no cover - validate_deepseek_key raises for empty keys
        raise RuntimeError("DeepSeek API key was required")
    settings = request.app.state.settings
    client = DeepSeekClient(settings, api_key=key)
    try:
        await client.verify_key()
    finally:
        await client.aclose()
    return DeepSeekKeyStatus(valid=True, model=settings.deepseek_model)
