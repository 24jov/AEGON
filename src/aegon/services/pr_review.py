from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from aegon.core.config import Settings
from aegon.core.errors import InvalidInputError, InvalidPolicyError
from aegon.core.tenants import Tenant
from aegon.domain.enums import SEVERITY_RANK, Severity, ThinkingMode, Verdict
from aegon.domain.policy import PolicyProfile
from aegon.prompts import pr_review as prompts
from aegon.schemas.common import (
    DataHandling,
    Finding,
    FindingLocation,
    FindingReference,
    PolicySummary,
    RedactionSummary,
    Remediation,
    ReviewStats,
    RuntimeInfo,
    SeverityCounts,
    SuggestedPatch,
    TenantSummary,
)
from aegon.schemas.llm_outputs import LLMFinding, LLMReviewOutput
from aegon.schemas.pr_review import PRReviewRequest, PRReviewResponse
from aegon.services.analysis import call_structured
from aegon.services.billing import build_usage
from aegon.services.diff import (
    DiffSlice,
    build_diff_slice,
    normalize_path,
    parse_unified_diff,
    render_context_snippets,
)
from aegon.services.llm import LLMClient, LLMRequest
from aegon.services.sanitizer import SanitizationResult, Sanitizer

_CWE_RE = re.compile(r"^CWE-(\d+)$", re.IGNORECASE)
_RISK_WEIGHT = {
    Severity.CRITICAL: 92,
    Severity.HIGH: 72,
    Severity.MEDIUM: 48,
    Severity.LOW: 26,
    Severity.INFO: 8,
}


def _resolve_thinking(mode: ThinkingMode, *, default: bool) -> bool:
    if mode == ThinkingMode.ENABLED:
        return True
    if mode == ThinkingMode.DISABLED:
        return False
    return default


def _policy_payload(policy: PolicyProfile) -> dict[str, Any]:
    return {
        "name": policy.name,
        "block_on": [item.value for item in policy.block_on],
        "warn_on": [item.value for item in policy.warn_on],
        "ignored_categories": [item.value for item in policy.ignored_categories],
        "min_confidence": policy.min_confidence,
        "max_findings": policy.max_findings,
        "require_patch_for_block": policy.require_patch_for_block,
    }


def _policy_summary(policy: PolicyProfile) -> PolicySummary:
    return PolicySummary(
        name=policy.name,
        block_on=list(policy.block_on),
        warn_on=list(policy.warn_on),
        min_confidence=policy.min_confidence,
        ignored_categories=list(policy.ignored_categories),
    )


def _fingerprint(finding: LLMFinding, path: str) -> str:
    material = "|".join(
        [
            path,
            str(finding.start_line),
            finding.category.value,
            finding.title.strip().lower(),
            finding.evidence.strip()[:500],
        ]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def _normalize_patch(patch: str | None, include_patches: bool) -> SuggestedPatch | None:
    if not include_patches or not patch or not patch.strip():
        return None
    candidate = patch.strip()
    if "```" in candidate:
        candidate = re.sub(r"^```(?:diff)?\s*", "", candidate)
        candidate = re.sub(r"\s*```$", "", candidate).strip()
    if not candidate.startswith(("diff --git", "--- ", "@@")):
        return None
    if "@@" not in candidate:
        return None
    return SuggestedPatch(diff=candidate)


def _references(finding: LLMFinding) -> list[FindingReference]:
    refs: list[FindingReference] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, identifier: str, url: str | None = None) -> None:
        key = (kind, identifier)
        if not identifier or key in seen:
            return
        seen.add(key)
        refs.append(FindingReference(kind=kind, id=identifier[:100], url=url))

    if finding.cwe:
        match = _CWE_RE.match(finding.cwe.strip())
        if match:
            add("cwe", f"CWE-{match.group(1)}", f"https://cwe.mitre.org/data/definitions/{match.group(1)}.html")
    if finding.owasp:
        add("owasp", finding.owasp.strip()[:100])
    existing_urls = {ref.url for ref in refs if ref.url}
    for reference in finding.references:
        value = reference.strip()
        if value.startswith(("http://", "https://")):
            if value not in existing_urls:
                add("url", value, value)
                existing_urls.add(value)
        elif value:
            add("advisory", value[:100])
    return refs[:10]


def _risk_score(findings: list[Finding]) -> int:
    if not findings:
        return 0
    scores = [
        _RISK_WEIGHT[finding.severity] * (0.55 + 0.45 * finding.confidence)
        for finding in findings
    ]
    base = max(scores)
    corroboration = min(8, max(0, len(findings) - 1) * 1.5)
    return max(0, min(100, round(base + corroboration)))


def _counts(findings: list[Finding]) -> SeverityCounts:
    counts = SeverityCounts()
    for finding in findings:
        setattr(counts, finding.severity.value, getattr(counts, finding.severity.value) + 1)
    return counts


class PRReviewService:
    def __init__(self, llm: LLMClient, settings: Settings) -> None:
        self._llm = llm
        self._settings = settings

    async def review(
        self,
        payload: PRReviewRequest,
        tenant: Tenant,
        *,
        request_id: str,
        llm: LLMClient | None = None,
    ) -> PRReviewResponse:
        started = perf_counter()
        provider = llm or self._llm
        try:
            policy = tenant.policy(payload.policy_profile)
        except KeyError as exc:
            raise InvalidPolicyError(str(exc)) from exc

        parsed_files = parse_unified_diff(payload.diff)
        if not parsed_files:
            raise InvalidInputError(
                "Could not parse any file diffs from the supplied unified diff.",
                code="invalid_diff",
            )
        if not any(file.hunks for file in parsed_files):
            raise InvalidInputError(
                "The diff contains no textual hunks to review.",
                code="empty_diff",
            )

        sliced = build_diff_slice(parsed_files, self._settings)
        context_text, context_ranges = render_context_snippets(
            payload.context_snippets, self._settings.max_context_chars
        )
        for path, ranges in context_ranges.items():
            sliced.context_ranges.setdefault(path, []).extend(ranges)

        max_findings = min(
            payload.options.max_findings or self._settings.max_findings,
            policy.max_findings,
        )
        thinking = _resolve_thinking(payload.options.thinking, default=True)
        zdr = tenant.zdr_default or bool(payload.options.zdr)

        repository = payload.repository.model_dump(mode="json")
        pull_request = payload.pull_request.model_dump(mode="json")
        changed_index = [
            {
                "path": file.path,
                "status": file.status,
                "additions": file.added_lines,
                "deletions": file.removed_lines,
                "hunks": file.hunk_count,
                "binary": file.binary,
            }
            for file in sliced.files
        ]
        dependency_changes = [
            item.model_dump(mode="json") for item in payload.dependency_changes[:100]
        ]
        raw_prompt = prompts.build_user_prompt(
            repository=repository,
            pull_request=pull_request,
            policy=_policy_payload(policy),
            dependency_changes=dependency_changes,
            changed_files=changed_index,
            diff_text=sliced.text,
            context_text=context_text,
            max_findings=max_findings,
            focus_categories=[item.value for item in payload.options.focus_categories],
            include_patches=payload.options.include_patches,
        )

        sanitizer = Sanitizer()
        sanitization = sanitizer.sanitize(raw_prompt)
        mock_context = self._mock_context(parsed_files)
        llm_request = LLMRequest(
            task="pr_review",
            system_prompt=prompts.SYSTEM_PROMPT,
            user_prompt=sanitization.text,
            thinking=thinking,
            reasoning_effort=payload.options.reasoning_effort,
            max_tokens=self._settings.llm_max_tokens,
            user_id=tenant.cache_user_id if not zdr else f"{tenant.cache_user_id}_{request_id[:12]}",
            mock_context=mock_context,
        )
        result = await call_structured(
            llm=provider,
            request=llm_request,
            model=LLMReviewOutput,
            settings=self._settings,
        )
        output = result.parsed
        assert isinstance(output, LLMReviewOutput)

        findings, suppressed, dropped = self._normalize_findings(
            output.findings,
            sliced,
            policy,
            payload,
            include_patches=payload.options.include_patches,
            max_findings=max_findings,
        )
        counts = _counts(findings)
        blocking_ids: list[str] = []
        warn = False
        for finding in findings:
            gate = policy.gate(finding.severity, finding.confidence, finding.remediation.patch is not None)
            if gate == "block":
                blocking_ids.append(finding.id)
            elif gate == "warn":
                warn = True
        if blocking_ids:
            verdict = Verdict.BLOCK
        elif warn:
            verdict = Verdict.WARN
        else:
            verdict = Verdict.PASS

        notes = list(output.review_notes)
        if sliced.truncated:
            notes.append(
                "The diff exceeded the configured context budget; some files or hunks were omitted."
            )
        if suppressed or dropped:
            notes.append(
                f"{suppressed} finding(s) were filtered by tenant policy and {dropped} could not be mapped to analyzed files."
            )

        usage = build_usage(response=result.response, settings=self._settings)
        response = PRReviewResponse(
            request_id=request_id,
            tenant=TenantSummary(tenant_id=tenant.tenant_id, plan=tenant.plan),
            verdict=verdict,
            risk_score=_risk_score(findings),
            summary=output.summary,
            findings=findings,
            counts=counts,
            blocking_finding_ids=blocking_ids,
            policy=_policy_summary(policy),
            stats=ReviewStats(
                files_changed=len(parsed_files),
                files_analyzed=len(sliced.files),
                files_omitted=len(sliced.omitted_files),
                hunks_analyzed=sum(file.hunk_count for file in sliced.files),
                diff_chars_sent=len(sliced.text),
                diff_truncated=sliced.truncated,
                findings_before_filter=len(output.findings),
                findings_suppressed=suppressed,
                invalid_locations_dropped=dropped,
            ),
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
            review_notes=notes[:20],
            created_at=datetime.now(UTC),
        )
        return self._restore(response, sanitization)

    def _normalize_findings(
        self,
        findings: list[LLMFinding],
        sliced: DiffSlice,
        policy: PolicyProfile,
        payload: PRReviewRequest,
        *,
        include_patches: bool,
        max_findings: int,
    ) -> tuple[list[Finding], int, int]:
        normalized: list[Finding] = []
        suppressed = 0
        dropped = 0
        focus = set(payload.options.focus_categories)

        for item in findings:
            file = sliced.resolve_path(item.file)
            normalized_path = file.path if file else normalize_path(item.file)
            if not file and normalized_path not in sliced.context_ranges:
                dropped += 1
                continue
            if SEVERITY_RANK[item.severity] < SEVERITY_RANK[payload.options.min_severity]:
                suppressed += 1
                continue
            if not policy.includes(item.category):
                suppressed += 1
                continue
            if item.confidence < policy.min_confidence:
                suppressed += 1
                continue
            if focus and item.category not in focus:
                suppressed += 1
                continue

            verified = False
            if file is not None:
                verified = sliced.line_allowed(file, item.start_line)
            else:
                verified = any(start <= item.start_line <= end for start, end in sliced.context_ranges[normalized_path])

            end_line = item.end_line
            if end_line is not None and end_line < item.start_line:
                end_line = item.start_line
            remediation_steps = [step.strip() for step in item.remediation_steps if step.strip()]
            patch = _normalize_patch(item.suggested_patch, include_patches)
            remediation = Remediation(
                summary=remediation_steps[0] if remediation_steps else f"Remediate: {item.title}",
                steps=remediation_steps[:10],
                verification="Re-run the affected tests and scanner; verify the exploit path is closed.",
                patch=patch,
            )
            fingerprint = _fingerprint(item, normalized_path)
            normalized.append(
                Finding(
                    id=f"fnd_{fingerprint}",
                    category=item.category,
                    severity=item.severity,
                    confidence=item.confidence,
                    title=item.title.strip(),
                    description=item.description.strip(),
                    impact=item.impact.strip(),
                    evidence=item.evidence.strip(),
                    location=FindingLocation(
                        file=normalized_path,
                        start_line=item.start_line,
                        end_line=end_line,
                        hunk=None,
                        verified_against_diff=verified,
                    ),
                    remediation=remediation,
                    references=_references(item),
                    tags=[tag.strip()[:64] for tag in item.tags if tag.strip()][:20],
                )
            )

        deduped: dict[str, Finding] = {}
        for finding in normalized:
            existing = deduped.get(finding.id)
            if existing is None or finding.confidence > existing.confidence:
                deduped[finding.id] = finding
        ordered = sorted(
            deduped.values(),
            key=lambda finding: (
                -SEVERITY_RANK[finding.severity],
                -finding.confidence,
                finding.location.file,
                finding.location.start_line,
            ),
        )
        if len(ordered) > max_findings:
            suppressed += len(ordered) - max_findings
            ordered = ordered[:max_findings]
        return ordered, suppressed, dropped

    def _mock_context(self, files: list) -> dict[str, Any]:
        payload: list[dict[str, Any]] = []
        for file in files[:10]:
            lines: list[dict[str, Any]] = []
            for hunk in file.hunks:
                for line in hunk.lines:
                    if line.new_line is not None:
                        lines.append(
                            {
                                "line": line.new_line,
                                "text": line.content,
                                "added": line.kind == "+",
                            }
                        )
            payload.append({"path": file.path, "lines": lines})
        return {"files": payload}

    @staticmethod
    def _restore(response: PRReviewResponse, sanitization: SanitizationResult) -> PRReviewResponse:
        payload = sanitization.restore_obj(response.model_dump(mode="json"))
        return PRReviewResponse.model_validate(payload)
