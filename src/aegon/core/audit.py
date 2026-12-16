from __future__ import annotations

import asyncio
from collections import deque
from datetime import UTC, datetime

from pydantic import Field

from aegon.domain.enums import Plan, Verdict
from aegon.schemas.common import StrictModel


class AuditEvent(StrictModel):
    """Metadata-only audit record.

    Deliberately excludes request/response text, prompts, snippets and finding
    evidence so that audit logs remain useful under a zero-data-retention mode.
    """

    request_id: str
    timestamp: datetime
    tenant_id: str
    plan: Plan
    endpoint: str
    status: str
    verdict: Verdict | None = None
    findings_total: int = 0
    findings_blocking: int = 0
    redactions_total: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    upstream_cost_usd: float = 0.0
    zdr: bool = False
    llm_mode: str
    latency_ms: int = 0


class AuditListResponse(StrictModel):
    events: list[AuditEvent]
    count: int = Field(ge=0)


class AuditLog:
    def __init__(self, max_events: int = 10_000) -> None:
        self._events: deque[AuditEvent] = deque(maxlen=max_events)
        self._lock = asyncio.Lock()

    async def record(self, event: AuditEvent) -> None:
        async with self._lock:
            self._events.append(event)

    async def list_for_tenant(self, tenant_id: str, limit: int = 100) -> list[AuditEvent]:
        async with self._lock:
            events = [event for event in self._events if event.tenant_id == tenant_id]
        return list(reversed(events[-limit:]))


def utc_now() -> datetime:
    return datetime.now(UTC)
