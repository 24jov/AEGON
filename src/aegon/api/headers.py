from __future__ import annotations

from fastapi import Response

from aegon.schemas.common import RuntimeInfo, Usage


def apply_analysis_headers(response: Response, usage: Usage, runtime: RuntimeInfo) -> None:
    response.headers["X-DeepSeek-Model"] = runtime.model
    response.headers["X-LLM-Mode"] = runtime.mode
    response.headers["X-Prompt-Tokens"] = str(usage.prompt_tokens)
    response.headers["X-Completion-Tokens"] = str(usage.completion_tokens)
    response.headers["X-Total-Tokens"] = str(usage.total_tokens)
    response.headers["X-Cache-Hit-Tokens"] = str(usage.cache_hit_tokens)
    response.headers["X-Upstream-Cost-USD"] = f"{usage.upstream_cost_usd:.8f}"
