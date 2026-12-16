from __future__ import annotations

from typing import Literal

from aegon.schemas.common import StrictModel, TenantSummary


class MeResponse(StrictModel):
    tenant: TenantSummary
    provider: Literal["deepseek"] = "deepseek"
    model: str = "deepseek-flash"
    mode: Literal["live", "mock"]
    base_url: str
    zdr_default: bool
    rate_limit_rpm: int
    policy_profiles: list[str]


class DeepSeekKeyStatus(StrictModel):
    valid: bool = True
    model: str = "deepseek-flash"
