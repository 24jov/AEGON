from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, field_validator

from aegon.domain.enums import Priority, ReasoningEffort, Severity, ThinkingMode
from aegon.schemas.common import (
    DataHandling,
    PolicySummary,
    Remediation,
    RepositoryRef,
    RuntimeInfo,
    StrictModel,
    TenantSummary,
    Usage,
)


class CodeContext(StrictModel):
    file: str = Field(min_length=1, max_length=1024)
    content: str = Field(min_length=1, max_length=32_000)
    start_line: int = Field(default=1, ge=1)
    language: str | None = Field(default=None, max_length=64)


class ScannerFinding(StrictModel):
    scanner: str = Field(min_length=1, max_length=100, examples=["semgrep"])
    rule_id: str = Field(min_length=1, max_length=200, examples=["python.lang.security.audit.subprocess-shell-true"])
    title: str = Field(min_length=1, max_length=300)
    message: str = Field(min_length=1, max_length=8_000)
    severity: Severity
    file: str = Field(min_length=1, max_length=1024)
    start_line: int = Field(ge=1)
    end_line: int | None = Field(default=None, ge=1)
    snippet: str | None = Field(default=None, max_length=16_000)
    cwe: str | None = Field(default=None, max_length=32)
    cve: str | None = Field(default=None, max_length=32)
    code_flow: list[str] = Field(default_factory=list, max_length=50)
    references: list[str] = Field(default_factory=list, max_length=20)
    properties: dict[str, Any] = Field(default_factory=dict)


class TriageOptions(StrictModel):
    thinking: ThinkingMode = ThinkingMode.DISABLED
    reasoning_effort: ReasoningEffort = ReasoningEffort.LOW
    include_patch: bool = True
    zdr: bool | None = None


class TriageFindingRequest(StrictModel):
    repository: RepositoryRef | None = None
    revision: str | None = Field(default=None, max_length=128)
    finding: ScannerFinding
    code_context: list[CodeContext] = Field(default_factory=list, max_length=20)
    policy_profile: str | None = Field(default=None, max_length=64)
    options: TriageOptions = Field(default_factory=TriageOptions)

    @field_validator("code_context")
    @classmethod
    def unique_context(cls, values: list[CodeContext]) -> list[CodeContext]:
        paths = [value.file for value in values]
        if len(paths) != len(set(paths)):
            raise ValueError("code_context contains duplicate file paths")
        return values


class Exploitability(StrictModel):
    score: float = Field(ge=0.0, le=10.0)
    reachability: Literal["reachable", "conditional", "unreachable", "unknown"]
    attack_vector: Literal["network", "adjacent", "local", "physical", "unknown"]
    privileges_required: Literal["none", "low", "high", "unknown"]
    user_interaction: bool | None = None
    factors: list[str] = Field(default_factory=list, max_length=12)


class BusinessImpact(StrictModel):
    score: float = Field(ge=0.0, le=10.0)
    data_sensitivity: Literal["public", "internal", "confidential", "regulated", "unknown"]
    blast_radius: Literal["single_asset", "service", "tenant", "organization", "unknown"]
    rationale: str = Field(min_length=1, max_length=3_000)


class TriageAssessment(StrictModel):
    outcome: Literal["true_positive", "false_positive", "needs_investigation"]
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=1, max_length=4_000)
    false_positive_reason: str | None = Field(default=None, max_length=2_000)
    severity: Severity
    priority: Priority
    risk_score: int = Field(ge=0, le=100)
    exploitability: Exploitability
    business_impact: BusinessImpact


class TriageFindingResponse(StrictModel):
    request_id: str
    status: Literal["completed"] = "completed"
    tenant: TenantSummary
    finding_id: str = Field(pattern=r"^tri_[a-f0-9]{16}$")
    scanner: str
    scanner_rule_id: str
    assessment: TriageAssessment
    evidence: list[str] = Field(default_factory=list, max_length=20)
    remediation: Remediation | None = None
    investigation_steps: list[str] = Field(default_factory=list, max_length=12)
    references: list[str] = Field(default_factory=list, max_length=20)
    policy: PolicySummary
    data_handling: DataHandling
    usage: Usage
    runtime: RuntimeInfo
    triage_notes: list[str] = Field(default_factory=list, max_length=12)
    created_at: datetime


class SarifTriageOptions(TriageOptions):
    max_results: int = Field(default=25, ge=1, le=100)


class SarifTriageRequest(StrictModel):
    repository: RepositoryRef | None = None
    revision: str | None = Field(default=None, max_length=128)
    sarif: dict[str, Any]
    code_context: list[CodeContext] = Field(default_factory=list, max_length=20)
    policy_profile: str | None = Field(default=None, max_length=64)
    options: SarifTriageOptions = Field(default_factory=SarifTriageOptions)

    @field_validator("sarif")
    @classmethod
    def valid_sarif(cls, value: dict[str, Any]) -> dict[str, Any]:
        if value.get("version") != "2.1.0" or not isinstance(value.get("runs"), list):
            raise ValueError("sarif must be a SARIF 2.1.0 document with a runs array")
        return value


class SarifTriageResponse(StrictModel):
    request_id: str
    status: Literal["completed"] = "completed"
    tenant: TenantSummary
    total_results: int
    triaged_results: int
    skipped_results: int
    items: list[TriageFindingResponse]
    data_handling: DataHandling
    usage: Usage
    runtime: RuntimeInfo
    created_at: datetime
