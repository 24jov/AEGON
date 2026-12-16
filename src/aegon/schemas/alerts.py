from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from aegon.domain.enums import AlertIndicatorType, ReasoningEffort, Severity, ThinkingMode
from aegon.schemas.common import (
    DataHandling,
    RuntimeInfo,
    StrictModel,
    TenantSummary,
    Usage,
)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class SecurityAlert(StrictModel):
    id: str = Field(min_length=1, max_length=128)
    timestamp: datetime
    source: str = Field(min_length=1, max_length=100, examples=["edr", "siem", "cloudtrail"])
    product: str | None = Field(default=None, max_length=100)
    rule_name: str = Field(min_length=1, max_length=300)
    severity: Severity
    message: str = Field(min_length=1, max_length=8_000)
    actor: str | None = Field(default=None, max_length=300)
    source_ip: str | None = Field(default=None, max_length=64)
    destination_ip: str | None = Field(default=None, max_length=64)
    host: str | None = Field(default=None, max_length=255)
    user: str | None = Field(default=None, max_length=255)
    process: str | None = Field(default=None, max_length=512)
    file_hash: str | None = Field(default=None, max_length=128)
    url: str | None = Field(default=None, max_length=2_048)
    domain: str | None = Field(default=None, max_length=255)
    labels: dict[str, str] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return _as_utc(value)


class CorrelationOptions(StrictModel):
    thinking: ThinkingMode = ThinkingMode.ENABLED
    reasoning_effort: ReasoningEffort = ReasoningEffort.HIGH
    zdr: bool | None = None
    max_alerts: int = Field(default=200, ge=1, le=500)
    include_raw: bool = True


class CorrelateAlertsRequest(StrictModel):
    alerts: list[SecurityAlert] = Field(min_length=1, max_length=500)
    window_start: datetime | None = None
    window_end: datetime | None = None
    environment: str | None = Field(default=None, max_length=100)
    context: dict[str, Any] = Field(default_factory=dict)
    policy_profile: str | None = Field(default=None, max_length=64)
    options: CorrelationOptions = Field(default_factory=CorrelationOptions)

    @field_validator("window_start", "window_end")
    @classmethod
    def normalize_window(cls, value: datetime | None) -> datetime | None:
        return _as_utc(value) if value else None

    @field_validator("alerts")
    @classmethod
    def unique_ids(cls, alerts: list[SecurityAlert]) -> list[SecurityAlert]:
        ids = [alert.id for alert in alerts]
        if len(ids) != len(set(ids)):
            raise ValueError("alerts[].id must be unique within a batch")
        return alerts

    @model_validator(mode="after")
    def validate_window(self) -> CorrelateAlertsRequest:
        if self.window_start and self.window_end and self.window_start > self.window_end:
            raise ValueError("window_start must be before window_end")
        return self


class AlertCluster(StrictModel):
    id: str = Field(pattern=r"^clu_[a-f0-9]{8}$")
    label: str = Field(min_length=1, max_length=200)
    alert_ids: list[str] = Field(min_length=1)
    rationale: str = Field(min_length=1, max_length=2_000)


class TimelineEvent(StrictModel):
    timestamp: datetime
    event: str = Field(min_length=1, max_length=2_000)
    alert_ids: list[str] = Field(default_factory=list)
    significance: Literal["low", "medium", "high", "critical"] = "medium"

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return _as_utc(value)


class Indicator(StrictModel):
    type: AlertIndicatorType
    value: str = Field(min_length=1, max_length=2_048)
    role: Literal["malicious", "suspicious", "benign", "unknown"] = "unknown"
    context: str | None = Field(default=None, max_length=1_000)


class ImpactedAsset(StrictModel):
    type: Literal["host", "identity", "service", "data", "network", "unknown"]
    name: str = Field(min_length=1, max_length=512)
    impact: str = Field(min_length=1, max_length=1_000)


class MitreTechnique(StrictModel):
    id: str = Field(pattern=r"^T\d{4}(?:\.\d{3})?$")
    name: str = Field(min_length=1, max_length=200)


class ContainmentAction(StrictModel):
    priority: int = Field(ge=1, le=10)
    action: str = Field(min_length=1, max_length=1_000)
    rationale: str = Field(min_length=1, max_length=1_000)
    reversible: bool = True


class CorrelationAssessment(StrictModel):
    title: str = Field(min_length=1, max_length=300)
    summary: str = Field(min_length=1, max_length=6_000)
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    risk_score: int = Field(ge=0, le=100)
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


class CorrelateAlertsResponse(StrictModel):
    request_id: str
    status: Literal["completed"] = "completed"
    tenant: TenantSummary
    incident_id: str = Field(pattern=r"^inc_[a-f0-9]{16}$")
    assessment: CorrelationAssessment
    signal_count: int = Field(ge=0)
    window_start: datetime | None = None
    window_end: datetime | None = None
    clusters: list[AlertCluster] = Field(default_factory=list)
    timeline: list[TimelineEvent] = Field(default_factory=list)
    indicators: list[Indicator] = Field(default_factory=list)
    impacted_assets: list[ImpactedAsset] = Field(default_factory=list)
    mitre_techniques: list[MitreTechnique] = Field(default_factory=list)
    containment_actions: list[ContainmentAction] = Field(default_factory=list)
    investigation_steps: list[str] = Field(default_factory=list, max_length=20)
    false_positive_likelihood: float = Field(default=0.0, ge=0.0, le=1.0)
    analyst_notes: list[str] = Field(default_factory=list, max_length=20)
    data_handling: DataHandling
    usage: Usage
    runtime: RuntimeInfo
    created_at: datetime
