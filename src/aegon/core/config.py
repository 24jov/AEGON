from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AEGON Security Engine"
    app_version: str = "0.1.0"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    app_log_level: str = "INFO"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8080, ge=1, le=65535)

    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    llm_mode: Literal["auto", "live", "mock"] = "auto"
    deepseek_timeout_seconds: float = Field(default=120.0, gt=1.0, le=600.0)
    deepseek_max_retries: int = Field(default=2, ge=0, le=5)
    allow_custom_deepseek_base_url: bool = False

    dev_api_key: SecretStr = SecretStr("sk-local-dev-change-me")
    dev_tenant_id: str = "tenant_local"
    dev_tenant_name: str = "Local Development"
    tenant_api_keys_json: str | None = None
    default_rate_limit_rpm: int = Field(default=60, ge=1, le=100_000)

    max_diff_chars: int = Field(default=120_000, ge=2_000, le=2_000_000)
    max_files_per_review: int = Field(default=60, ge=1, le=500)
    max_file_chars: int = Field(default=30_000, ge=500, le=500_000)
    max_context_chars: int = Field(default=16_000, ge=0, le=500_000)
    max_alert_chars: int = Field(default=160_000, ge=2_000, le=2_000_000)
    max_findings: int = Field(default=50, ge=1, le=200)
    llm_max_tokens: int = Field(default=8_000, ge=512, le=384_000)
    llm_schema_retries: int = Field(default=1, ge=0, le=3)

    price_cache_hit_peak_usd_per_mtok: float = Field(default=0.006, ge=0.0)
    price_cache_miss_peak_usd_per_mtok: float = Field(default=0.3, ge=0.0)
    price_output_peak_usd_per_mtok: float = Field(default=1.2, ge=0.0)
    offpeak_multiplier: float = Field(default=0.5, ge=0.0, le=1.0)

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"]
    )
    request_id_header: str = "X-Request-ID"

    @field_validator("deepseek_base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        value = value.rstrip("/")
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("DEEPSEEK_BASE_URL must be an https URL")
        return value

    @model_validator(mode="after")
    def validate_upstream(self) -> Settings:
        host = (urlparse(self.deepseek_base_url).hostname or "").lower()
        if host != "api.deepseek.com" and not self.allow_custom_deepseek_base_url:
            raise ValueError(
                "DEEPSEEK_BASE_URL must point directly at https://api.deepseek.com. "
                "Set ALLOW_CUSTOM_DEEPSEEK_BASE_URL=true only for an approved gateway."
            )
        if self.deepseek_model != "deepseek-flash":
            raise ValueError(
                "This service is pinned to DEEPSEEK_MODEL=deepseek-flash "
                "(served by DeepSeek-V4.1-Flash-1017)."
            )
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env in ("staging", "production")

    @property
    def effective_llm_mode(self) -> Literal["live", "mock"]:
        if self.llm_mode == "mock":
            return "mock"
        if self.llm_mode == "live":
            return "live"
        return "live" if self.has_api_key else "mock"

    @property
    def has_api_key(self) -> bool:
        return bool(
            self.deepseek_api_key
            and self.deepseek_api_key.get_secret_value().strip()
        )

    def require_live_config(self) -> None:
        if self.effective_llm_mode == "live" and not self.has_api_key:
            raise RuntimeError(
                "LLM_MODE is 'live' but DEEPSEEK_API_KEY is not set. "
                "Set the key or use LLM_MODE=mock for offline development."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
