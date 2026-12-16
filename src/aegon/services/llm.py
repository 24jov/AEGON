from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from aegon.domain.enums import ReasoningEffort

TaskName = Literal["pr_review", "triage_finding", "correlate_alerts"]


@dataclass(frozen=True)
class LLMRequest:
    task: TaskName
    system_prompt: str
    user_prompt: str
    thinking: bool
    reasoning_effort: ReasoningEffort
    max_tokens: int
    user_id: str
    # Internal, never sent upstream. Used by the offline deterministic provider.
    mock_context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMResponse:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    reasoning_tokens: int = 0
    finish_reason: str = "stop"
    upstream_request_id: str | None = None


class LLMClient(Protocol):
    mode: Literal["live", "mock"]

    async def complete_json(self, request: LLMRequest) -> LLMResponse: ...

    async def aclose(self) -> None: ...


class LLMTruncatedError(Exception):
    """Raised when the upstream model hits max_tokens before valid JSON ends."""

    def __init__(self, message: str, response: LLMResponse | None = None) -> None:
        super().__init__(message)
        self.response = response
