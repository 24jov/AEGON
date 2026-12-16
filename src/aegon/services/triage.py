from __future__ import annotations

import hashlib
import re
from collections import Counter
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from aegon.core.config import Settings
from aegon.core.errors import InvalidInputError, InvalidPolicyError
from aegon.core.tenants import Tenant
from aegon.domain.enums import Priority, ThinkingMode
from aegon.prompts import triage as prompts
from aegon.schemas.common import (
    DataHandling,
    RedactionSummary,
    Remediation,
    RuntimeInfo,
    SuggestedPatch,
    TenantSummary,
    Usage,
)
from aegon.schemas.llm_outputs import LLMTriageOutput
from aegon.schemas.triage import (
    BusinessImpact,
    Exploitability,
    SarifTriageRequest,
    SarifTriageResponse,
    TriageAssessment,
    TriageFindingRequest,
    TriageFindingResponse,
    TriageOptions,
)
from aegon.services.analysis import call_structured
from aegon.services.billing import build_usage
from aegon.services.diff import normalize_path, render_context_snippets
from aegon.services.llm import LLMClient, LLMRequest
from aegon.services.pr_review import _policy_payload, _policy_summary
from aegon.services.sanitizer import SanitizationResult, Sanitizer


def _resolve_thinking(mode: ThinkingMode, *, default: bool = False) -> bool:
    if mode == ThinkingMode.ENABLED:
        return True
    if mode == ThinkingMode.DISABLED:
        return False
    return default


def _patch(value: str | None, enabled: bool) -> SuggestedPatch | None:
    if not enabled or not value or "@@" not in value:
        return None
    candidate = value.strip()
    if "```" in candidate:
        candidate = re.sub(r"^```(?:diff)?\s*", "", candidate)
        candidate = re.sub(r"\s*```$", "", candidate).strip()
    if not candidate.startswith(("diff --git", "--- ", "@@")):
        return None
    return SuggestedPatch(diff=candidate)


def _finding_id(payload: TriageFindingRequest) -> str:
    finding = payload.finding
    material = "|".join(
        [
            finding.scanner,
            finding.rule_id,
            normalize_path(finding.file),
            str(finding.start_line),
            finding.message[:500],
        ]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def _risk_score(output: LLMTriageOutput) -> int:
    if output.outcome == "false_positive":
        return 0
    return max(0, min(100, round(output.exploitability.score * 6 + output.business_impact.score * 4)))


def _priority(risk: int, outcome: str) -> Priority:
    if outcome == "false_positive":
        return Priority.P4
    if risk >= 85:
        return Priority.P0
    if risk >= 70:
        return Priority.P1
    if risk >= 50:
        return Priority.P2
    if risk >= 30:
        return Priority.P3
    return Priority.P4


def _remediation(output: LLMTriageOutput, include_patch: bool) -> Remediation | None:
    if output.remediation is None:
        return None
    steps = [item.strip() for item in output.remediation.steps if item.strip()]
    return Remediation(
        summary=output.remediation.summary.strip(),
        steps=steps[:10],
        verification=output.remediation.verification,
        patch=_patch(output.remediation.patch, include_patch),
    )


def _sum_usage(usages: list[Usage]) -> Usage:
    if not usages:
        return Usage()
    return Usage(
        prompt_tokens=sum(item.prompt_tokens for item in usages),
        completion_tokens=sum(item.completion_tokens for item in usages),
        total_tokens=sum(item.total_tokens for item in usages),
        cache_hit_tokens=sum(item.cache_hit_tokens for item in usages),
        cache_miss_tokens=sum(item.cache_miss_tokens for item in usages),
        reasoning_tokens=sum(item.reasoning_tokens for item in usages),
        credits=round(sum(item.credits for item in usages), 6),
        upstream_cost_usd=round(sum(item.upstream_cost_usd for item in usages), 8),
        rate_card=usages[-1].rate_card,
    )


class TriageService:
    def __init__(self, llm: LLMClient, settings: Settings) -> None:
        self._llm = llm
        self._settings = settings

    async def triage(
        self,
        payload: TriageFindingRequest,
        tenant: Tenant,
        *,
        request_id: str,
        llm: LLMClient | None = None,
    ) -> TriageFindingResponse:
        started = perf_counter()
        provider = llm or self._llm
        try:
            policy = tenant.policy(payload.policy_profile)
        except KeyError as exc:
            raise InvalidPolicyError(str(exc)) from exc

        context_text, _ = render_context_snippets(
            payload.code_context, self._settings.max_context_chars
        )
        finding_payload = payload.finding.model_dump(mode="json")
        raw_prompt = prompts.build_user_prompt(
            finding=finding_payload,
            code_context=context_text,
            policy=_policy_payload(policy),
            include_patch=payload.options.include_patch,
        )
        sanitizer = Sanitizer()
        sanitization = sanitizer.sanitize(raw_prompt)
        thinking = _resolve_thinking(payload.options.thinking)
        zdr = tenant.zdr_default or bool(payload.options.zdr)
        llm_request = LLMRequest(
            task="triage_finding",
            system_prompt=prompts.SYSTEM_PROMPT,
            user_prompt=sanitization.text,
            thinking=thinking,
            reasoning_effort=payload.options.reasoning_effort,
            max_tokens=min(self._settings.llm_max_tokens, 6_000),
            user_id=tenant.cache_user_id if not zdr else f"{tenant.cache_user_id}_{request_id[:12]}",
            mock_context={"finding": finding_payload, "code": context_text},
        )
        result = await call_structured(
            llm=provider,
            request=llm_request,
            model=LLMTriageOutput,
            settings=self._settings,
        )
        output = result.parsed
        assert isinstance(output, LLMTriageOutput)

        outcome = output.outcome
        notes = list(output.triage_notes)
        if outcome == "true_positive" and output.confidence < policy.min_confidence:
            outcome = "needs_investigation"
            notes.append(
                "Model confidence was below the tenant threshold; downgraded to needs_investigation."
            )
        risk = _risk_score(output)
        remediation = _remediation(output, payload.options.include_patch)
        usage = build_usage(response=result.response, settings=self._settings)
        response = TriageFindingResponse(
            request_id=request_id,
            tenant=TenantSummary(tenant_id=tenant.tenant_id, plan=tenant.plan),
            finding_id=f"tri_{_finding_id(payload)}",
            scanner=payload.finding.scanner,
            scanner_rule_id=payload.finding.rule_id,
            assessment=TriageAssessment(
                outcome=outcome,
                confidence=output.confidence,
                summary=output.summary,
                false_positive_reason=output.false_positive_reason if outcome == "false_positive" else None,
                severity=output.severity,
                priority=_priority(risk, outcome),
                risk_score=risk,
                exploitability=Exploitability.model_validate(
                    output.exploitability.model_dump(mode="json")
                ),
                business_impact=BusinessImpact.model_validate(
                    output.business_impact.model_dump(mode="json")
                ),
            ),
            evidence=[item.strip() for item in output.evidence if item.strip()][:20],
            remediation=remediation,
            investigation_steps=[item.strip() for item in output.investigation_steps if item.strip()][:12],
            references=list(dict.fromkeys(item.strip() for item in output.references if item.strip()))[:20],
            policy=_policy_summary(policy),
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
            usage=usage,
            runtime=RuntimeInfo(
                base_url=self._settings.deepseek_base_url,
                mode=provider.mode,
                thinking=thinking,
                reasoning_effort=payload.options.reasoning_effort,
                latency_ms=round((perf_counter() - started) * 1000),
                prompt_version=prompts.PROMPT_VERSION,
                upstream_request_id=result.response.upstream_request_id,
            ),
            triage_notes=notes[:12],
            created_at=datetime.now(UTC),
        )
        return self._restore(response, sanitization)

    async def triage_sarif(
        self,
        payload: SarifTriageRequest,
        tenant: Tenant,
        *,
        request_id: str,
        llm: LLMClient | None = None,
    ) -> SarifTriageResponse:
        started = perf_counter()
        findings = extract_sarif_findings(payload.sarif)
        if not findings:
            raise InvalidInputError(
                "No triageable SARIF results with file locations were found.",
                code="empty_sarif",
            )
        selected = findings[: payload.options.max_results]
        items: list[TriageFindingResponse] = []
        options = TriageOptions(**payload.options.model_dump(exclude={"max_results"}))
        {normalize_path(item.file): item for item in payload.code_context}
        for index, finding in enumerate(selected):
            context = [
                item
                for item in payload.code_context
                if normalize_path(item.file) == normalize_path(finding.file)
            ]
            if not context and finding.snippet:
                from aegon.schemas.triage import CodeContext

                context = [
                    CodeContext(
                        file=normalize_path(finding.file),
                        content=finding.snippet,
                        start_line=finding.start_line,
                    )
                ]
            request = TriageFindingRequest(
                repository=payload.repository,
                revision=payload.revision,
                finding=finding,
                code_context=context,
                policy_profile=payload.policy_profile,
                options=options,
            )
            item = await self.triage(
                request,
                tenant,
                request_id=f"{request_id}-r{index + 1}",
                llm=llm,
            )
            items.append(item)

        usages = [item.usage for item in items]
        aggregate_usage = _sum_usage(usages)
        redaction_counts: Counter[str] = Counter()
        for item in items:
            redaction_counts.update(item.data_handling.redactions.by_type)
        first = items[0]
        response = SarifTriageResponse(
            request_id=request_id,
            tenant=TenantSummary(tenant_id=tenant.tenant_id, plan=tenant.plan),
            total_results=len(findings),
            triaged_results=len(items),
            skipped_results=max(0, len(findings) - len(items)),
            items=items,
            data_handling=DataHandling(
                zdr=any(item.data_handling.zdr for item in items),
                payload_persisted=False,
                sanitized_before_upstream=True,
                upstream_cache_isolation=(
                    "per_request"
                    if any(item.data_handling.upstream_cache_isolation == "per_request" for item in items)
                    else "tenant"
                ),
                redactions=RedactionSummary(
                    total=sum(count for count in redaction_counts.values()),
                    by_type=dict(sorted(redaction_counts.items())),
                    restored_in_response=True,
                ),
            ),
            usage=aggregate_usage,
            runtime=RuntimeInfo(
                base_url=self._settings.deepseek_base_url,
                mode=first.runtime.mode,
                thinking=first.runtime.thinking,
                reasoning_effort=first.runtime.reasoning_effort,
                latency_ms=round((perf_counter() - started) * 1000),
                prompt_version=prompts.PROMPT_VERSION,
                upstream_request_id=first.runtime.upstream_request_id,
            ),
            created_at=datetime.now(UTC),
        )
        return response

    @staticmethod
    def _restore(
        response: TriageFindingResponse, sanitization: SanitizationResult
    ) -> TriageFindingResponse:
        return TriageFindingResponse.model_validate(
            sanitization.restore_obj(response.model_dump(mode="json"))
        )


def _sarif_severity(result: dict[str, Any], rule: dict[str, Any]) -> str:
    properties = {**(rule.get("properties") or {}), **(result.get("properties") or {})}
    score = properties.get("security-severity") or properties.get("securitySeverity")
    try:
        numeric = float(score)
    except (TypeError, ValueError):
        numeric = None
    if numeric is not None:
        if numeric >= 9:
            return "critical"
        if numeric >= 7:
            return "high"
        if numeric >= 4:
            return "medium"
        return "low"
    level = str(result.get("level", "warning")).lower()
    return {"error": "high", "warning": "medium", "note": "low", "none": "info"}.get(level, "medium")


def extract_sarif_findings(sarif: dict[str, Any]) -> list[Any]:
    from aegon.schemas.triage import ScannerFinding

    findings: list[ScannerFinding] = []
    for run in sarif.get("runs", []):
        driver = (run.get("tool") or {}).get("driver") or {}
        tool_name = driver.get("name") or driver.get("fullName") or "sarif"
        rules = {
            str(rule.get("id")): rule
            for rule in (driver.get("rules") or [])
            if isinstance(rule, dict) and rule.get("id")
        }
        for result in run.get("results") or []:
            if not isinstance(result, dict):
                continue
            locations = result.get("locations") or []
            if not locations:
                continue
            physical = locations[0].get("physicalLocation", {}) or {}
            artifact = physical.get("artifactLocation", {}) or {}
            region = physical.get("region", {}) or {}
            path = artifact.get("uri")
            if not path:
                continue
            rule_id = str(result.get("ruleId") or result.get("ruleIndex") or "unknown")
            rule = rules.get(rule_id, {})
            result_message = result.get("message", {}) or {}
            message = result_message.get("text") or result_message.get("markdown")
            if not message:
                continue
            rule_description = rule.get("shortDescription", {}) or {}
            title = rule_description.get("text") or str(message)[:200]
            help_uri = rule.get("helpUri")
            snippet = (region.get("snippet") or {}).get("text")
            code_flow: list[str] = []
            for flow in (result.get("codeFlows") or [])[:3]:
                for thread_flow in (flow.get("threadFlows") or [])[:10]:
                    for location in (thread_flow.get("locations") or [])[:10]:
                        message_node = (location.get("location") or {}).get("message") or {}
                        text = message_node.get("text")
                        if text:
                            code_flow.append(str(text)[:500])
            tags = list((rule.get("properties") or {}).get("tags") or []) + list(
                (result.get("properties") or {}).get("tags") or []
            )
            cwe = next(
                (
                    str(tag).upper().replace("EXTERNAL/CWE/CWE-", "CWE-")
                    for tag in tags
                    if "cwe-" in str(tag).lower()
                ),
                None,
            )
            properties = {
                "rule": rule.get("properties") or {},
                "result": result.get("properties") or {},
            }
            if len(str(properties)) > 8_000:
                properties = {"truncated": True}
            findings.append(
                ScannerFinding(
                    scanner=tool_name,
                    rule_id=rule_id,
                    title=str(title)[:300],
                    message=str(message)[:8_000],
                    severity=_sarif_severity(result, rule),
                    file=normalize_path(str(path).removeprefix("file://")),
                    start_line=max(1, int(region.get("startLine", 1))),
                    end_line=(
                        int(region["endLine"]) if region.get("endLine") is not None else None
                    ),
                    snippet=str(snippet)[:16_000] if snippet else None,
                    cwe=cwe,
                    code_flow=code_flow,
                    references=[help_uri] if help_uri else [],
                    properties=properties,
                )
            )
    return findings
