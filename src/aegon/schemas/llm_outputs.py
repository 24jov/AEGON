from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aegon.domain.enums import (
    AlertIndicatorType,
    FindingCategory,
    Priority,
    Severity,
)


class LLMOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LLMFinding(LLMOutput):
    title: str = Field(min_length=1, max_length=200)
    category: FindingCategory
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    file: str = Field(min_length=1, max_length=1024)
    start_line: int = Field(ge=1)
    end_line: int | None = Field(default=None, ge=1)
    evidence: str = Field(min_length=1, max_length=4_000)
    description: str = Field(min_length=1, max_length=4_000)
    impact: str = Field(min_length=1, max_length=4_000)
    remediation_steps: list[str] = Field(min_length=1, max_length=10)
    suggested_patch: str | None = None
    cwe: str | None = Field(default=None, max_length=64)
    owasp: str | None = Field(default=None, max_length=100)
    references: list[str] = Field(default_factory=list, max_length=10)
    tags: list[str] = Field(default_factory=list, max_length=20)


class LLMReviewOutput(LLMOutput):
    summary: str = Field(min_length=1, max_length=6_000)
    review_notes: list[str] = Field(default_factory=list, max_length=20)
    findings: list[LLMFinding] = Field(default_factory=list)


class LLMExploitability(LLMOutput):
    score: float = Field(ge=0.0, le=10.0)
    reachability: Literal["reachable", "conditional", "unreachable", "unknown"]
    attack_vector: Literal["network", "adjacent", "local", "physical", "unknown"]
    privileges_required: Literal["none", "low", "high", "unknown"]
    user_interaction: bool | None = None
    factors: list[str] = Field(default_factory=list, max_length=12)


class LLMBusinessImpact(LLMOutput):
    score: float = Field(ge=0.0, le=10.0)
    data_sensitivity: Literal["public", "internal", "confidential", "regulated", "unknown"]
    blast_radius: Literal["single_asset", "service", "tenant", "organization", "unknown"]
    rationale: str = Field(min_length=1, max_length=3_000)


class LLMRemediation(LLMOutput):
    summary: str = Field(min_length=1, max_length=2_000)
    steps: list[str] = Field(default_factory=list, max_length=10)
    verification: str | None = Field(default=None, max_length=2_000)
    patch: str | None = None


class LLMTriageOutput(LLMOutput):
    summary: str = Field(min_length=1, max_length=4_000)
    outcome: Literal["true_positive", "false_positive", "needs_investigation"]
    confidence: float = Field(ge=0.0, le=1.0)
    false_positive_reason: str | None = Field(default=None, max_length=2_000)
    severity: Severity
    exploitability: LLMExploitability
    business_impact: LLMBusinessImpact
    evidence: list[str] = Field(default_factory=list, max_length=20)
    remediation: LLMRemediation | None = None
    investigation_steps: list[str] = Field(default_factory=list, max_length=12)
    references: list[str] = Field(default_factory=list, max_length=20)
    triage_notes: list[str] = Field(default_factory=list, max_length=12)
    priority: Priority | None = None


class LLMAlertCluster(LLMOutput):
    label: str = Field(min_length=1, max_length=200)
    alert_ids: list[str] = Field(min_length=1, max_length=500)
    rationale: str = Field(min_length=1, max_length=2_000)


class LLMTimelineEvent(LLMOutput):
    timestamp: datetime
    event: str = Field(min_length=1, max_length=2_000)
    alert_ids: list[str] = Field(default_factory=list, max_length=500)
    significance: Literal["low", "medium", "high", "critical"] = "medium"

    @field_validator("timestamp")
    @classmethod
    def to_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class LLMIndicator(LLMOutput):
    type: AlertIndicatorType
    value: str = Field(min_length=1, max_length=2_048)
    role: Literal["malicious", "suspicious", "benign", "unknown"] = "unknown"
    context: str | None = Field(default=None, max_length=1_000)


class LLMImpactedAsset(LLMOutput):
    type: Literal["host", "identity", "service", "data", "network", "unknown"]
    name: str = Field(min_length=1, max_length=512)
    impact: str = Field(min_length=1, max_length=1_000)


class LLMMitreTechnique(LLMOutput):
    id: str = Field(pattern=r"^T\d{4}(?:\.\d{3})?$")
    name: str = Field(min_length=1, max_length=200)


class LLMContainmentAction(LLMOutput):
    priority: int = Field(ge=1, le=10)
    action: str = Field(min_length=1, max_length=1_000)
    rationale: str = Field(min_length=1, max_length=1_000)
    reversible: bool = True


class LLMCorrelationOutput(LLMOutput):
    title: str = Field(min_length=1, max_length=300)
    summary: str = Field(min_length=1, max_length=6_000)
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    attack_stage: Literal[
        "reconnaissance",
        "initial_access",
        "execution",
        "persistence",
        "privilege_escalation",
        "defense_evasion",
        "credential_access",
        "discovery",
        "lateral_movement",
        "collection",
        "command_and_control",
        "exfiltration",
        "impact",
        "unknown",
    ] = "unknown"
    clusters: list[LLMAlertCluster] = Field(default_factory=list)
    timeline: list[LLMTimelineEvent] = Field(default_factory=list)
    indicators: list[LLMIndicator] = Field(default_factory=list)
    impacted_assets: list[LLMImpactedAsset] = Field(default_factory=list)
    mitre_techniques: list[LLMMitreTechnique] = Field(default_factory=list)
    containment_actions: list[LLMContainmentAction] = Field(default_factory=list)
    investigation_steps: list[str] = Field(default_factory=list, max_length=20)
    false_positive_likelihood: float = Field(default=0.0, ge=0.0, le=1.0)
    analyst_notes: list[str] = Field(default_factory=list, max_length=20)
