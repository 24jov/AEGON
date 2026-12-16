# AEGON Security Engine

**Repository:** <https://github.com/24jov/AEGON>

A multi-tenant security analysis API for enterprise and government engineering/SOC teams. It sits between existing scanners, source control, and SIEM/SOAR systems and adds a model-backed decision layer:

1. **Pre-merge code guardrail** — review a unified diff, report security regressions, and suggest patches.
2. **Vulnerability triage** — turn scanner noise into true/false-positive decisions, exploitability, business impact, priority, and remediation.
3. **Alert correlation** — group SIEM/EDR/cloud/identity signals into an incident narrative, timeline, indicators, and containment plan.

The LLM backend is the **official DeepSeek API** at `https://api.deepseek.com`, model `deepseek-flash` (served by **DeepSeek-V4.1-Flash-1017**). This project does not use the Void API.

For the full product narrative — what it does, every feature, use cases, personas, limitations, and roadmap — read [PRODUCT.md](PRODUCT.md). For a new session, start with [HANDOVER.md](HANDOVER.md).

## What is in this starter

- A runnable FastAPI service with three analysis endpoints plus SARIF ingestion and tenant audit metadata.
- Strict request/response contracts in Pydantic and exported JSON Schema.
- Pre-inference PII/secret sanitization with stable, reversible placeholders.
- Diff parsing, security-aware context slicing, dependency-change context, and token budgets.
- DeepSeek JSON Output + Pydantic validation + one repair retry.
- Configurable thinking mode / reasoning effort.
- Tenant API keys, per-tenant policies, rate limits, audit metadata, token metering, and estimated upstream cost.
- An offline deterministic provider so the service starts and the endpoints work without an API key.
- A polished React/TypeScript command center in [`web/`](web/), served by FastAPI at `/app`.
- 44 tests covering auth, rate limiting, sanitization, diff parsing, schema repair, all endpoints, tenancy/ZDR, lifespan, per-request DeepSeek keys, and the DeepSeek request shape.

## Quickstart

Requires Python 3.12 or newer. Node.js 20+ is required only for the console build and Vite dev server.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

Copy-Item .env.example .env
# Edit .env and set DEEPSEEK_API_KEY, or leave it blank for offline mock mode.

python -m uvicorn aegon.main:app --reload --host 127.0.0.1 --port 8080
```

On macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env
python -m uvicorn aegon.main:app --reload --host 127.0.0.1 --port 8080
```

Open <http://127.0.0.1:8080/app> for the AEGON console, or <http://127.0.0.1:8080/docs> for Swagger UI. If `/app` is not present yet, build the console once:

```powershell
cd web
npm install
npm run build
cd ..
```

Convenience wrappers are included: `.\scripts\run_local.cmd` (Windows), `.\scripts\run_local.ps1` (PowerShell), and `bash scripts/run_local.sh` (macOS/Linux). They set `PYTHONPATH=src` so the checkout runs without an editable install.

### Front end

The console lives in [`web/`](web/) and is built with React 19, TypeScript, Vite, and a custom design system. It includes:

- **Home** — a minimal landing page with three clear entry points and recent runs.
- **Review** — diff workbench with a clean verdict, findings, evidence, fixes, and optional raw JSON.
- **Triage** — scanner-finding form, code context, priority, exploitability and impact, remediation, and next checks.
- **Alerts** — alert-batch JSON editor, groups, timeline, indicators, actions, and investigation steps.
- **History** — metadata-only ledger with filters and CSV export.
- **Add your DeepSeek API key** — a persistent header button opens a one-field modal. The key is stored in the browser, verified against DeepSeek, and sent per request. The API key is never persisted server-side.
- Clean dark palette, flat surfaces, responsive top navigation, local run history, and no command-palette or dashboard clutter.

If `web/dist` exists, FastAPI serves the production console at `/app` and `/` redirects there. To run the front end with hot reload against the API:

```powershell
cd web
npm install
npm run dev
```

Open <http://127.0.0.1:5173/app> — Vite proxies `/v1`, `/healthz`, and `/readyz` to `127.0.0.1:8080`.

To build the production console:

```powershell
cd web
npm run build
```

The API registers the static console at startup. Restart the API after the first build; subsequent builds are picked up from disk without changing the route.

### Offline mock mode

`LLM_MODE=auto` uses DeepSeek when `DEEPSEEK_API_KEY` is present and falls back to a deterministic mock otherwise. You can also click **Add your DeepSeek API key** in the console; that key is sent per request as `X-DeepSeek-API-Key`, takes precedence for that request, and enables live analyses without restarting the server. Every response exposes:

```json
{"runtime": {"mode": "mock", ...}, "usage": {"total_tokens": 0, ...}}
```

`X-LLM-Mode: mock` is also returned. Set `LLM_MODE=live` in staging/production so a missing key fails at startup instead of silently mocking.

### First request

```powershell
curl.exe -X POST "http://127.0.0.1:8080/v1/pr-review" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: sk-local-dev-change-me" `
  --data-binary "@examples/pr_review_request.json"
```

The sample diff includes a shell injection, a concatenated SQL query, a hard-coded API key, an email, and an internal IP. In mock mode you should get findings with `verdict: "warn"` and redaction counts. With a live key you get model-backed findings.

Set the local key in `.env`:

```dotenv
DEEPSEEK_API_KEY=sk-your-real-key
LLM_MODE=live
DEV_API_KEY=sk-local-dev-change-me
```

The checked-in `DEV_API_KEY` is for local development only. Replace it, and the default tenant bootstrap, before any shared deployment.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/v1/pr-review` | Pre-merge diff review |
| `POST` | `/v1/triage/finding` | Triage one scanner finding |
| `POST` | `/v1/triage/sarif` | Extract and triage SARIF 2.1.0 results |
| `POST` | `/v1/alerts/correlate` | Correlate a batch of alerts |
| `GET` | `/v1/me` | Authenticated tenant/runtime metadata |
| `POST` | `/v1/account/deepseek/verify` | Verify a browser-supplied DeepSeek key |
| `GET` | `/v1/audit/events` | Tenant-scoped, metadata-only audit log |
| `GET` | `/app` | AEGON console (when `web/dist` exists) |
| `GET` | `/healthz` | Liveness |
| `GET` | `/readyz` | Readiness/provider status |

All analysis endpoints require one of:

```http
X-API-Key: sk-...
Authorization: Bearer sk-...
```

## API examples

### PR review

```powershell
curl.exe -X POST "http://127.0.0.1:8080/v1/pr-review" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: sk-local-dev-change-me" `
  --data-binary "@examples/pr_review_request.json"
```

Response shape (abridged):

```json
{
  "request_id": "7d2c...",
  "status": "completed",
  "tenant": {"tenant_id": "tenant_local", "plan": "developer"},
  "verdict": "warn",
  "risk_score": 66,
  "findings": [
    {
      "id": "fnd_1c75d379ecbad2b5",
      "category": "injection",
      "severity": "high",
      "confidence": 0.82,
      "title": "Unsafe shell execution",
      "location": {
        "file": "app/auth.py",
        "start_line": 9,
        "end_line": 9,
        "verified_against_diff": true
      },
      "remediation": {
        "summary": "Use an argument list and disable the shell.",
        "steps": ["..."],
        "patch": {"format": "unified_diff", "diff": "--- a/app/auth.py\n+++ b/app/auth.py\n..."}
      }
    }
  ],
  "counts": {"critical": 0, "high": 1, "medium": 0, "low": 0, "info": 0},
  "policy": {"name": "default", "block_on": ["critical"], "warn_on": ["high", "medium"]},
  "stats": {"files_changed": 2, "files_analyzed": 2, "diff_truncated": false},
  "data_handling": {
    "zdr": false,
    "sanitized_before_upstream": true,
    "redactions": {"total": 4, "by_type": {"EMAIL": 2, "PRIVATE_IPV4": 1, "QUOTED_SECRET": 1}}
  },
  "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
  "runtime": {"provider": "deepseek", "model": "deepseek-flash", "mode": "mock"}
}
```

The merge gate is calculated server-side from the tenant policy, never trusted from the model. Default policy: block `critical`, warn on `high`/`medium`, and suppress findings below `0.45` confidence. Built-in profiles are `default`, `strict`, and `fast`; tenants can define their own.

### Triage

```powershell
curl.exe -X POST "http://127.0.0.1:8080/v1/triage/finding" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: sk-local-dev-change-me" `
  --data-binary "@examples/triage_finding_request.json"
```

Triage returns `assessment.outcome` (`true_positive`, `false_positive`, `needs_investigation`), `severity`, `priority` (`P0`–`P4`), a 0–100 risk score, exploitability, business impact, remediation, and investigation steps. The final risk score and priority are derived server-side from the model’s exploitability and impact scores.

`/v1/triage/sarif` accepts a SARIF 2.1.0 document and a `max_results` limit. Results are extracted in order, mapped to scanner findings, and triaged one by one. Attach `code_context` when SARIF does not contain snippets.

### Alert correlation

```powershell
curl.exe -X POST "http://127.0.0.1:8080/v1/alerts/correlate" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: sk-local-dev-change-me" `
  --data-binary "@examples/alerts_correlate_request.json"
```

The model receives a bounded batch, correlates by entity/time, and must reference input alert IDs. The service filters unknown IDs and falls back to a single cluster if the model returns no valid grouping. Response includes incident summary, clusters, chronological timeline, indicators, impacted assets, ATT&CK techniques, containment actions, and investigation steps.

## DeepSeek integration

The client is in `src/aegon/services/deepseek.py`:

```python
from openai import AsyncOpenAI

client = AsyncOpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com",
)

response = await client.chat.completions.create(
    model="deepseek-flash",
    messages=[
        {"role": "system", "content": static_system_prompt},
        {"role": "user", "content": variable_request},
    ],
    response_format={"type": "json_object"},
    reasoning_effort="high",
    max_tokens=8000,
    extra_body={
        "thinking": {"type": "enabled"},
        "user_id": "tenant_<hash>",
    },
)
```

Key details:

- **Official endpoint** is `https://api.deepseek.com`, no `/v1` suffix, with `Authorization: Bearer $DEEPSEEK_API_KEY` (server key) or the per-request `X-DeepSeek-API-Key` supplied by the console.
- **Model** is `deepseek-flash`; it serves DeepSeek-V4.1-Flash-1017.
- **JSON Output** uses `response_format={"type": "json_object"}`. DeepSeek does not offer a JSON-Schema `response_format`, so the service validates with strict Pydantic models and sends one schema-repair turn if needed.
- **Thinking mode** uses `extra_body.thinking.type`; effort uses `reasoning_effort` (`low`, `high`, `max`). Thinking is on by default for PR review/correlation and off by default for triage; every request can override via `options.thinking`.
- **Prompt caching** is automatic on DeepSeek’s side. Each endpoint’s system prompt, rules, and JSON schema are byte-stable and placed first, so variable diffs/alerts do not disturb the cacheable prefix. Cache hits are reported as `usage.cache_hit_tokens`.
- **Isolation**: `user_id` is a hash-derived tenant ID, never an email or customer name. In ZDR mode the service adds the request ID to isolate KV cache reuse further.
- **Usage/cost**: reads `prompt_cache_hit_tokens`, `prompt_cache_miss_tokens`, and completion tokens. Cost is estimated from the DeepSeek Flash peak/off-peak rate card and returned as `usage.upstream_cost_usd`; it is an upstream estimate, not a customer invoice.

See [docs/deepseek.md](docs/deepseek.md) for request/response details and [docs/architecture.md](docs/architecture.md) for the production design.

## Schemas

Machine-readable contracts are in [`schemas/`](schemas/):

- [`pr-review.request.json`](schemas/pr-review.request.json) / [`pr-review.response.json`](schemas/pr-review.response.json)
- [`triage-finding.request.json`](schemas/triage-finding.request.json) / [`triage-finding.response.json`](schemas/triage-finding.response.json)
- [`triage-sarif.request.json`](schemas/triage-sarif.request.json) / [`triage-sarif.response.json`](schemas/triage-sarif.response.json)
- [`alerts-correlate.request.json`](schemas/alerts-correlate.request.json) / [`alerts-correlate.response.json`](schemas/alerts-correlate.response.json)
- [`openapi.json`](schemas/openapi.json)

Regenerate after model changes:

```powershell
$env:PYTHONPATH = "src"
python scripts/export_schemas.py
```

## Project structure

```text
.
├── src/aegon/
│   ├── main.py                   # app factory, lifespan, middleware/router wiring
│   ├── api/
│   │   ├── deps.py               # API-key auth + rate-limit dependency
│   │   ├── errors.py             # stable error envelope
│   │   ├── headers.py            # usage/rate-limit response headers
│   │   ├── health.py
│   │   └── v1/                   # pr_review.py, triage.py, alerts.py, audit.py
│   ├── core/                     # config, tenants, limits, audit, logging
│   ├── domain/                   # enums and tenant policy rules
│   ├── prompts/                  # static, cache-friendly system prompts
│   ├── schemas/                  # public API + internal LLM output contracts
│   └── services/                 # DeepSeek, sanitizer, diff slicing, analyzers
├── web/                          # AEGON console (React + TypeScript + Vite)
│   ├── src/
│   │   ├── api/                  # typed client + response contracts
│   │   ├── components/           # shell, findings, diff, palette, settings
│   │   ├── pages/                # Home, Review, Triage, Alerts, History
│   │   ├── state/                # connection, tenant, toasts, local history
│   │   └── styles.css            # custom AEGON design system
│   ├── public/
│   └── dist/                     # production build served at /app
├── tests/
├── schemas/                      # exported JSON Schema + OpenAPI
├── examples/                     # runnable request bodies
├── scripts/                      # schema export, local runner
└── docs/
```

Production target adds PostgreSQL/Redis/Alembic and an async worker for webhook and large-SARIF fan-out; the MVP keeps those adapters in memory so it starts with one command. See [docs/architecture.md](docs/architecture.md).

## Tests

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
python -m ruff check src tests scripts
```

Tests are hermetic: they inject a fake LLM client and never call DeepSeek.

## Security and governance notes

- Sanitization runs before any prompt leaves the service. Placeholders are stable within a request, so IP/domain correlation still works, and the exact values are restored only in the tenant’s response.
- Raw diffs, code snippets, alerts, prompts, and evidence are not written to the audit log. Audit events contain metadata, verdicts, counts, token usage, and latency.
- ZDR mode disables local payload persistence, uses per-request upstream cache isolation, and leaves audit metadata only. It does not change DeepSeek’s own provider-side retention policy; review that policy for your jurisdiction/contract.
- Request validation errors do not echo request bodies.
- Prompt injection is treated as data: static instructions state that diffs, comments, alerts, and metadata cannot change the system rules or policy.
- This starter uses environment-backed tenant keys and in-memory rate limiting. Production should store hashed keys in PostgreSQL (with a server-side pepper), use Redis for distributed limits, and put secrets in a managed secret store.

## Documentation

- [Handover notes for the next session](HANDOVER.md)
- [Product guide — what it does, features, use cases](PRODUCT.md)
- [Architecture and production design](docs/architecture.md)
- [API reference](docs/api.md)
- [DeepSeek integration notes](docs/deepseek.md)
- [PostgreSQL target schema](docs/schema.sql)

## Official references

- [DeepSeek API — first call](https://api-docs.deepseek.com/)
- [Thinking mode](https://api-docs.deepseek.com/guides/thinking_mode/)
- [JSON Output](https://api-docs.deepseek.com/guides/json_mode/)
- [Context caching](https://api-docs.deepseek.com/guides/kv_cache/)
- [Models and pricing](https://api-docs.deepseek.com/quick_start/pricing/)
