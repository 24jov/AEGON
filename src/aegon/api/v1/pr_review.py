from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from aegon.api.deps import (
    AuditLogDep,
    CurrentTenant,
    get_pr_service,
    get_request_llm,
)
from aegon.api.headers import apply_analysis_headers
from aegon.core.audit import AuditEvent, utc_now
from aegon.schemas.pr_review import PRReviewRequest, PRReviewResponse
from aegon.services.llm import LLMClient
from aegon.services.pr_review import PRReviewService

router = APIRouter()


@router.post(
    "/pr-review",
    response_model=PRReviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Pre-merge secure code review",
    description=(
        "Analyze a unified diff for security regressions, prioritize findings, "
        "and return an optional suggested patch. The tenant merge policy is enforced server-side."
    ),
)
async def review_pull_request(
    payload: PRReviewRequest,
    request: Request,
    response: Response,
    tenant: CurrentTenant,
    audit: AuditLogDep,
    service: Annotated[PRReviewService, Depends(get_pr_service)],
    llm: Annotated[LLMClient, Depends(get_request_llm)],
) -> PRReviewResponse:
    result = await service.review(payload, tenant, request_id=request.state.request_id, llm=llm)
    apply_analysis_headers(response, result.usage, result.runtime)
    response.headers["X-Review-Verdict"] = result.verdict.value
    response.headers["X-Findings"] = str(len(result.findings))
    await audit.record(
        AuditEvent(
            request_id=result.request_id,
            timestamp=utc_now(),
            tenant_id=tenant.tenant_id,
            plan=tenant.plan,
            endpoint="/v1/pr-review",
            status="completed",
            verdict=result.verdict,
            findings_total=len(result.findings),
            findings_blocking=len(result.blocking_finding_ids),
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
