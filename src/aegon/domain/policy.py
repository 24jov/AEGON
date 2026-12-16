from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aegon.domain.enums import FindingCategory, Severity


class PolicyProfile(BaseModel):
    """Tenant-controlled merge gate and noise-filtering rules.

    The model proposes findings; this profile decides whether they block a PR.
    Keeping the gate server-side prevents a prompt-injected diff from changing
    its own merge policy.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(default="default", min_length=1, max_length=64)
    block_on: tuple[Severity, ...] = (Severity.CRITICAL,)
    warn_on: tuple[Severity, ...] = (Severity.HIGH, Severity.MEDIUM)
    ignored_categories: tuple[FindingCategory, ...] = ()
    min_confidence: float = Field(default=0.45, ge=0.0, le=1.0)
    max_findings: int = Field(default=50, ge=1, le=200)
    require_patch_for_block: bool = False

    @field_validator("block_on", "warn_on", "ignored_categories")
    @classmethod
    def unique_values(cls, values: tuple) -> tuple:
        return tuple(dict.fromkeys(values))

    def includes(self, category: FindingCategory) -> bool:
        return category not in self.ignored_categories

    def gate(self, severity: Severity, confidence: float, has_patch: bool) -> str:
        if severity in self.block_on:
            if self.require_patch_for_block and not has_patch:
                return "warn"
            return "block"
        if severity in self.warn_on or confidence < self.min_confidence:
            return "warn"
        return "pass"


DEFAULT_POLICY = PolicyProfile()
STRICT_POLICY = PolicyProfile(
    name="strict",
    block_on=(Severity.CRITICAL, Severity.HIGH),
    warn_on=(Severity.MEDIUM, Severity.LOW),
    min_confidence=0.35,
)
FAST_POLICY = PolicyProfile(
    name="fast",
    block_on=(Severity.CRITICAL,),
    warn_on=(Severity.HIGH,),
    min_confidence=0.65,
    max_findings=20,
)
