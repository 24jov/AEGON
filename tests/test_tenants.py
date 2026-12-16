from __future__ import annotations

import json

from conftest import API_KEY, FakeLLM, make_client, pr_finding, review_json


def gov_tenant_json() -> str:
    return json.dumps(
        [
            {
                "tenant_id": "tenant_gov",
                "name": "Government Platform",
                "api_key": "gov-key",
                "plan": "government",
                "rate_limit_rpm": 500,
                "zdr_default": True,
                "default_policy": "strict",
                "policies": {
                    "strict": {
                        "name": "strict",
                        "block_on": ["critical", "high"],
                        "warn_on": ["medium", "low"],
                        "min_confidence": 0.3,
                        "max_findings": 25,
                    }
                },
            }
        ]
    )


def test_tenant_policy_and_audit_isolation(pr_payload: dict) -> None:
    fake = FakeLLM([review_json([pr_finding(severity="high")])])
    client = make_client(fake, tenant_api_keys_json=gov_tenant_json())
    pr_payload["policy_profile"] = "strict"

    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": "gov-key"},
        json=pr_payload,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["tenant"] == {"tenant_id": "tenant_gov", "plan": "government"}
    assert body["policy"]["name"] == "strict"
    assert body["verdict"] == "block"
    assert body["data_handling"]["zdr"] is True
    assert body["data_handling"]["upstream_cache_isolation"] == "per_request"
    assert fake.calls[0].user_id.startswith("tenant_")

    local_audit = client.get("/v1/audit/events", headers={"X-API-Key": API_KEY})
    assert local_audit.status_code == 200
    assert local_audit.json()["count"] == 0

    gov_audit = client.get("/v1/audit/events", headers={"X-API-Key": "gov-key"})
    assert gov_audit.json()["events"][0]["tenant_id"] == "tenant_gov"


def test_unknown_key_does_not_fall_back(pr_payload: dict) -> None:
    client = make_client(FakeLLM([review_json()]), tenant_api_keys_json=gov_tenant_json())
    response = client.post(
        "/v1/pr-review",
        headers={"X-API-Key": "not-a-key"},
        json=pr_payload,
    )
    assert response.status_code == 401
