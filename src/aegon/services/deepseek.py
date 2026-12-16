from __future__ import annotations

import logging

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    RateLimitError,
)

from aegon.core.config import Settings
from aegon.core.errors import LLMUpstreamError
from aegon.services.llm import LLMRequest, LLMResponse, LLMTruncatedError

logger = logging.getLogger(__name__)


class DeepSeekClient:
    """Thin wrapper around the official DeepSeek OpenAI-compatible endpoint.

    Critical configuration:
    - base_url: https://api.deepseek.com (not /v1, not a third-party proxy)
    - model: deepseek-flash (DeepSeek-V4.1-Flash-1017)
    - response_format: {"type": "json_object"} (DeepSeek JSON Output)
    - thinking is passed through extra_body; reasoning_effort is top-level

    The client can be constructed with a per-request API key supplied by a user.
    That key is kept only in memory for the lifetime of this client.
    """

    mode = "live"

    def __init__(self, settings: Settings, api_key: str | None = None) -> None:
        resolved_key = (
            api_key.strip()
            if api_key is not None
            else settings.deepseek_api_key.get_secret_value().strip()
            if settings.has_api_key
            else ""
        )
        if not resolved_key:
            raise RuntimeError("A DeepSeek API key is required for the live client")
        self._settings = settings
        self._api_key = resolved_key
        self._client = AsyncOpenAI(
            api_key=self._api_key,
            base_url=settings.deepseek_base_url,
            timeout=settings.deepseek_timeout_seconds,
            max_retries=settings.deepseek_max_retries,
        )

    async def complete_json(self, request: LLMRequest) -> LLMResponse:
        thinking_payload = {"type": "enabled" if request.thinking else "disabled"}
        extra_body: dict[str, object] = {
            "thinking": thinking_payload,
            "user_id": request.user_id,
        }
        kwargs: dict[str, object] = {
            "model": self._settings.deepseek_model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": request.max_tokens,
            "reasoning_effort": request.reasoning_effort.value,
            "extra_body": extra_body,
            "stream": False,
        }
        # deepseek-flash ignores temperature in thinking mode. Setting 0.0 for
        # non-thinking triage keeps high-volume verdicts as stable as possible.
        if not request.thinking:
            kwargs["temperature"] = 0.0

        try:
            response = await self._client.chat.completions.create(**kwargs)
        except APITimeoutError as exc:
            logger.warning("deepseek_timeout", extra={"timeout_s": self._settings.deepseek_timeout_seconds})
            raise LLMUpstreamError(
                "DeepSeek timed out while analyzing the request.",
                status_code=504,
                code="deepseek_timeout",
            ) from exc
        except RateLimitError as exc:
            logger.warning("deepseek_rate_limited")
            raise LLMUpstreamError(
                "DeepSeek is rate limiting this account. Retry with backoff.",
                status_code=503,
                code="deepseek_rate_limited",
            ) from exc
        except AuthenticationError as exc:
            logger.warning("deepseek_authentication_failed")
            raise LLMUpstreamError(
                "DeepSeek rejected the API key.",
                status_code=503,
                code="deepseek_auth_failed",
            ) from exc
        except APIConnectionError as exc:
            logger.warning("deepseek_connection_error")
            raise LLMUpstreamError(
                "Could not connect to the DeepSeek API.",
                status_code=503,
                code="deepseek_connection_error",
            ) from exc
        except APIStatusError as exc:
            logger.warning(
                "deepseek_api_status",
                extra={"upstream_status": exc.status_code, "upstream_request_id": exc.request_id},
            )
            raise LLMUpstreamError(
                "DeepSeek returned an unexpected upstream status.",
                details={"upstream_status": exc.status_code},
            ) from exc

        choice = response.choices[0]
        text = choice.message.content or ""
        usage = response.usage
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        total_tokens = int(getattr(usage, "total_tokens", prompt_tokens + completion_tokens) or 0)

        cache_hit = getattr(usage, "prompt_cache_hit_tokens", None)
        if cache_hit is None:
            details = getattr(usage, "prompt_tokens_details", None)
            cache_hit = getattr(details, "cached_tokens", 0) if details else 0
        cache_hit = int(cache_hit or 0)
        cache_miss = getattr(usage, "prompt_cache_miss_tokens", None)
        cache_miss = int(cache_miss if cache_miss is not None else max(0, prompt_tokens - cache_hit))

        completion_details = getattr(usage, "completion_tokens_details", None)
        reasoning_tokens = int(getattr(completion_details, "reasoning_tokens", 0) or 0) if completion_details else 0
        finish_reason = choice.finish_reason or "unknown"
        result = LLMResponse(
            text=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cache_hit_tokens=min(cache_hit, prompt_tokens),
            cache_miss_tokens=cache_miss,
            reasoning_tokens=reasoning_tokens,
            finish_reason=finish_reason,
            upstream_request_id=getattr(response, "_request_id", None),
        )

        if finish_reason == "length":
            raise LLMTruncatedError("DeepSeek output was truncated at max_tokens", response=result)
        if finish_reason == "content_filter":
            raise LLMUpstreamError(
                "DeepSeek content filtering removed the response.",
                code="deepseek_content_filtered",
            )
        if not text.strip():
            # DeepSeek JSON Output replaces unrecognizable JSON with spaces.
            raise LLMUpstreamError(
                "DeepSeek returned an empty JSON payload. Retry the request.",
                code="deepseek_empty_json",
            )

        return result

    async def verify_key(self) -> None:
        """Validate the key with the lightweight Models endpoint.

        This does not spend inference tokens. The endpoint is part of DeepSeek's
        OpenAI-compatible API. Only authentication/connectivity failures are
        surfaced to the caller.
        """

        try:
            await self._client.models.list()
        except AuthenticationError as exc:
            logger.warning("deepseek_key_rejected")
            raise LLMUpstreamError(
                "DeepSeek rejected this API key.",
                status_code=503,
                code="deepseek_auth_failed",
            ) from exc
        except APITimeoutError as exc:
            raise LLMUpstreamError(
                "DeepSeek timed out while checking the key.",
                status_code=504,
                code="deepseek_timeout",
            ) from exc
        except RateLimitError as exc:
            raise LLMUpstreamError(
                "DeepSeek is rate limiting this account. Try again shortly.",
                status_code=503,
                code="deepseek_rate_limited",
            ) from exc
        except APIConnectionError as exc:
            raise LLMUpstreamError(
                "Could not connect to the DeepSeek API.",
                status_code=503,
                code="deepseek_connection_error",
            ) from exc
        except APIStatusError as exc:
            raise LLMUpstreamError(
                "DeepSeek returned an unexpected status while checking the key.",
                details={"upstream_status": exc.status_code},
            ) from exc

    async def aclose(self) -> None:
        await self._client.close()
