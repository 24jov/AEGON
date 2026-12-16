from __future__ import annotations

from fastapi import APIRouter, Query

from aegon.api.deps import AuditLogDep, CurrentTenant
from aegon.core.audit import AuditListResponse

router = APIRouter()


@router.get(
    "/audit/events",
    response_model=AuditListResponse,
    summary="List tenant audit metadata",
    description="Returns metadata-only audit events for the authenticated tenant, newest first.",
)
async def list_audit_events(
    tenant: CurrentTenant,
    audit: AuditLogDep,
    limit: int = Query(default=50, ge=1, le=200),
) -> AuditListResponse:
    events = await audit.list_for_tenant(tenant.tenant_id, limit=limit)
    return AuditListResponse(events=events, count=len(events))
