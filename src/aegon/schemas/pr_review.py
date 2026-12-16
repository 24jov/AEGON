from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from aegon.domain.enums import (
    FindingCategory,
    ReasoningEffort,
    Severity,
    ThinkingMode,
    Verdict,
)
from aegon.schemas.common import (
    DataHandling,
    Finding,
    PolicySummary,
    PullRequestRef,
    RepositoryRef,
    ReviewStats,
    RuntimeInfo,
    SeverityCounts,
    StrictModel,
    TenantSummary,
    Usage,
)


class ReviewOptions(StrictModel):
    thinking: ThinkingMode = ThinkingMode.ENABLED
    reasoning_effort: ReasoningEffort = ReasoningEffort.HIGH
    include_patches: bool = True
    min_severity: Severity = Severity.INFO
    focus_categories: list[FindingCategory] = Field(default_factory=list, max_length=20)
    max_findings: int | None = Field(default=None, ge=1, le=200)
    zdr: bool | None = None


class ChangedFile(StrictModel):
    path: str = Field(min_length=1, max_length=1024)
    status: Literal["added", "modified", "removed", "renamed", "copied", "unknown"] = "modified"
    additions: int | None = Field(default=None, ge=0)
    deletions: int | None = Field(default=None, ge=0)
    language: str | None = Field(default=None, max_length=64)


class DependencyChange(StrictModel):
    ecosystem: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    from_version: str | None = Field(default=None, max_length=128)
    to_version: str | None = Field(default=None, max_length=128)
    change_type: Literal["added", "removed", "updated", "unknown"] = "updated"
    manifest: str | None = Field(default=None, max_length=1024)
    advisory_ids: list[str] = Field(default_factory=list, max_length=20)


class ContextSnippet(StrictModel):
    path: str = Field(min_length=1, max_length=1024)
    content: str = Field(min_length=1, max_length=32_000)
    start_line: int = Field(default=1, ge=1)
    language: str | None = Field(default=None, max_length=64)


class PRReviewRequest(StrictModel):
    repository: RepositoryRef
    pull_request: PullRequestRef
    diff: str = Field(min_length=1, max_length=2_000_000)
    changed_files: list[ChangedFile] = Field(default_factory=list, max_length=500)
    dependency_changes: list[DependencyChange] = Field(default_factory=list, max_length=500)
    context_snippets: list[ContextSnippet] = Field(default_factory=list, max_length=20)
    policy_profile: str | None = Field(default=None, max_length=64)
    options: ReviewOptions = Field(default_factory=ReviewOptions)

    @field_validator("diff")
    @classmethod
    def diff_has_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("diff must contain at least one changed line")
        return value


class ReviewSummary(StrictModel):
    verdict: Verdict
    risk_score: int = Field(ge=0, le=100)
    summary: str = Field(max_length=6_000)
    review_notes: list[str] = Field(default_factory=list, max_length=20)


class PRReviewResponse(StrictModel):
    request_id: str
    status: Literal["completed"] = "completed"
    tenant: TenantSummary
    verdict: Verdict
    risk_score: int = Field(ge=0, le=100)
    summary: str = Field(max_length=6_000)
    findings: list[Finding] = Field(default_factory=list)
    counts: SeverityCounts
    blocking_finding_ids: list[str] = Field(default_factory=list)
    policy: PolicySummary
    stats: ReviewStats
    data_handling: DataHandling
    usage: Usage
    runtime: RuntimeInfo
    review_notes: list[str] = Field(default_factory=list, max_length=20)
    created_at: datetime
