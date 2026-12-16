from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from aegon.api.deps import (
    AuditLogDep,
    CurrentTenant,
    get_alerts_service,
    get_request_llm,
)
from aegon.api.headers import apply_analysis_headers
from aegon.core.audit import AuditEvent, utc_now
from aegon.schemas.alerts import CorrelateAlertsRequest, CorrelateAlertsResponse
from aegon.services.alerts import AlertsService
from aegon.services.llm import LLMClient

router = APIRouter()


@router.post(
    "/alerts/correlate",
    response_model=CorrelateAlertsResponse,
    status_code=status.HTTP_200_OK,
    summary="Correlate SIEM/EDR alerts into an incident",
    description=(
        "Group related signals, build a timeline, extract indicators, and recommend "
        "containment and investigation steps for a batch of alerts."
    ),
)
async def correlate_alerts(
    payload: CorrelateAlertsRequest,
    request: Request,
    response: Response,
    tenant: CurrentTenant,
    audit: AuditLogDep,
    service: Annotated[AlertsService, Depends(get_alerts_service)],
    llm: Annotated[LLMClient, Depends(get_request_llm)],
) -> CorrelateAlertsResponse:
    result = await service.correlate(payload, tenant, request_id=request.state.request_id, llm=llm)
    apply_analysis_headers(response, result.usage, result.runtime)
    response.headers["X-Signal-Count"] = str(result.signal_count)
    response.headers["X-Incident-Severity"] = result.assessment.severity.value
    await audit.record(
        AuditEvent(
            request_id=result.request_id,
            timestamp=utc_now(),
            tenant_id=tenant.tenant_id,
            plan=tenant.plan,
            endpoint="/v1/alerts/correlate",
            status="completed",
            findings_total=result.signal_count,
            findings_blocking=1 if result.assessment.severity.value in {"critical", "high"} else 0,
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
