from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import SecretStr, ValidationError

from aegon.core.config import Settings
from aegon.domain.enums import ReasoningEffort
from aegon.services.deepseek import DeepSeekClient
from aegon.services.llm import LLMRequest


def live_settings() -> Settings:
    return Settings(
        app_env="test",
        llm_mode="live",
        deepseek_api_key=SecretStr("sk-test"),
        cors_origins=[],
    )


def fake_completion() -> SimpleNamespace:
    message = SimpleNamespace(content='{"summary":"ok","review_notes":[],"findings":[]}')
    choice = SimpleNamespace(message=message, finish_reason="stop")
    usage = SimpleNamespace(
        prompt_tokens=100,
        completion_tokens=50,
        total_tokens=150,
        prompt_cache_hit_tokens=80,
        prompt_cache_miss_tokens=20,
        completion_tokens_details=SimpleNamespace(reasoning_tokens=7),
    )
    return SimpleNamespace(choices=[choice], usage=usage, _request_id="upstream-123")


def request(thinking: bool) -> LLMRequest:
    return LLMRequest(
        task="pr_review",
        system_prompt="system",
        user_prompt="user",
        thinking=thinking,
        reasoning_effort=ReasoningEffort.HIGH,
        max_tokens=8000,
        user_id="tenant_abc",
    )


@pytest.mark.asyncio
async def test_official_endpoint_and_thinking_parameters() -> None:
    client = DeepSeekClient(live_settings())
    create = AsyncMock(return_value=fake_completion())
    client._client.chat.completions.create = create

    response = await client.complete_json(request(thinking=True))
    assert response.total_tokens == 150
    assert response.cache_hit_tokens == 80
    assert response.reasoning_tokens == 7
    assert response.upstream_request_id == "upstream-123"

    kwargs = create.await_args.kwargs
    assert kwargs["model"] == "deepseek-flash"
    assert kwargs["response_format"] == {"type": "json_object"}
    assert kwargs["reasoning_effort"] == "high"
    assert kwargs["extra_body"]["thinking"] == {"type": "enabled"}
    assert kwargs["extra_body"]["user_id"] == "tenant_abc"
    assert "temperature" not in kwargs
    assert str(client._client.base_url).rstrip("/") == "https://api.deepseek.com"
    await client.aclose()


@pytest.mark.asyncio
async def test_non_thinking_passes_temperature() -> None:
    client = DeepSeekClient(live_settings())
    create = AsyncMock(return_value=fake_completion())
    client._client.chat.completions.create = create
    await client.complete_json(request(thinking=False))
    kwargs = create.await_args.kwargs
    assert kwargs["extra_body"]["thinking"] == {"type": "disabled"}
    assert kwargs["temperature"] == 0.0
    await client.aclose()


@pytest.mark.asyncio
async def test_user_key_works_without_server_key() -> None:
    settings = Settings(app_env="test", llm_mode="mock", cors_origins=[])
    client = DeepSeekClient(settings, api_key="sk-user-key")
    assert client._api_key == "sk-user-key"
    await client.aclose()


@pytest.mark.asyncio
async def test_per_request_key_is_used() -> None:
    client = DeepSeekClient(live_settings(), api_key="sk-user-key")
    create = AsyncMock(return_value=fake_completion())
    client._client.chat.completions.create = create
    await client.complete_json(request(thinking=True))
    assert create.await_args.kwargs["model"] == "deepseek-flash"
    assert client._api_key == "sk-user-key"
    await client.aclose()


@pytest.mark.asyncio
async def test_verify_key_uses_models_endpoint() -> None:
    client = DeepSeekClient(live_settings())
    models_list = AsyncMock(return_value=[])
    client._client.models.list = models_list
    await client.verify_key()
    models_list.assert_awaited_once()
    await client.aclose()


def test_void_endpoint_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="test",
            llm_mode="live",
            deepseek_api_key=SecretStr("sk-test"),
            deepseek_base_url="https://voidinterface.com/v1",
            cors_origins=[],
        )


def test_live_mode_requires_key() -> None:
    settings = Settings(app_env="test", llm_mode="live", cors_origins=[])
    with pytest.raises(RuntimeError):
        settings.require_live_config()
