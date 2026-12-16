from __future__ import annotations

import json

from conftest import API_KEY, FakeLLM, make_client


def triage_output() -> str:
    return json.dumps(
        {
            "summary": "The username is concatenated into a shell command.",
            "outcome": "true_positive",
            "confidence": 0.9,
            "false_positive_reason": None,
            "severity": "high",
            "exploitability": {
                "score": 9.0,
                "reachability": "reachable",
                "attack_vector": "network",
                "privileges_required": "none",
                "user_interaction": False,
                "factors": ["request-controlled username", "shell=True"],
            },
            "business_impact": {
                "score": 8.0,
                "data_sensitivity": "confidential",
                "blast_radius": "service",
                "rationale": "The authentication service can run arbitrary commands.",
            },
            "evidence": ["subprocess.run(\"id \" + username, shell=True)"],
            "remediation": {
                "summary": "Use an argument list and disable the shell.",
                "steps": ["Pass a list to subprocess.run.", "Set shell=False."],
                "verification": "Add a test with a semicolon in the username.",
                "patch": "--- a/app/auth.py\n+++ b/app/auth.py\n@@ -9 +9 @@\n-    result = subprocess.run(\"id \" + username, shell=True)\n+    result = subprocess.run([\"id\", username], shell=False)\n",
            },
            "investigation_steps": ["Find all callers of login()."],
            "references": ["https://cwe.mitre.org/data/definitions/78.html"],
            "triage_notes": [],
        }
    )


def triage_payload() -> dict:
    return {
        "repository": {"provider": "github", "owner": "acme", "name": "payments-api"},
        "revision": "9b7d11e",
        "finding": {
            "scanner": "semgrep",
            "rule_id": "py.subprocess-shell-true",
            "title": "subprocess with shell=True",
            "message": "User input reaches subprocess with shell=True",
            "severity": "high",
            "file": "app/auth.py",
            "start_line": 9,
            "end_line": 9,
            "snippet": 'result = subprocess.run("id " + username, shell=True)',
        },
        "code_context": [
            {
                "file": "app/auth.py",
                "content": "def login(username):\n    result = subprocess.run(\"id \" + username, shell=True)\n    return result.returncode == 0",
                "start_line": 8,
            }
        ],
        "options": {"thinking": "disabled", "reasoning_effort": "low", "include_patch": True},
    }


def test_triage_finding() -> None:
    fake = FakeLLM([triage_output()])
    client = make_client(fake)
    response = client.post(
        "/v1/triage/finding",
        headers={"X-API-Key": API_KEY},
        json=triage_payload(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["assessment"]["outcome"] == "true_positive"
    assert body["assessment"]["risk_score"] == 86
    assert body["assessment"]["priority"] == "P0"
    assert body["remediation"]["patch"]["format"] == "unified_diff"
    assert body["runtime"]["thinking"] is False
    assert response.headers["X-Priority"] == "P0"
    assert len(fake.calls) == 1


def test_sarif_triage() -> None:
    sarif = {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "semgrep",
                        "rules": [
                            {
                                "id": "py.subprocess-shell-true",
                                "shortDescription": {"text": "subprocess with shell=True"},
                                "helpUri": "https://semgrep.dev/r/python.subprocess-shell-true",
                                "properties": {"tags": ["security", "external/cwe/cwe-78"]},
                            }
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": "py.subprocess-shell-true",
                        "level": "error",
                        "message": {"text": "User input reaches a shell"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "app/auth.py"},
                                    "region": {
                                        "startLine": 9,
                                        "endLine": 9,
                                        "snippet": {"text": 'subprocess.run("id " + username, shell=True)'},
                                    },
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }
    payload = {
        "repository": {"provider": "github", "owner": "acme", "name": "payments-api"},
        "sarif": sarif,
        "options": {"thinking": "disabled", "reasoning_effort": "low", "max_results": 5},
    }
    client = make_client(FakeLLM([triage_output()]))
    response = client.post(
        "/v1/triage/sarif",
        headers={"X-API-Key": API_KEY},
        json=payload,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_results"] == 1
    assert body["triaged_results"] == 1
    assert body["items"][0]["finding_id"].startswith("tri_")
    assert body["usage"]["total_tokens"] == 150
