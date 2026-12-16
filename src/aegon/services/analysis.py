from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from aegon.core.config import Settings
from aegon.core.errors import LLMSchemaError
from aegon.services.llm import LLMClient, LLMRequest, LLMResponse, LLMTruncatedError

OutputModel = TypeVar("OutputModel", bound=BaseModel)


@dataclass(frozen=True)
class LLMCallResult:
    parsed: BaseModel
    response: LLMResponse
    attempts: int


def _extract_json(text: str) -> str:
    candidate = text.strip()
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        candidate = "\n".join(lines).strip()
    if candidate.startswith("{"):
        return candidate
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start >= 0 and end > start:
        return candidate[start : end + 1]
    return candidate


def _validation_details(exc: ValidationError) -> dict:
    errors = exc.errors(include_url=False, include_input=False)
    return {
        "errors": [
            {
                "path": ".".join(str(part) for part in error.get("loc", ())),
                "type": error.get("type"),
                "message": error.get("msg"),
            }
            for error in errors[:20]
        ]
    }


def _sum_usage(first: LLMResponse | None, second: LLMResponse) -> LLMResponse:
    if first is None:
        return second
    return replace(
        second,
        prompt_tokens=first.prompt_tokens + second.prompt_tokens,
        completion_tokens=first.completion_tokens + second.completion_tokens,
        total_tokens=first.total_tokens + second.total_tokens,
        cache_hit_tokens=first.cache_hit_tokens + second.cache_hit_tokens,
        cache_miss_tokens=first.cache_miss_tokens + second.cache_miss_tokens,
        reasoning_tokens=first.reasoning_tokens + second.reasoning_tokens,
    )


async def call_structured[OutputModel: BaseModel](
    *,
    llm: LLMClient,
    request: LLMRequest,
    model: type[OutputModel],
    settings: Settings,
) -> LLMCallResult:
    """Call DeepSeek JSON mode, validate, and repair once (configurable).

    DeepSeek exposes JSON Output (`json_object`), not JSON Schema response
    format. Strict Pydantic validation plus a schema-error repair turn is how
    this service enforces its response contract.
    """

    aggregate: LLMResponse | None = None
    current = request
    max_attempts = 1 + settings.llm_schema_retries
    last_error: ValidationError | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = await llm.complete_json(current)
        except LLMTruncatedError as exc:
            aggregate = _sum_usage(aggregate, exc.response or LLMResponse(text="", finish_reason="length"))
            if attempt >= max_attempts:
                raise LLMSchemaError(
                    "DeepSeek output was truncated before a complete JSON object was produced."
                ) from None
            current = replace(
                current,
                max_tokens=min(384_000, max(current.max_tokens * 2, 8_000)),
                user_prompt=current.user_prompt
                + "\n\nYour previous response was truncated. Return a shorter, complete JSON object that obeys the schema.",
            )
            continue

        aggregate = _sum_usage(aggregate, response)
        try:
            payload = json.loads(_extract_json(response.text))
            if not isinstance(payload, dict):
                raise ValueError("JSON root must be an object")
            parsed = model.model_validate(payload)
        except (json.JSONDecodeError, ValueError, ValidationError) as exc:
            if isinstance(exc, ValidationError):
                last_error = exc
                details = _validation_details(exc)
            else:
                details = {"errors": [{"path": "", "type": "json_invalid", "message": str(exc)}]}
            if attempt >= max_attempts:
                raise LLMSchemaError(
                    "DeepSeek returned JSON that did not match the required schema.",
                    details=details,
                ) from exc
            current = replace(
                current,
                user_prompt=current.user_prompt
                + "\n\nSCHEMA REPAIR: Your previous JSON did not satisfy the contract. "
                + "Fix these errors and return the complete object again, with no markdown:\n"
                + json.dumps(details, ensure_ascii=False),
            )
            continue

        if aggregate is None:
            aggregate = response
        return LLMCallResult(parsed=parsed, response=aggregate, attempts=attempt)

    if last_error is not None:
        raise LLMSchemaError(
            "DeepSeek returned JSON that did not match the required schema.",
            details=_validation_details(last_error),
        )
    raise LLMSchemaError("DeepSeek did not return a valid structured response.")
