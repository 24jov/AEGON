from __future__ import annotations

import json

from conftest import API_KEY, FakeLLM, make_client


def correlation_output() -> str:
    return json.dumps(
        {
            "title": "Encoded PowerShell beacon from finance workstation",
            "summary": "A finance host for [[EMAIL_1]] launched encoded PowerShell and later contacted a suspicious domain.",
            "severity": "high",
            "confidence": 0.84,
            "attack_stage": "command_and_control",
            "clusters": [
                {
                    "label": "Persistence and C2",
                    "alert_ids": ["a1", "a2"],
                    "rationale": "Same host and domain within four minutes.",
                }
            ],
            "timeline": [
                {
                    "timestamp": "2026-12-08T01:55:00Z",
                    "event": "Encoded PowerShell started from winword.exe",
                    "alert_ids": ["a1"],
                    "significance": "high",
                },
                {
                    "timestamp": "2026-12-08T01:57:00Z",
                    "event": "Beacon to evil.example",
                    "alert_ids": ["a2"],
                    "significance": "high",
                },
            ],
            "indicators": [
                {
                    "type": "domain",
                    "value": "evil.example",
                    "role": "suspicious",
                    "context": " contacted by two alerts",
                },
                {
                    "type": "ipv4",
                    "value": "[[PRIVATE_IPV4_1]]",
                    "role": "suspicious",
                    "context": "source workstation",
                },
            ],
            "impacted_assets": [
                {"type": "host", "name": "fin-01", "impact": "possible beaconing"}
            ],
            "mitre_techniques": [{"id": "T1059.001", "name": "PowerShell"}],
            "containment_actions": [
                {
                    "priority": 1,
                    "action": "Isolate fin-01",
                    "rationale": "C2 beacon observed",
                    "reversible": True,
                }
            ],
            "investigation_steps": ["Collect PowerShell script block logs."],
            "false_positive_likelihood": 0.15,
            "analyst_notes": [],
        }
    )


def alerts_payload() -> dict:
    return {
        "alerts": [
            {
                "id": "a1",
                "timestamp": "2026-12-08T01:55:00Z",
                "source": "edr",
                "rule_name": "Suspicious PowerShell",
                "severity": "high",
                "message": "Encoded PowerShell launched by winword.exe",
                "host": "fin-01",
                "user": "alice@example.com",
                "source_ip": "10.0.0.12",
                "process": "powershell.exe -enc ABC",
                "domain": "evil.example",
            },
            {
                "id": "a2",
                "timestamp": "2026-12-08T01:57:00Z",
                "source": "siem",
                "rule_name": "Outbound C2",
                "severity": "high",
                "message": "Beacon to suspicious domain",
                "host": "fin-01",
                "source_ip": "10.0.0.12",
                "destination_ip": "203.0.113.7",
                "domain": "evil.example",
            },
            {
                "id": "a3",
                "timestamp": "2026-12-08T02:05:00Z",
                "source": "identity",
                "rule_name": "MFA fatigue",
                "severity": "medium",
                "message": "Multiple MFA prompts for alice",
                "user": "alice@example.com",
            },
        ],
        "environment": "production",
        "options": {"thinking": "enabled", "reasoning_effort": "high"},
    }


def test_correlate_alerts() -> None:
    fake = FakeLLM([correlation_output()])
    client = make_client(fake)
    response = client.post(
        "/v1/alerts/correlate",
        headers={"X-API-Key": API_KEY},
        json=alerts_payload(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["incident_id"].startswith("inc_")
    assert body["clusters"][0]["alert_ids"] == ["a1", "a2"]
    assert body["timeline"][0]["alert_ids"] == ["a1"]
    assert body["mitre_techniques"][0]["id"] == "T1059.001"
    assert body["data_handling"]["redactions"]["by_type"]["PRIVATE_IPV4"] == 1
    assert "alice@example.com" in body["assessment"]["summary"]
    assert "10.0.0.12" in json.dumps(body["indicators"])
    prompt = fake.calls[0].user_prompt
    assert "alice@example.com" not in prompt
    assert "10.0.0.12" not in prompt
    assert "[[EMAIL_1]]" in prompt
    assert "[[PRIVATE_IPV4_1]]" in prompt


def test_unknown_alert_ids_are_filtered() -> None:
    output = json.loads(correlation_output())
    output["clusters"][0]["alert_ids"] = ["missing", "a2"]
    output["timeline"][0]["alert_ids"] = ["missing"]
    client = make_client(FakeLLM([json.dumps(output)]))
    response = client.post(
        "/v1/alerts/correlate",
        headers={"X-API-Key": API_KEY},
        json=alerts_payload(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["clusters"][0]["alert_ids"] == ["a2"]
    assert all("missing" not in item["alert_ids"] for item in body["timeline"])
