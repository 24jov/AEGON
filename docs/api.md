# API reference

Base URL for local development: `http://127.0.0.1:8080`

AEGON console: `/app` (when `web/dist` is built) · OpenAPI: `/openapi.json` · Swagger UI: `/docs` · ReDoc: `/redoc`

All analysis endpoints use `POST` with `application/json`. Responses are JSON and `Cache-Control: no-store`.

## Authentication

Send either header:

```http
X-API-Key: sk-...
```

```http
Authorization: Bearer sk-...
```

If both are present, `X-API-Key` wins. Missing/unknown keys return `401` with a `WWW-Authenticate: Bearer` header. Tenant keys are configured in the MVP via `.env`; see `TENANT_API_KEYS_JSON` below.

### Bring your own DeepSeek key

The console's **Add your DeepSeek API key** button stores the user's key in browser local storage and sends it on every request as:

```http
X-DeepSeek-API-Key: sk-...
```

For analysis endpoints and `/v1/me`, this header takes precedence over the server's `DEEPSEEK_API_KEY`. It is used only to construct a per-request DeepSeek client, never persisted, and never logged. The key is validated by `POST /v1/account/deepseek/verify` before the console saves it. When the header is absent, the server default provider (live or mock) is used.

### Tenant bootstrap JSON

`TENANT_API_KEYS_JSON` is an optional JSON array. The environment-backed `DEV_API_KEY` tenant is always present first.

```json
[
  {
    "tenant_id": "tenant_gov_001",
    "name": "Ministry Platform",
    "api_key": "sk-live-gov-...",
    "plan": "government",
    "rate_limit_rpm": 600,
    "allowed_models": ["deepseek-flash"],
    "zdr_default": true,
    "default_policy": "strict",
    "policies": {
      "strict": {
        "name": "strict",
        "block_on": ["critical", "high"],
        "warn_on": ["medium", "low"],
        "ignored_categories": [],
        "min_confidence": 0.35,
        "max_findings": 50,
        "require_patch_for_block": false
      }
    }
  }
]
```

`tenant_id` must match `^[a-zA-Z0-9_-]+$`, be 3–64 characters, and be unique.

## Common headers

| Header | Direction | Meaning |
|---|---|---|
| `X-API-Key` | request | Tenant API key |
| `Authorization` | request | Bearer token alternative |
| `X-DeepSeek-API-Key` | request | Optional per-request DeepSeek key (overrides server key) |
| `X-Request-ID` | both | Client trace ID; echoed or generated |
| `X-RateLimit-Limit` | response | Requests per 60 s for the tenant |
| `X-RateLimit-Remaining` | response | Remaining requests in current window |
| `X-RateLimit-Reset` | response | Unix timestamp when the window resets |
| `Retry-After` | 429 response | Seconds to wait |
| `X-DeepSeek-Model` | response | Always `deepseek-flash` |
| `X-LLM-Mode` | response | `live` or `mock` |
| `X-Prompt-Tokens` | response | Upstream prompt tokens |
| `X-Completion-Tokens` | response | Upstream completion tokens |
| `X-Total-Tokens` | response | Total upstream tokens |
| `X-Cache-Hit-Tokens` | response | DeepSeek prompt-cache hits |
| `X-Upstream-Cost-USD` | response | Estimated upstream cost |
| `X-Review-Verdict` | PR response | `pass`, `warn`, `block` |
| `X-Findings` | PR response | Number of returned findings |
| `X-Triage-Outcome` | triage response | `true_positive`, `false_positive`, `needs_investigation` |
| `X-Priority` | triage response | `P0`–`P4` |
| `X-Triaged-Results` | SARIF response | Number triaged |
| `X-Signal-Count` | alert response | Input signals |
| `X-Incident-Severity` | alert response | Assessed severity |

## Error envelope

All non-2xx errors use the same shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "The request body or parameters failed validation.",
    "request_id": "6f7a...",
    "details": {
      "errors": [
        {"path": "body.diff", "type": "string_too_short", "message": "String should have at least 1 character"}
      ]
    }
  }
}
```

Validation errors intentionally do not echo the request body, which may contain code or secrets.

| HTTP | Code | Meaning |
|---:|---|---|
| 401 | `unauthorized` | Missing/unknown key |
| 422 | `validation_error` | Pydantic/body validation |
| 422 | `invalid_diff` / `empty_diff` | Unified diff could not be parsed or has no textual hunks |
| 422 | `invalid_policy_profile` | Requested tenant policy does not exist |
| 422 | `empty_sarif` | No triageable SARIF results |
| 429 | `rate_limit_exceeded` | Tenant rate limit |
| 502 | `deepseek_schema_invalid` | Two JSON/schema attempts failed |
| 502 | `deepseek_unavailable` | Unexpected upstream status |
| 502 | `deepseek_content_filtered` | Upstream content filter removed response |
| 503 | `deepseek_rate_limited` | Upstream account concurrency/rate limit |
| 503 | `deepseek_auth_failed` | Upstream key rejected |
| 503 | `deepseek_connection_error` | Network/DNS failure |
| 504 | `deepseek_timeout` | Upstream timeout |
| 500 | `internal_error` | Unexpected server error |

## `POST /v1/pr-review`

Analyze a unified diff before merge and return findings + optional patches.

**Request** — [`schemas/pr-review.request.json`](../schemas/pr-review.request.json)

| Field | Type | Required | Notes |
|---|---|---|---|
| `repository` | object | yes | `provider`, `owner`, `name`, optional `url`, `default_branch` |
| `pull_request` | object | yes | `title`, optional number/description/author/SHAs/branches |
| `diff` | string | yes | Git unified diff, 1–2,000,000 chars |
| `changed_files` | array | no | Provider metadata; parsed diff is authoritative |
| `dependency_changes` | array | no | Dependabot/Renovate/scanner metadata: ecosystem, name, versions, advisory IDs |
| `context_snippets` | array | no | Up to 20 caller-supplied line-numbered snippets (e.g. changed function body) |
| `policy_profile` | string | no | Defaults to tenant default; built-ins `default`, `strict`, `fast` |
| `options.thinking` | enum | no | `auto`, `enabled`, `disabled`; PR default `enabled` |
| `options.reasoning_effort` | enum | no | `low`, `high`, `max`; PR default `high` |
| `options.include_patches` | boolean | no | Default `true` |
| `options.min_severity` | enum | no | `info` default |
| `options.focus_categories` | array | no | If non-empty, only these categories are returned |
| `options.max_findings` | integer | no | 1–200; capped by policy |
| `options.zdr` | boolean | no | `null` = tenant default; tenant ZDR cannot be disabled |

The diff must include at least one `@@` hunk. The parser supports adds, deletes, renames, binary files, and quoted paths.

**Response** — [`schemas/pr-review.response.json`](../schemas/pr-review.response.json)

| Field | Notes |
|---|---|
| `request_id` | Trace ID |
| `tenant` | `tenant_id`, `plan` |
| `verdict` | Deterministic: `pass`, `warn`, `block` |
| `risk_score` | 0–100 |
| `summary` | Model summary, placeholders restored |
| `findings[]` | `id`, category, severity, confidence, title, description, impact, evidence, location, remediation, references, tags |
| `counts` | Severity histogram |
| `blocking_finding_ids` | Findings that triggered `block` |
| `policy` | Effective policy |
| `stats` | Files changed/analyzed/omitted, hunks, diff chars, truncation, suppressed findings |
| `data_handling` | ZDR, sanitization, cache isolation, redaction counts |
| `usage` | Tokens, cache, credits, upstream cost, rate card |
| `runtime` | Model/base URL/mode/thinking/latency/prompt version |
| `review_notes` | Model caveats + deterministic truncation/filter notes |
| `created_at` | UTC |

### Merge policy

Built-in default:

- block `critical`
- warn `high`, `medium`
- suppress findings below `0.45` confidence
- max 50 findings
- `require_patch_for_block=false`

The model never returns the verdict. The server applies the tenant policy to each normalized finding. If a tenant sets `require_patch_for_block=true`, a blocking severity without a valid patch is downgraded to `warn`.

### Finding IDs

`fnd_<16 hex>` is a stable fingerprint over file, line, category, normalized title, and evidence. Re-running the same analysis yields the same ID, which lets ticketing integrations deduplicate.

## `POST /v1/triage/finding`

**Request** — [`schemas/triage-finding.request.json`](../schemas/triage-finding.request.json)

| Field | Notes |
|---|---|
| `finding` | Scanner, rule ID, title, message, severity, file, start/end line, optional snippet/CWE/CVE/code flow/properties |
| `repository`, `revision` | Optional context |
| `code_context` | Up to 20 line-numbered snippets; unique file paths |
| `policy_profile` | Tenant policy selection |
| `options.thinking` | `auto`, `enabled`, `disabled`; triage default `disabled` |
| `options.reasoning_effort` | `low`, `high`, `max`; triage default `low` |
| `options.include_patch` | Default `true` |
| `options.zdr` | Tenant default if null |

**Response** — [`schemas/triage-finding.response.json`](../schemas/triage-finding.response.json)

| Field | Notes |
|---|---|
| `finding_id` | `tri_<16 hex>` stable fingerprint |
| `assessment.outcome` | `true_positive`, `false_positive`, `needs_investigation` |
| `assessment.confidence` | 0–1 |
| `assessment.severity` | Model-assessed severity |
| `assessment.priority` | Deterministic `P0`–`P4` |
| `assessment.risk_score` | 0–100 |
| `assessment.exploitability` | Score 0–10, reachability, attack vector, privileges, user interaction, factors |
| `assessment.business_impact` | Score 0–10, data sensitivity, blast radius, rationale |
| `evidence` | Short quotes |
| `remediation` | Summary, steps, verification, optional unified diff |
| `investigation_steps`, `references`, `triage_notes` | Analyst next steps and caveats |
| `policy`, `data_handling`, `usage`, `runtime` | Governance/metering |

Risk and priority:

```text
risk = round(exploitability.score * 6 + business_impact.score * 4)
if outcome == false_positive: risk = 0
P0 >= 85, P1 >= 70, P2 >= 50, P3 >= 30, else P4
false_positive => P4
```

If a `true_positive` has confidence below the tenant `min_confidence`, it is downgraded to `needs_investigation`.

## `POST /v1/triage/sarif`

**Request** — [`schemas/triage-sarif.request.json`](../schemas/triage-sarif.request.json)

| Field | Notes |
|---|---|
| `sarif` | SARIF 2.1.0 object with `runs` |
| `repository`, `revision` | Optional context |
| `code_context` | Shared code snippets, matched by normalized file path |
| `policy_profile` | Tenant policy |
| `options` | Triage options + `max_results` (1–100, default 25) |

Results are extracted from `runs[].results[]`. The first location supplies file/line/snippet; rule metadata supplies title, help URI, tags, CWE, and `security-severity` when present. Results without a file location are skipped.

**Response** — [`schemas/triage-sarif.response.json`](../schemas/triage-sarif.response.json)

`total_results`, `triaged_results`, `skipped_results`, `items[]` (each with an item request ID), aggregate `data_handling`, `usage`, and `runtime`.

Sequential triage keeps the upstream concurrency bounded. Large documents should be enqueued in production (see architecture).

## `POST /v1/alerts/correlate`

**Request** — [`schemas/alerts-correlate.request.json`](../schemas/alerts-correlate.request.json)

| Field | Notes |
|---|---|
| `alerts` | 1–500 alerts, unique `id`s |
| `alerts[].timestamp` | ISO-8601; naive values are treated as UTC |
| `alerts[].source` | EDR/SIEM/cloud/identity source |
| `alerts[].rule_name`, `severity`, `message` | Required signal text/severity |
| `alerts[].host`, `user`, `source_ip`, `destination_ip`, `process`, `file_hash`, `url`, `domain` | Optional correlation entities |
| `alerts[].labels`, `raw` | Vendor-specific metadata; raw is trimmed above 4 KB |
| `window_start/end`, `environment`, `context` | Optional batch context; oversized context is truncated |
| `policy_profile` | Tenant policy selection |
| `options.thinking` | Correlation default `enabled` |
| `options.reasoning_effort` | Correlation default `high` |
| `options.max_alerts` | 1–500, default 200 |
| `options.include_raw` | Include vendor `raw` in prompt (still sanitized) |
| `options.zdr` | Tenant default if null |

**Response** — [`schemas/alerts-correlate.response.json`](../schemas/alerts-correlate.response.json)

`incident_id`, `assessment` (title, summary, severity, confidence, risk score, attack stage), `signal_count`, effective `window_start/end`, `clusters[]`, `timeline[]`, `indicators[]`, `impacted_assets[]`, `mitre_techniques[]`, `containment_actions[]`, `investigation_steps`, `false_positive_likelihood`, `analyst_notes`, `data_handling`, `usage`, `runtime`.

- Model cluster IDs are assigned locally (`clu_<8 hex>`) from label + sorted alert IDs.
- Timeline entries with no valid input alert ID are removed; timeline is sorted by timestamp.
- Unknown cluster alert IDs are filtered. If no valid cluster remains, the service creates an all-signal fallback cluster.
- Indicators are deduplicated by `(type, value, role)`.

Risk:

```text
risk = round(severity_weight * (0.55 + 0.45 * confidence) * (1 - 0.35 * false_positive_likelihood)
             + min(8, 2 * (clusters - 1)))
```

Severity weights: critical 95, high 75, medium 50, low 25, info 8.

## `GET /v1/me`

Returns the authenticated tenant and runtime metadata for the console connection panel.

```json
{
  "tenant": {"tenant_id": "tenant_local", "plan": "developer"},
  "provider": "deepseek",
  "model": "deepseek-flash",
  "mode": "mock",
  "base_url": "https://api.deepseek.com",
  "zdr_default": false,
  "rate_limit_rpm": 60,
  "policy_profiles": ["default", "fast", "strict"]
}
```

## `POST /v1/account/deepseek/verify`

Validates a browser-supplied DeepSeek key against the official API using the lightweight Models endpoint. It spends no inference tokens and returns:

```json
{"valid": true, "model": "deepseek-flash"}
```

Headers required: the tenant's normal authentication plus `X-DeepSeek-API-Key`. A missing key returns `422 missing_deepseek_key`; an invalid key returns `503 deepseek_auth_failed`; a malformed key returns `422 invalid_deepseek_key`.

## `GET /v1/audit/events`

Tenant-scoped, metadata-only audit events, newest first.

| Query | Notes |
|---|---|
| `limit` | 1–200, default 50 |

Response:

```json
{
  "events": [
    {
      "request_id": "6f7a...",
      "timestamp": "2026-12-08T02:08:27Z",
      "tenant_id": "tenant_local",
      "plan": "developer",
      "endpoint": "/v1/pr-review",
      "status": "completed",
      "verdict": "warn",
      "findings_total": 1,
      "findings_blocking": 0,
      "redactions_total": 4,
      "prompt_tokens": 1200,
      "completion_tokens": 350,
      "cache_hit_tokens": 800,
      "upstream_cost_usd": 0.000993,
      "zdr": false,
      "llm_mode": "live",
      "latency_ms": 4200
    }
  ],
  "count": 1
}
```

No prompts, code, alerts, evidence, or secrets are stored in this event.

## Health

- `GET /healthz` — process liveness; no auth.
- `GET /readyz` — provider initialized, live key present if required. Returns `503` with `problems[]` when not ready.

## Limits and budgets

| Setting | Default | Effect |
|---|---:|---|
| `MAX_DIFF_CHARS` | 120,000 | Diff text sent to model |
| `MAX_FILES_PER_REVIEW` | 60 | Changed files analyzed |
| `MAX_FILE_CHARS` | 30,000 | Per-file context cap |
| `MAX_CONTEXT_CHARS` | 16,000 | Caller context snippets |
| `MAX_ALERT_CHARS` | 160,000 | Serialized alert batch cap |
| `MAX_FINDINGS` | 50 | Post-filter findings cap |
| `LLM_MAX_TOKENS` | 8,000 | Initial completion budget |
| `LLM_SCHEMA_RETRIES` | 1 | Repair attempt count |
| `DEFAULT_RATE_LIMIT_RPM` | 60 | Per-tenant rate limit |

Violations are reflected in `stats`/`analyst_notes`; they are not silent.
