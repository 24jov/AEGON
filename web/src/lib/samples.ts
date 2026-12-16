import type { AlertsRequest, PRReviewRequest, TriageRequest } from "../api/types";

export const sampleDiff = `diff --git a/app/auth.py b/app/auth.py
index 3f1c2aa..9b7d11e 100644
--- a/app/auth.py
+++ b/app/auth.py
@@ -1,3 +1,13 @@
 import subprocess
+import os
+
+API_KEY = "sk-live-4f9a8b7c6d5e4f3a2b1c"
+ADMIN_EMAIL = "alice@example.com"
+SERVICE_HOST = "10.0.0.12"
+
 def login(username: str):
-    return username == "admin"
+    result = subprocess.run("id " + username, shell=True, capture_output=True)
+    return result.returncode == 0
+
+def build_query(user_id):
+    return "SELECT * FROM users WHERE id = " + user_id
diff --git a/requirements.txt b/requirements.txt
index 8e1f0aa..1c2d3bb 100644
--- a/requirements.txt
+++ b/requirements.txt
@@ -1,2 +1,3 @@
 fastapi==0.115.0
+requests==2.19.1
 uvicorn==0.30.0
`;

export const sampleReview: PRReviewRequest = {
  repository: {
    provider: "github",
    owner: "acme-security",
    name: "payments-api",
    url: "https://github.com/acme-security/payments-api",
    default_branch: "main",
  },
  pull_request: {
    number: 42,
    title: "Add admin lookup helpers",
    description:
      "Refactor login and build a dynamic user lookup. Contact alice@example.com for reviews.",
    author: "dev@example.com",
    base_sha: "3f1c2aa",
    head_sha: "9b7d11e",
    source_branch: "feature/auth-helper",
    target_branch: "main",
  },
  diff: sampleDiff,
  changed_files: [
    {
      path: "app/auth.py",
      status: "modified",
      additions: 11,
      deletions: 1,
      language: "python",
    },
    {
      path: "requirements.txt",
      status: "modified",
      additions: 1,
      deletions: 0,
      language: "text",
    },
  ],
  dependency_changes: [
    {
      ecosystem: "pypi",
      name: "requests",
      from_version: "2.18.4",
      to_version: "2.19.1",
      change_type: "updated",
      manifest: "requirements.txt",
    },
  ],
  policy_profile: "default",
  options: {
    thinking: "enabled",
    reasoning_effort: "high",
    include_patches: true,
    min_severity: "info",
    max_findings: 20,
    zdr: false,
  },
};

export const sampleTriage: TriageRequest = {
  repository: {
    provider: "github",
    owner: "acme-security",
    name: "payments-api",
    default_branch: "main",
  },
  revision: "9b7d11e",
  finding: {
    scanner: "semgrep",
    rule_id: "python.lang.security.audit.subprocess-shell-true",
    title: "subprocess call with shell=True",
    message: "User-controlled username is concatenated into a shell command.",
    severity: "high",
    file: "app/auth.py",
    start_line: 9,
    end_line: 9,
    snippet: 'result = subprocess.run("id " + username, shell=True, capture_output=True)',
    cwe: "CWE-78",
    properties: { confidence: "HIGH", scanner_version: "1.95.0" },
  },
  code_context: [
    {
      file: "app/auth.py",
      start_line: 8,
      language: "python",
      content:
        'def login(username: str):\n    result = subprocess.run("id " + username, shell=True, capture_output=True)\n    return result.returncode == 0',
    },
  ],
  policy_profile: "default",
  options: {
    thinking: "disabled",
    reasoning_effort: "low",
    include_patch: true,
    zdr: false,
  },
};

export const sampleAlerts: AlertsRequest = {
  alerts: [
    {
      id: "alert-1001",
      timestamp: "2026-12-08T01:55:00Z",
      source: "edr",
      product: "endpoint-sensor",
      rule_name: "Suspicious PowerShell",
      severity: "high",
      message: "Encoded PowerShell launched by winword.exe",
      host: "fin-01",
      user: "alice@example.com",
      source_ip: "10.0.0.12",
      process: "powershell.exe -enc SQBFAFgA",
      domain: "cdn-sync.example",
      raw: {
        parent_process: "winword.exe",
        command_line: "powershell.exe -nop -w hidden -enc SQBFAFgA",
      },
    },
    {
      id: "alert-1002",
      timestamp: "2026-12-08T01:57:00Z",
      source: "siem",
      product: "network-detections",
      rule_name: "Periodic outbound beacon",
      severity: "high",
      message: "Repeated HTTPS beacon to a newly observed domain",
      host: "fin-01",
      source_ip: "10.0.0.12",
      destination_ip: "203.0.113.7",
      domain: "cdn-sync.example",
    },
    {
      id: "alert-1003",
      timestamp: "2026-12-08T02:05:00Z",
      source: "identity",
      product: "idp",
      rule_name: "MFA fatigue",
      severity: "medium",
      message: "Five MFA prompts were sent to alice@example.com in three minutes",
      user: "alice@example.com",
    },
  ],
  window_start: "2026-12-08T01:50:00Z",
  window_end: "2026-12-08T02:10:00Z",
  environment: "production",
  context: {
    critical_assets: ["fin-01"],
    known_internal_cidrs: ["10.0.0.0/8"],
  },
  policy_profile: "default",
  options: {
    thinking: "enabled",
    reasoning_effort: "high",
    zdr: false,
    max_alerts: 100,
    include_raw: true,
  },
};

export const sampleAlertsJson = JSON.stringify(sampleAlerts.alerts, null, 2);
