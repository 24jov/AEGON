from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from aegon.api.deps import (
    AuditLogDep,
    CurrentTenant,
    get_request_llm,
    get_triage_service,
)
from aegon.api.headers import apply_analysis_headers
from aegon.core.audit import AuditEvent, utc_now
from aegon.schemas.triage import (
    SarifTriageRequest,
    SarifTriageResponse,
    TriageFindingRequest,
    TriageFindingResponse,
)
from aegon.services.llm import LLMClient
from aegon.services.triage import TriageService

router = APIRouter()


@router.post(
    "/triage/finding",
    response_model=TriageFindingResponse,
    status_code=status.HTTP_200_OK,
    summary="Triage one scanner finding",
    description=(
        "Filter false positives, assess exploitability and business impact, and return "
        "a prioritized remediation plan for a single scanner finding."
    ),
)
async def triage_finding(
    payload: TriageFindingRequest,
    request: Request,
    response: Response,
    tenant: CurrentTenant,
    audit: AuditLogDep,
    service: Annotated[TriageService, Depends(get_triage_service)],
    llm: Annotated[LLMClient, Depends(get_request_llm)],
) -> TriageFindingResponse:
    result = await service.triage(payload, tenant, request_id=request.state.request_id, llm=llm)
    apply_analysis_headers(response, result.usage, result.runtime)
    response.headers["X-Triage-Outcome"] = result.assessment.outcome
    response.headers["X-Priority"] = result.assessment.priority.value
    await audit.record(
        AuditEvent(
            request_id=result.request_id,
            timestamp=utc_now(),
            tenant_id=tenant.tenant_id,
            plan=tenant.plan,
            endpoint="/v1/triage/finding",
            status="completed",
            findings_total=1,
            findings_blocking=1 if result.assessment.priority.value in {"P0", "P1"} else 0,
            redactions_total=result.data_handling.redactions.total,
            prompt_tokens=result.usage.prompt_tokens,
            completion_tokens=result.usage.completion_tokens,
            cache_hit_tokens=result.usage.cache_hit_tokens,
            upstream_cost_usd=result.usage.upstream_cost_usd,
            zdr=result.data_handling.zdr,
            llm_mode=result.runtime.mode,
            latency_ms=result.runtime.latency_ms,
        )
    )
    return result


@router.post(
    "/triage/sarif",
    response_model=SarifTriageResponse,
    status_code=status.HTTP_200_OK,
    summary="Triage SARIF 2.1.0 results",
    description="Ingest a SARIF document, extract results, and triage up to the requested limit.",
)
async def triage_sarif(
    payload: SarifTriageRequest,
    request: Request,
    response: Response,
    tenant: CurrentTenant,
    audit: AuditLogDep,
    service: Annotated[TriageService, Depends(get_triage_service)],
    llm: Annotated[LLMClient, Depends(get_request_llm)],
) -> SarifTriageResponse:
    result = await service.triage_sarif(payload, tenant, request_id=request.state.request_id, llm=llm)
    apply_analysis_headers(response, result.usage, result.runtime)
    response.headers["X-Triaged-Results"] = str(result.triaged_results)
    await audit.record(
        AuditEvent(
            request_id=result.request_id,
            timestamp=utc_now(),
            tenant_id=tenant.tenant_id,
            plan=tenant.plan,
            endpoint="/v1/triage/sarif",
            status="completed",
            findings_total=result.triaged_results,
            findings_blocking=sum(
                1
                for item in result.items
                if item.assessment.priority.value in {"P0", "P1"}
            ),
            redactions_total=result.data_handling.redactions.total,
            prompt_tokens=result.usage.prompt_tokens,
            completion_tokens=result.usage.completion_tokens,
            cache_hit_tokens=result.usage.cache_hit_tokens,
            upstream_cost_usd=result.usage.upstream_cost_usd,
            zdr=result.data_handling.zdr,
            llm_mode=result.runtime.mode,
            latency_ms=result.runtime.latency_ms,
        )
    )
    return result
