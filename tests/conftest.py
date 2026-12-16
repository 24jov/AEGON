from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from aegon.core.config import Settings
from aegon.main import create_app
from aegon.services.llm import LLMRequest, LLMResponse

ROOT = Path(__file__).resolve().parents[1]
API_KEY = "test-key"


@dataclass
class FakeLLM:
    responses: list[str]
    mode: str = "mock"
    calls: list[LLMRequest] = field(default_factory=list)

    async def complete_json(self, request: LLMRequest) -> LLMResponse:
        self.calls.append(request)
        index = min(len(self.calls) - 1, len(self.responses) - 1)
        return LLMResponse(
            text=self.responses[index],
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150,
            cache_hit_tokens=80,
            cache_miss_tokens=20,
            reasoning_tokens=10,
            upstream_request_id="fake-request",
        )

    async def aclose(self) -> None:
        return None


def test_settings(**overrides: Any) -> Settings:
    values = {
        "app_env": "test",
        "llm_mode": "mock",
        "dev_api_key": SecretStr(API_KEY),
        "dev_tenant_id": "tenant_test",
        "default_rate_limit_rpm": 1_000,
        "cors_origins": [],
    }
    values.update(overrides)
    return Settings(**values)


def make_client(llm: FakeLLM, **settings_overrides: Any) -> TestClient:
    app = create_app(test_settings(**settings_overrides), llm=llm)
    return TestClient(app)


def load_example(name: str) -> dict:
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


@pytest.fixture
def pr_payload() -> dict:
    return copy.deepcopy(load_example("pr_review_request.json"))


def pr_finding(**overrides: Any) -> dict:
    finding = {
        "title": "Unsafe shell execution",
        "category": "injection",
        "severity": "high",
        "confidence": 0.9,
        "file": "app/auth.py",
        "start_line": 9,
        "end_line": 9,
        "evidence": "subprocess.run(..., shell=True)",
        "description": "User input reaches a shell.",
        "impact": "An attacker can append shell metacharacters.",
        "remediation_steps": ["Use an argument list and disable shell."],
        "suggested_patch": None,
        "cwe": "CWE-78",
        "owasp": None,
        "references": [],
        "tags": ["command-injection"],
    }
    finding.update(overrides)
    return finding


def review_json(findings: list[dict] | None = None, summary: str = "Review complete.") -> str:
    return json.dumps(
        {
            "summary": summary,
            "review_notes": [],
            "findings": findings if findings is not None else [pr_finding()],
        }
    )
