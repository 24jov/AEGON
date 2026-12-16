from __future__ import annotations

import hashlib
import hmac
import json
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from aegon.core.config import Settings
from aegon.domain.enums import Plan
from aegon.domain.policy import DEFAULT_POLICY, FAST_POLICY, STRICT_POLICY, PolicyProfile


class TenantConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=120)
    api_key: SecretStr
    plan: Plan = Plan.DEVELOPER
    rate_limit_rpm: int = Field(default=60, ge=1, le=100_000)
    allowed_models: tuple[str, ...] = ("deepseek-flash",)
    zdr_default: bool = False
    default_policy: str = "default"
    policies: dict[str, PolicyProfile] = Field(default_factory=dict)

    @field_validator("allowed_models")
    @classmethod
    def only_flash(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if "deepseek-flash" not in value:
            raise ValueError("allowed_models must include deepseek-flash")
        return value

    def resolved_policies(self) -> dict[str, PolicyProfile]:
        policies = {
            DEFAULT_POLICY.name: DEFAULT_POLICY,
            STRICT_POLICY.name: STRICT_POLICY,
            FAST_POLICY.name: FAST_POLICY,
            **self.policies,
        }
        if self.default_policy not in policies:
            raise ValueError(
                f"default_policy '{self.default_policy}' is not defined for tenant {self.tenant_id}"
            )
        return policies


class Tenant(BaseModel):
    model_config = ConfigDict(frozen=True)

    tenant_id: str
    name: str
    plan: Plan
    api_key_hash: str
    rate_limit_rpm: int
    allowed_models: tuple[str, ...]
    zdr_default: bool
    default_policy: str
    policies: dict[str, PolicyProfile]

    @property
    def cache_user_id(self) -> str:
        # Stable, privacy-preserving partition for DeepSeek's KV-cache
        # isolation. Never send a customer identifier or email upstream.
        return f"tenant_{self.api_key_hash[:16]}"

    def policy(self, name: str | None) -> PolicyProfile:
        selected = name or self.default_policy
        try:
            return self.policies[selected]
        except KeyError as exc:
            allowed = ", ".join(sorted(self.policies))
            raise KeyError(f"Unknown policy profile '{selected}'. Allowed: {allowed}") from exc


def hash_api_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class TenantRegistry:
    """In-memory bootstrap registry.

    Production should load the same Tenant shape from PostgreSQL, where only
    keyed hashes (HMAC-SHA256 with a server-side pepper) are stored.
    """

    def __init__(self, tenants: list[Tenant]) -> None:
        if not tenants:
            raise ValueError("At least one tenant must be configured")
        self._tenants = tuple(tenants)
        self._by_id = {tenant.tenant_id: tenant for tenant in tenants}
        if len(self._by_id) != len(tenants):
            raise ValueError("Tenant ids must be unique")

    @property
    def tenants(self) -> tuple[Tenant, ...]:
        return self._tenants

    def authenticate(self, raw_key: str) -> Tenant | None:
        presented = hash_api_key(raw_key)
        match: Tenant | None = None
        # Compare every hash to avoid leaking which prefix was valid via timing.
        for tenant in self._tenants:
            if hmac.compare_digest(tenant.api_key_hash, presented):
                match = tenant
        return match

    def get(self, tenant_id: str) -> Tenant | None:
        return self._by_id.get(tenant_id)

    @classmethod
    def from_settings(cls, settings: Settings) -> TenantRegistry:
        bootstrap = TenantConfig(
            tenant_id=settings.dev_tenant_id,
            name=settings.dev_tenant_name,
            api_key=settings.dev_api_key,
            plan=Plan.DEVELOPER,
            rate_limit_rpm=settings.default_rate_limit_rpm,
            zdr_default=False,
            default_policy="default",
        )
        raw_tenants: list[TenantConfig] = [bootstrap]
        if settings.tenant_api_keys_json and settings.tenant_api_keys_json.strip():
            payload = json.loads(settings.tenant_api_keys_json)
            if not isinstance(payload, list):
                raise ValueError("TENANT_API_KEYS_JSON must be a JSON array")
            raw_tenants.extend(TenantConfig.model_validate(item) for item in payload)

        tenants = [
            Tenant(
                tenant_id=item.tenant_id,
                name=item.name,
                plan=item.plan,
                api_key_hash=hash_api_key(item.api_key.get_secret_value()),
                rate_limit_rpm=item.rate_limit_rpm,
                allowed_models=item.allowed_models,
                zdr_default=item.zdr_default,
                default_policy=item.default_policy,
                policies=item.resolved_policies(),
            )
            for item in raw_tenants
        ]
        tenant_ids = [tenant.tenant_id for tenant in tenants]
        if len(set(tenant_ids)) != len(tenant_ids):
            raise ValueError("Tenant ids must be unique across bootstrap and TENANT_API_KEYS_JSON")
        return cls(tenants)


TenantDep = Annotated[Tenant, "Authenticated tenant"]
