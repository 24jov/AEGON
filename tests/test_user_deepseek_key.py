from __future__ import annotations

from conftest import API_KEY, FakeLLM, make_client, review_json


class CapturingDeepSeekClient:
    mode = "live"
    instances: list[CapturingDeepSeekClient] = []

    def __init__(self, settings, api_key=None) -> None:  # noqa: ANN001
        self.settings = settings
        self.api_key = api_key
        self.closed = False
        self.requests = []
        CapturingDeepSeekClient.instances.append(self)

    async def complete_json(self, request):  # noqa: ANN001
        self.requests.append(request)
        from aegon.services.llm import LLMResponse

        return LLMResponse(
            text=review_json(),
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
        )

    async def aclose(self) -> None:
        self.closed = True


class CapturingVerifyClient:
    mode = "live"
    instances: list[CapturingVerifyClient] = []

    def __init__(self, settings, api_key=None) -> None:  # noqa: ANN001
        self.settings = settings
        self.api_key = api_key
        self.closed = False
        CapturingVerifyClient.instances.append(self)

    async def verify_key(self) -> None:
        return None

    async def aclose(self) -> None:
        self.closed = True


def test_request_header_uses_user_deepseek_key(pr_payload: dict, monkeypatch) -> None:  # noqa: ANN001
    CapturingDeepSeekClient.instances = []
    monkeypatch.setattr("aegon.api.deps.DeepSeekClient", CapturingDeepSeekClient)
    base = FakeLLM([review_json()])
    client = make_client(base)

    response = client.post(
        "/v1/pr-review",
        headers={
            "X-API-Key": API_KEY,
            "X-DeepSeek-API-Key": "sk-user-deepseek-key",
        },
        json=pr_payload,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["runtime"]["mode"] == "live"
    assert base.calls == []
    assert len(CapturingDeepSeekClient.instances) == 1
    user_client = CapturingDeepSeekClient.instances[0]
    assert user_client.api_key == "sk-user-deepseek-key"
    assert user_client.closed is True


def test_empty_deepseek_header_falls_back_to_server_provider(pr_payload: dict) -> None:
    base = FakeLLM([review_json()])
    client = make_client(base)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY, "X-DeepSeek-API-Key": "   "},
        json=pr_payload,
    )
    assert response.status_code == 200
    assert response.json()["runtime"]["mode"] == "mock"
    assert len(base.calls) == 1


def test_malformed_deepseek_key_is_rejected(pr_payload: dict) -> None:
    client = make_client(FakeLLM([review_json()]))
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY, "X-DeepSeek-API-Key": "sk-user key-with-space"},
        json=pr_payload,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_deepseek_key"


def test_verify_endpoint_checks_the_key(monkeypatch) -> None:  # noqa: ANN001
    CapturingVerifyClient.instances = []
    monkeypatch.setattr("aegon.api.v1.account.DeepSeekClient", CapturingVerifyClient)
    client = make_client(FakeLLM([review_json()]))
    response = client.post(
        "/v1/account/deepseek/verify",
        headers={"X-API-Key": API_KEY, "X-DeepSeek-API-Key": "sk-user-deepseek-key"},
    )
    assert response.status_code == 200
    assert response.json() == {"valid": True, "model": "deepseek-flash"}
    assert len(CapturingVerifyClient.instances) == 1
    verify_client = CapturingVerifyClient.instances[0]
    assert verify_client.api_key == "sk-user-deepseek-key"
    assert verify_client.closed is True


def test_verify_endpoint_requires_a_key() -> None:
    client = make_client(FakeLLM([review_json()]))
    response = client.post(
        "/v1/account/deepseek/verify",
        headers={"X-API-Key": API_KEY},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "missing_deepseek_key"


def test_me_reports_live_when_a_user_key_is_present() -> None:
    client = make_client(FakeLLM([review_json()]))
    response = client.get(
        "/v1/me",
        headers={"X-API-Key": API_KEY, "X-DeepSeek-API-Key": "sk-user-deepseek-key"},
    )
    assert response.status_code == 200
    assert response.json()["mode"] == "live"
