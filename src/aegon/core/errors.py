from __future__ import annotations

from typing import Any


class APIError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers or {}


class AuthenticationError(APIError):
    def __init__(self, message: str = "A valid API key is required.") -> None:
        super().__init__(
            401,
            "unauthorized",
            message,
            headers={"WWW-Authenticate": "Bearer"},
        )


class PermissionDeniedError(APIError):
    def __init__(self, message: str = "The tenant is not allowed to perform this operation.") -> None:
        super().__init__(403, "forbidden", message)


class RateLimitExceeded(APIError):
    def __init__(self, limit: int, retry_after: int, reset_at: int) -> None:
        super().__init__(
            429,
            "rate_limit_exceeded",
            "Tenant request rate limit exceeded.",
            details={"limit": limit, "window_seconds": 60},
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(reset_at),
            },
        )


class InvalidPolicyError(APIError):
    def __init__(self, message: str) -> None:
        super().__init__(422, "invalid_policy_profile", message)


class InvalidInputError(APIError):
    def __init__(self, message: str, *, code: str = "invalid_input", details: dict | None = None) -> None:
        super().__init__(422, code, message, details=details)


class LLMUpstreamError(APIError):
    def __init__(
        self,
        message: str = "The upstream DeepSeek API is temporarily unavailable.",
        *,
        status_code: int = 502,
        code: str = "deepseek_unavailable",
        details: dict | None = None,
    ) -> None:
        super().__init__(status_code, code, message, details=details)


class LLMSchemaError(APIError):
    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(
            502,
            "deepseek_schema_invalid",
            message,
            details=details,
        )
