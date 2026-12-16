from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aegon.domain.enums import (
    FindingCategory,
    Plan,
    ReasoningEffort,
    Severity,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TenantSummary(StrictModel):
    tenant_id: str
    plan: Plan


class RepositoryRef(StrictModel):
    provider: Literal["github", "gitlab", "bitbucket", "azure_devops", "local"] = "github"
    owner: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=2048)
    default_branch: str = Field(default="main", max_length=255)


class PullRequestRef(StrictModel):
    number: int | None = Field(default=None, ge=1)
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(default="", max_length=20_000)
    author: str | None = Field(default=None, max_length=200)
    base_sha: str | None = Field(default=None, max_length=64)
    head_sha: str | None = Field(default=None, max_length=64)
    source_branch: str | None = Field(default=None, max_length=255)
    target_branch: str | None = Field(default=None, max_length=255)


class FindingLocation(StrictModel):
    file: str = Field(min_length=1, max_length=1024)
    start_line: int = Field(ge=1)
    end_line: int | None = Field(default=None, ge=1)
    hunk: str | None = Field(default=None, max_length=500)
    verified_against_diff: bool = True


class SuggestedPatch(StrictModel):
    format: Literal["unified_diff"] = "unified_diff"
    diff: str = Field(min_length=1)
    applies_to: Literal["head"] = "head"


class FindingReference(StrictModel):
    kind: Literal["cwe", "owasp", "cve", "advisory", "url"] = "url"
    id: str = Field(min_length=1, max_length=100)
    url: str | None = Field(default=None, max_length=2048)


class Remediation(StrictModel):
    summary: str = Field(min_length=1, max_length=2_000)
    steps: list[str] = Field(default_factory=list, max_length=10)
    verification: str | None = Field(default=None, max_length=2_000)
    patch: SuggestedPatch | None = None


class Finding(StrictModel):
    id: str = Field(pattern=r"^fnd_[a-f0-9]{16}$")
    category: FindingCategory
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4_000)
    impact: str = Field(min_length=1, max_length=4_000)
    evidence: str = Field(min_length=1, max_length=4_000)
    location: FindingLocation
    remediation: Remediation
    references: list[FindingReference] = Field(default_factory=list, max_length=10)
    tags: list[str] = Field(default_factory=list, max_length=20)


class SeverityCounts(StrictModel):
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    info: int = 0

    @property
    def total(self) -> int:
        return self.critical + self.high + self.medium + self.low + self.info


class PolicySummary(StrictModel):
    name: str
    block_on: list[Severity]
    warn_on: list[Severity]
    min_confidence: float
    ignored_categories: list[FindingCategory]


class RedactionSummary(StrictModel):
    total: int = 0
    by_type: dict[str, int] = Field(default_factory=dict)
    restored_in_response: bool = True


class DataHandling(StrictModel):
    zdr: bool = False
    payload_persisted: bool = False
    sanitized_before_upstream: bool = True
    upstream_cache_isolation: Literal["tenant", "per_request"] = "tenant"
    redactions: RedactionSummary


class PricingRateCard(StrictModel):
    currency: Literal["USD"] = "USD"
    period: Literal["peak", "offpeak"]
    cache_hit_usd_per_mtok: float
    cache_miss_usd_per_mtok: float
    output_usd_per_mtok: float


class Usage(StrictModel):
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    cache_hit_tokens: int = Field(default=0, ge=0)
    cache_miss_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)
    credits: float = Field(default=0.0, ge=0.0)
    upstream_cost_usd: float = Field(default=0.0, ge=0.0)
    rate_card: PricingRateCard | None = None


class RuntimeInfo(StrictModel):
    provider: Literal["deepseek"] = "deepseek"
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    mode: Literal["live", "mock"]
    thinking: bool
    reasoning_effort: ReasoningEffort | None = None
    latency_ms: int = Field(ge=0)
    prompt_version: str
    upstream_request_id: str | None = None


class ReviewStats(StrictModel):
    files_changed: int = 0
    files_analyzed: int = 0
    files_omitted: int = 0
    hunks_analyzed: int = 0
    diff_chars_sent: int = 0
    diff_truncated: bool = False
    findings_before_filter: int = 0
    findings_suppressed: int = 0
    invalid_locations_dropped: int = 0


class ErrorDetail(StrictModel):
    code: str
    message: str
    request_id: str | None = None
    details: dict | None = None


class ErrorResponse(StrictModel):
    error: ErrorDetail


class UsageHeaders(StrictModel):
    """Documentation-only model for response headers."""

    request_id: str
    model: str = "deepseek-flash"
    llm_mode: Literal["live", "mock"]
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class UtcModel(StrictModel):
    created_at: datetime
