# Architecture and production design

## 1. Design goals and invariants

The service is an analysis layer, not a replacement for GitHub/GitLab, scanners, or the SIEM. It receives already-produced artifacts, adds context and model reasoning, and returns machine-readable decisions and remediation.

Invariants:

1. **Official upstream only.** All model traffic goes to `https://api.deepseek.com` with model `deepseek-flash`.
2. **Sanitize before inference.** Secrets and regulated fields never leave the trust boundary in cleartext.
3. **The model proposes; deterministic code decides.** Merge gates, priority, risk scores, rate limits, and tenant policy are calculated locally.
4. **Strict contracts.** Every endpoint has a Pydantic request/response model and an exported JSON Schema.
5. **Tenant isolation at every layer.** API key, rate bucket, policy set, audit query, and KV-cache `user_id` are tenant-scoped.
6. **No payloads in audit.** Audit records are metadata-only so they remain safe under ZDR.
7. **Fail closed on policy, fail visibly on upstream.** Unknown policy profiles are 422; missing live key is a startup error; malformed model JSON is a bounded repair followed by 502.

## 2. Component view

```mermaid
flowchart LR
    CI[GitHub / GitLab / CI] -->|unified diff| API
    SC[Scanner / SARIF] -->|findings| API
    SIEM[SIEM / EDR / SOAR] -->|alert batch| API
    JIRA[Ticketing] <-->|findings / status| API

    subgraph API["FastAPI edge"]
      AUTH[API key auth\nrate limit]
      VAL[Pydantic validation]
      SLICE[Diff / SARIF / alert\ncontext slicer]
      SAN[Reversible sanitizer]
      PROMPT[Static prompt + var payload]
      GATE[Policy / risk engine]
      USAGE[Usage + cost meter]
      AUDIT[Metadata audit]
    end

    PROMPT -->|OpenAI-compatible HTTPS| DS[(DeepSeek API\ndeepseek-flash)]
    DS -->|JSON object| VALID[Schema validation\n+ repair retry]
    VALID --> GATE
    GATE --> RESP[Structured response]
    GATE --> AUDIT
    USAGE --> RESP
    AUTH --> VAL
    VAL --> SLICE
    SLICE --> SAN
    SAN --> PROMPT
    RESP --> CI
    RESP --> SC
    RESP --> SIEM
    RESP --> JIRA
```

### Request lifecycle

1. **Edge**: request ID, CORS, rate-limit headers, API-key auth.
2. **Validation**: Pydantic request model, max diff/alerts, policy profile lookup.
3. **Slicing**: parse unified diff / SARIF / alert batch; select security-relevant files, hunks, and caller-supplied context.
4. **Sanitization**: replace sensitive values with stable placeholders; capture counts, never values, for audit.
5. **Prompt assembly**: static system prefix first; tenant policy and data payload after.
6. **Inference**: official DeepSeek API in JSON mode, with thinking mode/effort resolved from task defaults + request override.
7. **Validation**: strict Pydantic model; one schema-repair turn on error.
8. **Normalization**: resolve file paths, verify line ranges, drop hallucinations, dedupe, compute fingerprint IDs.
9. **Decision**: apply tenant policy and deterministic risk/priority formulas; calculate usage/cost.
10. **Restore**: rehydrate placeholders in the tenant response.
11. **Audit**: metadata-only event; return response + usage headers.

## 3. Technology stack

| Layer | Choice | Why |
|---|---|---|
| HTTP | FastAPI + Uvicorn | Async, OpenAPI, Pydantic-native |
| Contracts | Pydantic v2 | Strict validation, JSON Schema export, fast Rust core |
| Upstream SDK | `openai` AsyncOpenAI pointed at DeepSeek | Official OpenAI-compatible contract, typed async client |
| Config | pydantic-settings | Environment + `.env`, validation of endpoint/model |
| Logging | stdlib logging + JSON formatter | No extra dependency; structured, no payload logging |
| Tests | pytest + FastAPI TestClient | Hermetic fake LLM; no network |
| Lint | Ruff | Fast import/order/quality checks |
| Console | React 19 + TypeScript + Vite | Typed API client, minimal dark workbenches, bring-your-own-key flow |
| UI styling | Custom CSS design system | Calm, flat dark interface without a heavy UI framework |
| Console icons | Lucide React | Consistent, tree-shakeable icon set |
| Production DB | PostgreSQL 16 + SQLAlchemy 2 async + Alembic | Tenants, keyed hashes, policies, usage ledger, audit, jobs |
| Production cache/limits | Redis 7 + Lua token bucket | Cross-replica rate limits and idempotency |
| Async work | Arq (or Celery) workers | Large SARIF batches, webhook fan-out, retries |
| Object storage | S3-compatible, optional | Opt-in artifact retention for non-ZDR tenants |
| Observability | OpenTelemetry + Prometheus | Trace upstream calls, token/cost metrics, queue depth |

The MVP intentionally uses in-memory adapters for tenant bootstrap, rate limits, and audit so it starts with one command. Interfaces are small enough to replace with PostgreSQL/Redis without changing endpoint code.

## 4. Folder structure

```text
src/aegon/
├── main.py                       # create_app, lifespan, router/middleware wiring
├── api/
│   ├── deps.py                   # auth + rate limit dependency
│   ├── errors.py                 # error envelope handlers
│   ├── headers.py                # usage response headers
│   ├── health.py                 # /healthz, /readyz
│   └── v1/
│       ├── router.py
│       ├── pr_review.py
│       ├── triage.py             # finding + SARIF
│       ├── alerts.py
│       └── audit.py
├── core/
│   ├── config.py                 # Settings, endpoint/model pinning
│   ├── tenants.py                # Tenant, key hashes, policy profiles
│   ├── rate_limit.py             # sliding window (Redis target)
│   ├── audit.py                  # metadata-only ring buffer (Postgres target)
│   ├── errors.py                 # typed API errors
│   ├── logging.py                # JSON logs
│   └── middleware.py             # request IDs, headers, access logs
├── domain/
│   ├── enums.py                  # severity, categories, verdict, priority
│   └── policy.py                 # tenant gate rules
├── prompts/
│   ├── pr_review.py              # static system prompt + user builder
│   ├── triage.py
│   └── alerts.py
├── schemas/
│   ├── common.py                 # usage, findings, redactions, runtime
│   ├── pr_review.py
│   ├── triage.py
│   ├── alerts.py
│   ├── account.py                # /v1/me
│   └── llm_outputs.py            # strict internal model contracts
└── services/
    ├── deepseek.py               # official API client
    ├── llm.py                    # protocol + request/response dataclasses
    ├── mock_llm.py               # deterministic offline provider
    ├── analysis.py               # JSON parse + validate + repair loop
    ├── diff.py                   # parser, prioritizer, slicer, line ranges
    ├── sanitizer.py              # PII/secret redaction + restoration
    ├── pr_review.py              # review orchestration
    ├── triage.py                 # finding + SARIF orchestration
    ├── alerts.py                 # correlation orchestration
    └── billing.py                # peak/off-peak usage and cost estimate
```

Front end:

```text
web/
├── src/
│   ├── api/                      # typed fetch client + response contracts
│   ├── components/               # shell, findings, diff viewer, key modal
│   ├── pages/                    # Home, Review, Triage, Alerts, History
│   ├── state/                    # connection, tenant, toasts, local history
│   ├── lib/                      # samples, formatting, local settings
│   └── styles.css                # AEGON design system
├── public/favicon.svg
├── vite.config.ts                # /v1 proxy for local development
└── dist/                         # built console, served by FastAPI at /app
```

Production additions:

```text
├── persistence/
│   ├── models.py                 # SQLAlchemy models
│   ├── repositories.py           # tenant/policy/usage/audit CRUD
│   └── migrations/               # Alembic
├── workers/
│   ├── sarif_jobs.py
│   ├── webhook_jobs.py
│   └── outbound_webhooks.py
├── integrations/
│   ├── github.py
│   ├── gitlab.py
│   ├── jira.py
│   └── siem.py
└── observability/
    ├── tracing.py
    └── metrics.py
```

## 5. Context slicing strategy

Latency and cost are controlled before the prompt is built.

### Unified diff

- Parse Git unified diffs, including file adds/deletes/renames, binary files, and hunks.
- Number both old and new sides. The model must cite the **new-side** line; deleted-only hunks fall back to the old range.
- Rank files by security relevance: auth/security/crypto, middleware/routes/handlers, dependency manifests, config/IaC, migrations, tests, docs.
- Rank hunks by changed-line count and security keywords (`auth`, `token`, `sql`, `exec`, `upload`, `crypto`, etc.).
- Enforce `MAX_FILES_PER_REVIEW`, `MAX_FILE_CHARS`, and `MAX_DIFF_CHARS`. Omitted files are listed in the prompt and flagged in `stats.diff_truncated`.
- Validate every model finding against analyzed paths and hunk line ranges. Unknown paths are dropped; off-hunk lines are marked `verified_against_diff=false` rather than silently trusted.

### SARIF

- Read `runs[].tool.driver`, rule metadata (`shortDescription`, `helpUri`, tags), results, locations, regions, snippets, and up to three code flows.
- Map `security-severity` (0–10) to severity when present; otherwise map SARIF `level`.
- Normalize CWE tags (`external/cwe/cwe-78` → `CWE-78`).
- Triage at most `options.max_results` (default 25, cap 100), sequentially to stay within upstream concurrency and produce a stable audit trail.

### Alerts

- Normalize timestamps to UTC.
- Bound batch size by count and serialized characters; trim raw vendor payloads above 4 KB.
- Preserve placeholders consistently across alerts so the model can correlate on masked IPs/emails.
- Reject model references to alert IDs not in the batch; fall back to a single all-signal cluster if no valid cluster is returned.

## 6. Multi-tenancy and governance

### Authentication

- `X-API-Key` or `Authorization: Bearer`.
- The request is hashed with SHA-256 and compared in constant time against all tenant hashes.
- Production stores `HMAC-SHA256(pepper, api_key)` in PostgreSQL, with prefix (first 8 chars) for lookup; the pepper lives in a KMS/secret manager.
- Tenant keys can be rotated with an `expires_at`, `revoked_at`, and scopes (`review`, `triage`, `alerts`, `audit`).
- **Upstream key separation:** tenant authentication is separate from the optional DeepSeek key. A browser sends `X-DeepSeek-API-Key`; the API builds a short-lived DeepSeek client for that request. The key is validated with the Models endpoint before the console saves it, never persisted, and never logged. Without it, the server's `DEEPSEEK_API_KEY` (or the mock provider) is used.

### Policy profiles

`PolicyProfile` is server-side:

```json
{
  "name": "strict",
  "block_on": ["critical", "high"],
  "warn_on": ["medium", "low"],
  "ignored_categories": [],
  "min_confidence": 0.35,
  "max_findings": 50,
  "require_patch_for_block": false
}
```

Built-ins: `default`, `strict`, `fast`. Tenants can define and select profiles. A request may select a profile but cannot inline arbitrary thresholds unless the tenant explicitly allows overrides. The model never decides the merge gate.

### Audit and approvals

Audit events include request ID, tenant, endpoint, status, verdict, finding counts, redaction count, token/cache usage, cost, ZDR flag, mode, and latency. They exclude prompts, code, alert text, and evidence. Approval events (for example a human overriding a block) can be appended to the same tenant-scoped ledger with `actor`, `action`, `reason`, and `previous_verdict`.

### Zero Data Retention

`zdr=true` (or tenant default) means:

- no request/response payload persistence;
- metadata-only audit;
- per-request DeepSeek `user_id` suffix to reduce cross-request cache reuse;
- no evidence in logs;
- optional client-side retention of only the response, not the request.

It does **not** override the upstream provider’s retention terms. The service documents this explicitly rather than claiming end-to-end ZDR.

## 7. Metering and billing

Every response includes:

```json
{
  "usage": {
    "prompt_tokens": 1200,
    "completion_tokens": 350,
    "total_tokens": 1550,
    "cache_hit_tokens": 800,
    "cache_miss_tokens": 400,
    "credits": 1.55,
    "upstream_cost_usd": 0.000993,
    "rate_card": {
      "period": "peak",
      "cache_hit_usd_per_mtok": 0.006,
      "cache_miss_usd_per_mtok": 0.3,
      "output_usd_per_mtok": 1.2
    }
  }
}
```

- `credits` is a neutral internal unit (total tokens / 1,000); the commercial catalog can map credits to plan pricing.
- `upstream_cost_usd` is an estimate from the DeepSeek Flash rate card, not the customer invoice.
- Production writes immutable `usage_events` and a double-entry `credit_ledger` in PostgreSQL. `usage_events.upstream_cost_usd` is reconciled against the DeepSeek balance/invoice periodically.
- Failed schema-repair attempts are included in token usage because the upstream bills them. Truncated calls also carry their usage.
- Rate limits are per tenant/minute and separate from upstream concurrency (2,500 for Flash per DeepSeek account).

## 8. Data model

Target PostgreSQL schema: [`docs/schema.sql`](schema.sql).

Core tables:

| Table | Purpose |
|---|---|
| `tenants` | Tenant identity, plan, ZDR default, status |
| `api_keys` | Hashed keys, prefix, scopes, rotation/revocation |
| `policy_profiles` | Versioned tenant policy JSON |
| `usage_events` | One row per upstream call/analysis, token/cache/cost |
| `credit_ledger` | Append-only debit/credit entries |
| `audit_events` | Metadata-only verdict/approval/audit trail |
| `analysis_jobs` | Async SARIF/webhook jobs and status |
| `idempotency_keys` | Replay protection for POSTs |
| `webhook_endpoints` | Outbound integration URLs + HMAC secrets |

Use PostgreSQL row-level security for tenant-scoped tables, or enforce `tenant_id` in every repository query and test it. Audit and usage tables should be append-only (revoke UPDATE/DELETE from the application role).

## 9. Integrations

### CI/CD

```yaml
# GitHub Actions / GitLab CI (conceptual)
- run: |
    curl --fail --retry 3 \
      -H "X-API-Key: $SECURITY_ENGINE_KEY" \
      -H "Content-Type: application/json" \
      -d @pr-payload.json \
      https://security-api.example.com/v1/pr-review
```

The payload can be built from `git diff base...head`, PR metadata, and scanner/Dependabot/Renovate dependency updates. A `block` verdict exits non-zero in the CI job; `warn` can be non-blocking.

### Git platform webhooks

A thin adapter receives GitHub/GitLab webhooks, verifies the HMAC signature, checks the delivery ID for idempotency, fetches the diff, maps it to `PRReviewRequest`, and enqueues analysis. The adapter runs in `workers/webhook_jobs.py` in the production layout. Do not fetch arbitrary URLs from request data (SSRF); only allow the configured Git provider API.

### Ticketing

Jira/ServiceNow integration creates or updates an issue from a finding, using the stable `finding.id` fingerprint as the external key. Priority mapping is tenant-configurable. Status changes can be pushed back as audit/approval events.

### SOC / SOAR

SIEM/EDR sends a bounded alert batch; the response is an incident with timeline, indicators, and containment actions. For SOAR playbooks, return `incident_id` and stable cluster IDs. Outbound webhooks are signed with HMAC-SHA256 and retried with exponential backoff.

## 10. Deployment topology

```text
                    ┌────────────────────┐
Internet/CI/SIEM ──▶│  Load balancer/TLS │
                    └─────────┬──────────┘
                              │
                 ┌────────────▼────────────┐
                 │  API replicas (stateless)│
                 └───┬───────────┬─────────┘
                     │           │
             ┌───────▼───┐  ┌────▼─────┐
             │ PostgreSQL│  │  Redis   │
             │  primary  │  │ limits   │
             │  + read   │  │ idempot. │
             └───────────┘  └────┬─────┘
                                │
                       ┌────────▼─────────┐
                       │ Async workers    │
                       │ SARIF/webhooks   │
                       └────────┬─────────┘
                                │
                       ┌────────▼─────────┐
                       │ Official DeepSeek│
                       │ api.deepseek.com │
                       └──────────────────┘
```

- API pods are stateless; only Redis/Postgres hold shared state.
- The React console is built to `web/dist` and served by FastAPI at `/app`; `/` redirects there. In local development Vite runs on `5173` and proxies `/v1`, `/healthz`, and `/readyz` to the API.
- The console persists a user's DeepSeek key in browser local storage only. It sends `X-DeepSeek-API-Key` on each analysis; the API creates a short-lived client per request and closes it afterwards. The server-side env key remains a fallback.
- Use a managed secret store for `DEEPSEEK_API_KEY`, database credentials, and the key-hash pepper.
- Set egress allowlist to `api.deepseek.com:443`.
- Use separate DeepSeek projects/keys per environment; never reuse production keys in CI.
- Track upstream concurrency and 429s. Keep per-tenant RPS below account concurrency; queue large batches.
- Add circuit breaking around DeepSeek and a fallback policy: fail closed for blocking review, or return `analysis_unavailable` with a clear retry window. Never silently return “pass” on upstream failure.

## 11. Security threat model

| Threat | Control |
|---|---|
| Prompt injection in diff/comment/alert | Static system rules + explicit “untrusted data” instruction; model cannot change policy; deterministic post-validation |
| Secret leakage to upstream/logs | Pre-inference sanitizer; no payload logs; placeholders restored only in response |
| Tenant data crossing | Tenant-scoped keys, policies, rate buckets, audit queries; hashed `user_id` cache isolation |
| Model hallucinated file/line/alert ID | Path/line validation, unknown alert ID filtering, dedupe, stable fingerprints |
| Denial of wallet | Max diff/alerts/tokens, per-tenant rate limits, schema retry cap, cached static prefixes |
| Malicious output / markdown injection | Output is JSON-only and validated; free text is escaped by clients; patches are advisory |
| Replay / duplicate webhooks | `Idempotency-Key` + Postgres/Redis idempotency store |
| Key theft | Hashed storage, scopes, rotation, revocation, prefix lookup, constant-time compare |
| SSRF | No user-supplied fetch; Git adapter only calls configured provider APIs |
| Audit tampering | Append-only table, separate role, retention policy, optional hash chain |

## 12. Scaling and failure behavior

- **Small/medium PR**: one DeepSeek call, 1–10 s depending on thinking and diff size.
- **Large PR**: context slicing keeps the prompt bounded; `stats.diff_truncated` and omitted files are explicit.
- **Large SARIF**: bounded `max_results` per synchronous request; full batches enqueue a job and return `202` in the production worker path (MVP is synchronous).
- **High volume triage**: thinking disabled, low effort, strict JSON, cacheable prefix; batch endpoint can be added later.
- **Upstream degradation**: return 503/504 with request ID; clients retry with jitter. Idempotency prevents double billing on POST retries.
- **Redis/Postgres outage**: fail readiness, keep API process alive for diagnosis.

## 13. Deliberate MVP shortcuts

| MVP | Production |
|---|---|
| In-memory tenant registry from env | PostgreSQL + KMS-encrypted hashed keys |
| In-memory sliding-window rate limit | Redis Lua token bucket |
| In-memory audit ring buffer | Append-only Postgres audit ledger |
| Synchronous SARIF triage | Queue + worker + webhook callback |
| No persistence of analysis payload | Optional encrypted artifact store; ZDR opt-out |
| No customer-facing billing API | Usage events + credit ledger + invoices |
| Single process | Multiple stateless replicas behind a load balancer |

These shortcuts are isolated behind small APIs so they can be replaced without changing the request/response contracts.
