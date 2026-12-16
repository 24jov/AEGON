from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from aegon.core.config import Settings
from aegon.core.errors import InvalidPolicyError
from aegon.core.tenants import Tenant
from aegon.domain.enums import Severity, ThinkingMode
from aegon.prompts import alerts as prompts
from aegon.schemas.alerts import (
    AlertCluster,
    ContainmentAction,
    CorrelateAlertsRequest,
    CorrelateAlertsResponse,
    CorrelationAssessment,
    ImpactedAsset,
    Indicator,
    MitreTechnique,
    TimelineEvent,
)
from aegon.schemas.common import (
    DataHandling,
    RedactionSummary,
    RuntimeInfo,
    TenantSummary,
)
from aegon.schemas.llm_outputs import LLMCorrelationOutput
from aegon.services.analysis import call_structured
from aegon.services.billing import build_usage
from aegon.services.llm import LLMClient, LLMRequest
from aegon.services.sanitizer import SanitizationResult, Sanitizer

_RISK_WEIGHT = {
    Severity.CRITICAL: 95,
    Severity.HIGH: 75,
    Severity.MEDIUM: 50,
    Severity.LOW: 25,
    Severity.INFO: 8,
}


def _resolve_thinking(mode: ThinkingMode, *, default: bool = True) -> bool:
    if mode == ThinkingMode.ENABLED:
        return True
    if mode == ThinkingMode.DISABLED:
        return False
    return default


def _risk_score(output: LLMCorrelationOutput) -> int:
    base = _RISK_WEIGHT[output.severity] * (0.55 + 0.45 * output.confidence)
    base *= max(0.35, 1.0 - 0.35 * output.false_positive_likelihood)
    corroboration = min(8, max(0, len(output.clusters) - 1) * 2)
    return max(0, min(100, round(base + corroboration)))


def _alert_payload(alert: Any, include_raw: bool) -> dict[str, Any]:
    payload = alert.model_dump(mode="json", exclude={"raw"} if not include_raw else None)
    if include_raw:
        raw = payload.get("raw") or {}
        if len(json.dumps(raw, ensure_ascii=False)) > 4_000:
            payload["raw"] = {"_truncated": True, "_keys": sorted(raw.keys())[:50]}
        else:
            payload["raw"] = raw
    return payload


def _select_alerts(payload: CorrelateAlertsRequest, settings: Settings) -> tuple[list[Any], int]:
    selected: list[Any] = []
    used = 0
    for alert in payload.alerts[: payload.options.max_alerts]:
        item = _alert_payload(alert, payload.options.include_raw)
        size = len(json.dumps(item, ensure_ascii=False))
        if selected and used + size > settings.max_alert_chars:
            break
        selected.append(alert)
        used += size
    return selected, len(payload.alerts)


def _cluster_id(label: str, alert_ids: list[str]) -> str:
    material = "|".join([label, *sorted(alert_ids)])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:8]


class AlertsService:
    def __init__(self, llm: LLMClient, settings: Settings) -> None:
        self._llm = llm
        self._settings = settings

    async def correlate(
        self,
        payload: CorrelateAlertsRequest,
        tenant: Tenant,
        *,
        request_id: str,
        llm: LLMClient | None = None,
    ) -> CorrelateAlertsResponse:
        started = perf_counter()
        provider = llm or self._llm
        try:
            tenant.policy(payload.policy_profile)
        except KeyError as exc:
            raise InvalidPolicyError(str(exc)) from exc

        selected, total_signals = _select_alerts(payload, self._settings)
        if not selected:
            selected = payload.alerts[:1]
        alert_payloads = [
            _alert_payload(alert, payload.options.include_raw) for alert in selected
        ]
        window_start = payload.window_start or min(alert.timestamp for alert in selected)
        window_end = payload.window_end or max(alert.timestamp for alert in selected)
        environment_context = payload.context
        if len(json.dumps(environment_context, ensure_ascii=False, default=str)) > self._settings.max_context_chars:
            environment_context = {
                "_truncated": True,
                "_keys": sorted(environment_context.keys())[:50],
            }
        raw_prompt = prompts.build_user_prompt(
            alerts=alert_payloads,
            window_start=window_start.isoformat(),
            window_end=window_end.isoformat(),
            environment=payload.environment,
            context=environment_context,
        )
        sanitizer = Sanitizer()
        sanitization = sanitizer.sanitize(raw_prompt)
        thinking = _resolve_thinking(payload.options.thinking)
        zdr = tenant.zdr_default or bool(payload.options.zdr)
        llm_request = LLMRequest(
            task="correlate_alerts",
            system_prompt=prompts.SYSTEM_PROMPT,
            user_prompt=sanitization.text,
            thinking=thinking,
            reasoning_effort=payload.options.reasoning_effort,
            max_tokens=min(self._settings.llm_max_tokens, 8_000),
            user_id=tenant.cache_user_id if not zdr else f"{tenant.cache_user_id}_{request_id[:12]}",
            mock_context={
                "alerts": [
                    {
                        **alert.model_dump(mode="json"),
                        "timestamp": alert.timestamp.isoformat(),
                    }
                    for alert in selected
                ]
            },
        )
        result = await call_structured(
            llm=provider,
            request=llm_request,
            model=LLMCorrelationOutput,
            settings=self._settings,
        )
        output = result.parsed
        assert isinstance(output, LLMCorrelationOutput)

        allowed_ids = {alert.id for alert in selected}
        clusters: list[AlertCluster] = []
        for cluster in output.clusters:
            restored_ids = [sanitization.restore(alert_id) for alert_id in cluster.alert_ids]
            ids = [alert_id for alert_id in dict.fromkeys(restored_ids) if alert_id in allowed_ids]
            if not ids:
                continue
            clusters.append(
                AlertCluster(
                    id=f"clu_{_cluster_id(cluster.label, ids)}",
                    label=cluster.label,
                    alert_ids=ids,
                    rationale=cluster.rationale,
                )
            )
        if not clusters:
            clusters = [
                AlertCluster(
                    id=f"clu_{_cluster_id('all signals', list(allowed_ids))}",
                    label="All supplied signals",
                    alert_ids=sorted(allowed_ids),
                    rationale="Fallback grouping: the model did not return a valid cluster.",
                )
            ]

        timeline: list[TimelineEvent] = []
        for event in output.timeline:
            restored_ids = [sanitization.restore(alert_id) for alert_id in event.alert_ids]
            ids = [alert_id for alert_id in dict.fromkeys(restored_ids) if alert_id in allowed_ids]
            if not ids:
                continue
            timeline.append(
                TimelineEvent(
                    timestamp=event.timestamp,
                    event=event.event,
                    alert_ids=ids,
                    significance=event.significance,
                )
            )
        timeline.sort(key=lambda event: event.timestamp)

        notes = list(output.analyst_notes)
        if len(selected) < total_signals:
            notes.append(
                f"Only {len(selected)} of {total_signals} alerts were analyzed due to the configured batch budget."
            )
        if not timeline:
            notes.append("The model returned no timeline entries tied to input alert ids.")

        incident_material = "|".join(sorted(allowed_ids))
        response = CorrelateAlertsResponse(
            request_id=request_id,
            tenant=TenantSummary(tenant_id=tenant.tenant_id, plan=tenant.plan),
            incident_id=f"inc_{hashlib.sha256(incident_material.encode()).hexdigest()[:16]}",
            assessment=CorrelationAssessment(
                title=output.title,
                summary=output.summary,
                severity=output.severity,
                confidence=output.confidence,
                risk_score=_risk_score(output),
                attack_stage=output.attack_stage,
            ),
            signal_count=total_signals,
            window_start=window_start,
            window_end=window_end,
            clusters=clusters,
            timeline=timeline,
            indicators=list(
                {
                    (item.type, item.value, item.role): Indicator(
                        type=item.type,
                        value=item.value,
                        role=item.role,
                        context=item.context,
                    )
                    for item in output.indicators
                }.values()
            ),
            impacted_assets=[
                ImpactedAsset(type=item.type, name=item.name, impact=item.impact)
                for item in output.impacted_assets
            ],
            mitre_techniques=[
                MitreTechnique(id=item.id, name=item.name)
                for item in {technique.id: technique for technique in output.mitre_techniques}.values()
            ],
            containment_actions=sorted(
                [
                    ContainmentAction(
                        priority=item.priority,
                        action=item.action,
                        rationale=item.rationale,
                        reversible=item.reversible,
                    )
                    for item in output.containment_actions
                ],
                key=lambda item: item.priority,
            )[:10],
            investigation_steps=[
                step.strip() for step in output.investigation_steps if step.strip()
            ][:20],
            false_positive_likelihood=output.false_positive_likelihood,
            analyst_notes=notes[:20],
            data_handling=DataHandling(
                zdr=zdr,
                payload_persisted=False,
                sanitized_before_upstream=True,
                upstream_cache_isolation="per_request" if zdr else "tenant",
                redactions=RedactionSummary(
                    total=sanitization.total,
                    by_type=sanitization.by_type,
                    restored_in_response=True,
                ),
            ),
            usage=build_usage(response=result.response, settings=self._settings),
            runtime=RuntimeInfo(
                base_url=self._settings.deepseek_base_url,
                mode=provider.mode,
                thinking=thinking,
                reasoning_effort=payload.options.reasoning_effort,
                latency_ms=round((perf_counter() - started) * 1000),
                prompt_version=prompts.PROMPT_VERSION,
                upstream_request_id=result.response.upstream_request_id,
            ),
            created_at=datetime.now(UTC),
        )
        return self._restore(response, sanitization)

    @staticmethod
    def _restore(
        response: CorrelateAlertsResponse, sanitization: SanitizationResult
    ) -> CorrelateAlertsResponse:
        return CorrelateAlertsResponse.model_validate(
            sanitization.restore_obj(response.model_dump(mode="json"))
        )
