from __future__ import annotations

import json

from conftest import API_KEY, FakeLLM, make_client, pr_finding, review_json


def test_health_is_public() -> None:
    client = make_client(FakeLLM([review_json()]))
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_me_returns_tenant_and_runtime() -> None:
    client = make_client(FakeLLM([review_json()]))
    response = client.get("/v1/me", headers={"X-API-Key": API_KEY})
    assert response.status_code == 200
    body = response.json()
    assert body["tenant"]["tenant_id"] == "tenant_test"
    assert body["model"] == "deepseek-flash"
    assert body["mode"] == "mock"
    assert "default" in body["policy_profiles"]


def test_application_lifespan_starts_and_stops() -> None:
    from fastapi.testclient import TestClient

    from aegon.main import create_app
    from conftest import test_settings

    app = create_app(test_settings(), llm=FakeLLM([review_json()]))
    with TestClient(app) as client:
        assert client.get("/readyz").status_code == 200


def test_pr_review_requires_api_key(pr_payload: dict) -> None:
    client = make_client(FakeLLM([review_json()]))
    response = client.post("/v1/pr-review", json=pr_payload)
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "unauthorized"
    assert body["error"]["request_id"]
    assert response.headers["X-Request-ID"] == body["error"]["request_id"]


def test_pr_review_returns_structured_verdict(pr_payload: dict) -> None:
    fake = FakeLLM([review_json()])
    client = make_client(fake)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == "warn"
    assert body["risk_score"] > 0
    assert body["findings"][0]["location"]["file"] == "app/auth.py"
    assert body["findings"][0]["location"]["verified_against_diff"] is True
    assert body["counts"]["high"] == 1
    assert body["stats"]["files_changed"] == 2
    assert body["usage"]["total_tokens"] == 150
    assert body["runtime"]["model"] == "deepseek-flash"
    assert response.headers["X-Review-Verdict"] == "warn"
    assert response.headers["X-LLM-Mode"] == "mock"
    assert len(fake.calls) == 1
    assert fake.calls[0].thinking is True


def test_pr_review_redacts_before_llm_and_restores_response(pr_payload: dict) -> None:
    output = review_json(
        [
            pr_finding(
                severity="critical",
                title="Hard-coded API key",
                category="secrets",
                start_line=4,
                evidence='API_KEY = "[[QUOTED_SECRET_1]]"',
                cwe="CWE-798",
            )
        ],
        summary="Contact [[EMAIL_1]]; host [[PRIVATE_IPV4_1]]; key [[QUOTED_SECRET_1]].",
    )
    fake = FakeLLM([output])
    client = make_client(fake)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert response.status_code == 200
    prompt = fake.calls[0].user_prompt
    assert "alice@example.com" not in prompt
    assert "10.0.0.12" not in prompt
    assert "sk-live-4f9a8b7c6d5e4f3a2b1c" not in prompt
    assert "[[EMAIL_1]]" in prompt
    assert "[[PRIVATE_IPV4_1]]" in prompt
    assert "[[QUOTED_SECRET_1]]" in prompt

    body = response.json()
    assert "alice@example.com" in body["summary"]
    assert "10.0.0.12" in body["summary"]
    assert body["findings"][0]["evidence"].endswith("sk-live-4f9a8b7c6d5e4f3a2b1c\"")
    assert body["data_handling"]["redactions"]["by_type"]["EMAIL"] >= 1


def test_critical_finding_blocks(pr_payload: dict) -> None:
    fake = FakeLLM([review_json([pr_finding(severity="critical")])])
    client = make_client(fake)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == "block"
    assert body["blocking_finding_ids"] == [body["findings"][0]["id"]]
    assert response.headers["X-Review-Verdict"] == "block"


def test_unknown_file_is_dropped(pr_payload: dict) -> None:
    fake = FakeLLM([review_json([pr_finding(file="app/missing.py")])])
    client = make_client(fake)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    body = response.json()
    assert body["findings"] == []
    assert body["stats"]["invalid_locations_dropped"] == 1
    assert body["verdict"] == "pass"


def test_low_confidence_is_filtered(pr_payload: dict) -> None:
    fake = FakeLLM([review_json([pr_finding(confidence=0.2)])])
    client = make_client(fake)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    body = response.json()
    assert body["findings"] == []
    assert body["stats"]["findings_suppressed"] == 1


def test_schema_repair_retry(pr_payload: dict) -> None:
    fake = FakeLLM(["not json at all", review_json()])
    client = make_client(fake)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert response.status_code == 200
    assert len(fake.calls) == 2
    assert "SCHEMA REPAIR" in fake.calls[1].user_prompt


def test_schema_failure_returns_envelope(pr_payload: dict) -> None:
    fake = FakeLLM(["{}"])
    client = make_client(fake)
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "deepseek_schema_invalid"
    assert body["error"]["request_id"]


def test_invalid_diff_returns_422(pr_payload: dict) -> None:
    pr_payload["diff"] = "this is not a diff"
    client = make_client(FakeLLM([review_json()]))
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_diff"


def test_body_validation_does_not_echo_input() -> None:
    client = make_client(FakeLLM([review_json()]))
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json={"diff": "x", "repository": {"owner": "a", "name": "b"}},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    serialized = json.dumps(body)
    assert '"input"' not in serialized


def test_unknown_policy_profile(pr_payload: dict) -> None:
    pr_payload["policy_profile"] = "missing"
    client = make_client(FakeLLM([review_json()]))
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_policy_profile"


def test_rate_limit(pr_payload: dict) -> None:
    client = make_client(FakeLLM([review_json()]), default_rate_limit_rpm=1)
    first = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert first.status_code == 200
    second = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    )
    assert second.status_code == 429
    assert second.headers["Retry-After"]
    assert second.json()["error"]["code"] == "rate_limit_exceeded"


def test_audit_metadata_only(pr_payload: dict) -> None:
    client = make_client(FakeLLM([review_json()]))
    assert client.post(
        "/v1/pr-review",
        headers={"X-API-Key": API_KEY},
        json=pr_payload,
    ).status_code == 200
    response = client.get("/v1/audit/events", headers={"X-API-Key": API_KEY})
    assert response.status_code == 200
    event = response.json()["events"][0]
    assert event["endpoint"] == "/v1/pr-review"
    assert event["findings_total"] == 1
    serialized = json.dumps(event)
    assert "alice@example.com" not in serialized
    assert "shell=True" not in serialized
