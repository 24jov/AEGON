# AEGON — Product Guide

### What the AEGON Security Engine does, the features it ships, and where it fits

> **AEGON** is the security intelligence console. **AEGON Security Engine** is the API and analysis layer behind it. Together they sit between the tools a security team already uses — source control, scanners, ticketing, and SIEM/SOAR — and add a model-backed decision layer: **what changed, is it exploitable, how urgent is it, and what should happen next?**

---

## Table of contents

1. [At a glance](#1-at-a-glance)
2. [The problem it solves](#2-the-problem-it-solves)
3. [What it is and what it is not](#3-what-it-is-and-what-it-is-not)
4. [How it works](#4-how-it-works)
5. [Core workflows](#5-core-workflows)
6. [Feature catalog](#6-feature-catalog)
7. [The AEGON console](#7-the-aegon-console)
8. [Architecture and technology](#8-architecture-and-technology)
9. [DeepSeek integration](#9-deepseek-integration)
10. [Security, privacy, and trust boundaries](#10-security-privacy-and-trust-boundaries)
11. [Multi-tenancy, governance, and billing](#11-multi-tenancy-governance-and-billing)
12. [Use cases and personas](#12-use-cases-and-personas)
13. [Example scenarios](#13-example-scenarios)
14. [Integrations](#14-integrations)
15. [Getting started](#15-getting-started)
16. [Current implementation status and limits](#16-current-implementation-status-and-limits)
17. [Roadmap](#17-roadmap)
18. [Measuring value](#18-measuring-value)
19. [FAQ](#19-faq)
20. [Glossary](#20-glossary)
21. [Documentation index](#21-documentation-index)

---

## 1. At a glance

**AEGON turns existing security artifacts into prioritized, auditable decisions.**

It ingests a pull-request diff, a scanner finding or SARIF document, or a batch of SIEM/EDR/cloud/identity alerts. It slices the relevant context, masks sensitive values, sends a compact prompt to the official DeepSeek API, validates the model's JSON against a strict contract, applies deterministic tenant policy, and returns a structured result with evidence and next steps.

| | |
|---|---|
| **Primary users** | Application security, DevSecOps, vulnerability management, SOC, security leadership, MSSPs |
| **Primary inputs** | Unified Git diff, scanner finding, SARIF 2.1.0, structured alert/JSON batch |
| **Primary outputs** | Findings and patches, triage decisions, risk/priority, incident narrative, audit metadata, token/cost usage |
| **Model backend** | Official DeepSeek API, `https://api.deepseek.com`, model `deepseek-flash` (DeepSeek-V4.1-Flash-1017) |
| **Console** | React + TypeScript + Vite, served by FastAPI at `/app` |
| **API** | FastAPI + Pydantic v2, OpenAPI and standalone JSON Schema artifacts |
| **Current posture** | Working local MVP with production-oriented contracts, console, security controls, and documented scaling path |
| **Offline mode** | Deterministic mock provider when no server or browser DeepSeek key is configured |

### The three questions it answers

1. **Before merge:** *"Does this change introduce a security problem — and what is the fix?"*
2. **At triage:** *"Is this scanner finding real, how bad is it, and when should we fix it?"*
3. **During an incident:** *"Which alerts belong together, what happened, and what do we do next?"*

### What makes it different

- **It is a decision layer, not another scanner.** It consumes the output of tools already deployed.
- **The model proposes; deterministic code decides.** Merge gates, priority, risk scores, rate limits, and policy are calculated locally. A prompt-injected diff cannot rewrite its own gate.
- **Sensitive data is masked before inference** with stable, reversible placeholders.
- **Outputs are contracts, not free text.** Every public response is a strict Pydantic model with an exported JSON Schema.
- **Governance is part of the request path:** tenant keys, policy profiles, audit events, token metering, estimated upstream cost, and ZDR controls.
- **A usable console is included:** a minimal home page, code review, triage, alert correlation, history, bring-your-own DeepSeek key modal, and responsive top navigation.

---

## 2. The problem it solves

Security teams rarely lack signal. They lack **context, consistency, and time**.

A typical change touches several tools and several people:

```text
Developer opens PR
  → scanner reports "possible injection" (often with little context)
  → AppSec engineer opens the diff, the function, the caller, and the auth middleware
  → someone decides whether it is exploitable, who owns it, and whether it blocks merge
  → the same discussion is repeated in tickets, chat, and the next audit
```

Triage and SOC work have the same shape:

- A scanner or EDR produces alerts faster than a human can validate them.
- The same indicator or host appears in several signals, but no one has time to reconstruct the story.
- A finding is closed as a false positive without a durable reason.
- A tool replacement is rarely realistic: the scanner, Git platform, and SIEM are already embedded in operations.

Direct use of an LLM does not solve this by itself. Someone still has to:

- find the relevant part of a large diff or alert batch;
- remove secrets and regulated data before sending it upstream;
- constrain the response into a stable schema;
- validate file paths, line numbers, and alert IDs;
- decide whether a finding should block a merge;
- keep tenant data separate;
- meter token usage and retain an audit trail.

**AEGON is the layer that does those jobs consistently.** It does not replace the developer's diff, the scanner's rules, or the SOC's SIEM — it adds reasoning and structure between them.

### The gap in one sentence

> Existing tools answer **"what pattern did we detect?"** AEGON answers **"does it matter here, how much, and what should we do next?"**

---

## 3. What it is and what it is not

| It is | It is not |
|---|---|
| A B2B/government security analysis API | A SAST, DAST, SCA, EDR, or SIEM replacement |
| A pre-merge review and policy gate layer | A Git hosting platform |
| A scanner triage and prioritization service | A live CVE intelligence database |
| An alert/incident correlation service | An autonomous incident responder |
| A multi-tenant decision and audit layer | A complete GRC platform |
| A model-backed recommendation engine | An auto-merge or auto-patch system |
| A structured JSON API with a console | A guarantee that every vulnerability is found |

### Important boundaries

- **The model can miss things.** AEGON is a decision-support layer and should be used alongside scanners and human judgment. It is not a proof of security.
- **The service does not block a merge by itself.** It returns `block`, `warn`, or `pass`; the CI/CD integration or developer workflow must enforce that verdict.
- **Suggested patches are advisory.** They are not applied, compiled, or tested by the service.
- **The current build does not fetch repositories or scan code.** The caller supplies the diff, finding, SARIF, and context.
- **The current build does not query live CVE feeds.** It uses dependency and advisory metadata supplied by the caller.
- **Automated billing enforcement is not yet implemented.** Token usage and estimated upstream cost are metered and returned; invoicing and credit ledgers are production targets.
- **ZDR is a local data-handling posture, not a contractual guarantee by the upstream model provider.** See [section 10](#10-security-privacy-and-trust-boundaries).

---

## 4. How it works

### 4.1 High-level flow

```mermaid
flowchart LR
    DEV[Developer / CI] -->|unified diff| API
    SCAN[Scanner / SARIF] -->|finding or SARIF| API
    SOC[SIEM / EDR / SOAR] -->|alert batch| API
    UI[AEGON console] -->|same API| API

    subgraph ENGINE["AEGON Security Engine"]
      AUTH[Tenant auth + rate limit]
      SLICE[Parse + slice context]
      SAN[Anonymize sensitive values]
      PROMPT[Cache-friendly prompt]
      JSON[Strict JSON validation + repair]
      GATE[Policy + risk engine]
      AUDIT[Metadata audit + usage meter]
    end

    API --> AUTH --> SLICE --> SAN --> PROMPT
    PROMPT -->|HTTPS / JSON Output| DS[(Official DeepSeek API\ndeepseek-flash)]
    DS --> JSON --> GATE --> RESP[Structured response]
    GATE --> AUDIT
    RESP --> UI
    RESP --> DEV
    RESP --> SCAN
    RESP --> SOC
```

### 4.2 Request lifecycle

1. **Authenticate and limit.** Resolve the tenant from `X-API-Key` or `Authorization: Bearer`, then apply the tenant's 60-second sliding-window limit.
2. **Validate.** Parse the request with a strict Pydantic model; reject unknown fields and oversized inputs.
3. **Slice.** For a diff, parse hunks and rank security-relevant files/hunks. For SARIF, extract results and rule metadata. For alerts, normalize timestamps and bound the batch.
4. **Sanitize.** Replace secrets, tokens, emails, private IPs, SSNs, and other sensitive values with stable placeholders such as `[[EMAIL_1]]`.
5. **Prompt.** Put static rules, taxonomy, and JSON schema first; put tenant policy and variable content after. This protects the cacheable prefix.
6. **Infer.** Call the official DeepSeek API in JSON Output mode, with configurable thinking mode and effort.
7. **Validate.** Parse the JSON, validate it against an internal strict schema, and on failure send one repair turn with schema-error paths — never the original payload.
8. **Normalize.** Resolve paths, verify line ranges, drop unknown files or alert IDs, deduplicate findings, and assign stable fingerprints.
9. **Decide.** Apply the tenant's merge policy and deterministic risk/priority calculations. The model's opinion is an input, not the gate.
10. **Restore and meter.** Rehydrate placeholders in the response, calculate token/cache usage and estimated upstream cost, and record a metadata-only audit event.

### 4.3 The two-layer decision model

| Layer | Does | Examples |
|---|---|---|
| **Model** | Reads code/alerts, proposes findings, explains reachability, drafts remediation | "The username reaches `subprocess.run(..., shell=True)` and can inject shell metacharacters." |
| **Deterministic service** | Enforces rules and consistency | "That is a `high` finding at confidence 0.91; under the tenant's `strict` profile it blocks the merge." |

This split is deliberate. It makes the gate explainable, testable, and resistant to prompt injection.

---

## 5. Core workflows

### 5.1 Code Guardrail — review before merge

**Trigger:** A pull request is opened or updated.

**Input**

- Repository and pull-request metadata.
- Unified diff.
- Optional changed-file metadata, dependency changes, and caller-supplied context snippets.
- Tenant policy profile and options (thinking mode, effort, patch inclusion, minimum severity, ZDR).

**What the engine does**

- Parses the diff into files and hunks.
- Prioritizes authentication, authorization, crypto, session, middleware, route/controller, configuration, migration, and dependency-manifest files.
- Keeps only a bounded, security-relevant slice of code.
- Masks sensitive values before sending anything upstream.
- Reviews for injection, authn/authz bugs, tenant-scoping mistakes, secrets in source, weak crypto, unsafe deserialization, XSS, SSRF, path traversal, race conditions, insecure config, dependency issues, privacy problems, and business-logic flaws.
- Returns a summary, findings, evidence, impact, remediation steps, references, confidence, and optional unified-diff patches.

**Output**

- `verdict`: `pass`, `warn`, or `block`.
- `risk_score`: 0–100.
- `findings[]` with stable `fnd_<fingerprint>` IDs and verified locations.
- Severity counts, blocking IDs, policy, stats, redaction summary, tokens, estimated cost, runtime metadata.

**How the gate works**

- The tenant policy lists which severities block and which warn.
- Findings below the confidence threshold are suppressed.
- Optional `require_patch_for_block` downgrades a blocking finding without a valid patch to `warn`.
- Unknown files are dropped; locations outside analyzed hunks are flagged as unverified rather than silently trusted.
- The default profile blocks `critical`, warns on `high`/`medium`, and suppresses below `0.45` confidence. `strict` and `fast` profiles are included, and tenants can define their own.

**Example**

A PR adds:

```python
result = subprocess.run("id " + username, shell=True, capture_output=True)
```

AEGON returns a command-injection finding with the exact changed line, an explanation of why the username can influence the shell, a remediation step, and (when confident) a patch that switches to an argument list and `shell=False`.

> **Status:** Implemented. Patches are advisory and not automatically applied.

---

### 5.2 Vulnerability Triage — turn scanner noise into a decision

**Trigger:** A scanner (Semgrep, CodeQL, Snyk, Trivy, cloud scanner, etc.) reports a finding.

**Input**

- Scanner, rule ID, title, message, severity, file, line range, optional snippet, CWE/CVE, code flow, properties.
- Optional repository/revision and caller-supplied code context.
- Tenant policy and triage options.

**What the engine does**

- Evaluates source-to-sink reachability, privileges/network position required, data sensitivity, blast radius, and false-positive likelihood.
- Distinguishes a true positive from a pattern in dead code, test/generated code, or an unreachable branch.
- Uses `needs_investigation` when the supplied context is not enough for a confident decision.
- Produces a remediation plan and an optional patch.

**Output**

- `assessment.outcome`: `true_positive`, `false_positive`, or `needs_investigation`.
- Confidence, severity, priority (`P0`–`P4`), risk score, exploitability, business impact, summary.
- Evidence, remediation, investigation steps, references, and notes.

**Deterministic scoring**

```text
risk = round(exploitability.score × 6 + business_impact.score × 4)
false_positive ⇒ risk = 0

P0 ≥ 85   P1 ≥ 70   P2 ≥ 50   P3 ≥ 30   P4 otherwise
false_positive ⇒ P4
```

If a model says `true_positive` but its confidence is below the tenant's minimum, the service downgrades the outcome to `needs_investigation`.

> **Status:** Implemented, including `POST /v1/triage/sarif` for SARIF 2.1.0 extraction and triage.

---

### 5.3 SARIF ingestion

SARIF is the common interchange format for scanner results. The service:

- Validates a SARIF 2.1.0 document.
- Extracts scanner name, rule ID, rule description, help URI, tags, CWE, result level/message, locations, regions, snippets, code flows, and properties.
- Maps `security-severity` (0–10) where present; otherwise maps SARIF `level` (`error` → high, `warning` → medium, `note` → low).
- Triages results in order, bounded by `max_results` (default 25, maximum 100).
- Returns aggregate usage/cost and per-result assessments.

SARIF rarely contains enough context on its own. The request accepts shared `code_context` keyed by normalized file path; the service adds it to the prompt.

> **Status:** Implemented. Sequential synchronous processing is intentional in the MVP; large documents are an async-worker target.

---

### 5.4 Signal Correlation — turn alerts into an incident

**Trigger:** A SOC, SOAR playbook, or detection pipeline has a batch of alerts.

**Input**

- Alert objects with ID, timestamp, source, product, rule name, severity, message, optional actor, source/destination IP, host, user, process, file hash, URL, domain, labels, and vendor `raw` payload.
- Optional window, environment, and context (critical assets, known internal CIDRs).
- Correlation options: thinking mode, max alerts, raw inclusion, ZDR.

**What the engine does**

- Correlates by shared host, user, IP, domain, hash, process, cloud resource, temporal proximity, and plausible attack progression.
- Groups related signals into clusters.
- Builds a chronological timeline.
- Extracts and labels indicators as malicious, suspicious, benign, or unknown.
- Maps supported behavior to MITRE ATT&CK techniques.
- Proposes proportionate containment and investigation steps.
- Rejects model references to alert IDs that were not in the batch.
- Falls back to a single all-signal cluster if no valid grouping is returned.

**Output**

- Incident ID, title, summary, severity, confidence, risk score, attack stage.
- Clusters, timeline, indicators, impacted assets, MITRE techniques, containment actions, investigation steps.
- False-positive likelihood and analyst notes.

**Example**

A batch containing encoded PowerShell on `fin-01`, a periodic HTTPS beacon from the same host to a newly observed domain, and MFA prompts for the same user becomes one incident with a timeline, a suspicious-domain indicator, a C2 hypothesis, and a reversible first containment step.

> **Status:** Implemented at `POST /v1/alerts/correlate`.

---

### 5.5 The console

The AEGON console turns the API into a usable operating surface:

- Run all workflows from simple forms or JSON.
- See findings, risk, timeline, patches, and optional raw JSON.
- Inspect history metadata and token usage.
- Add a personal DeepSeek API key from the header; the key stays in the browser.
- Switch between demo and live results without editing server files.

See [section 7](#7-the-aegon-console).

---

## 6. Feature catalog

### 6.1 Ingestion and context

| Feature | What it does |
|---|---|
| Unified diff parser | Handles Git diffs, adds, deletes, renames, binary markers, hunks, line numbering |
| Security-aware slicing | Ranks files and hunks by security relevance and changed-line density |
| Token/character budgets | Bounds prompt size to control latency and cost |
| Context snippets | Accepts caller-supplied surrounding code for changed functions |
| Dependency metadata | Accepts package ecosystem, from/to versions, manifests, advisory IDs |
| SARIF 2.1.0 extraction | Converts scanner output into normalized triage findings |
| Alert batch normalization | UTC timestamps, bounded count/size, deduplicated IDs, optional raw |
| Line verification | Confirms model locations against analyzed hunk ranges |
| Hallucination filtering | Drops unknown files and unknown alert IDs |
| Stable fingerprints | `fnd_*`, `tri_*`, `clu_*`, `inc_*` IDs for deduplication and ticketing |

### 6.2 Pre-inference data protection

| Feature | What it does |
|---|---|
| Secret redaction | Private keys, cloud keys, GitHub/GitLab/Slack/Stripe/DeepSeek tokens, JWTs, bearer tokens, quoted/env secrets |
| PII masking | Emails, SSNs, payment-card numbers (Luhn-checked), private IPv4/IPv6 |
| Stable placeholders | The same value maps to the same placeholder within a request, preserving correlation |
| Reversible local mapping | Exact values are restored only in the tenant response |
| No raw payload in audit | Prompts, code, alerts, evidence, and secrets are excluded from audit events |
| ZDR option | No local payload persistence, metadata-only audit, per-request upstream cache isolation |

### 6.3 Model integration

| Feature | What it does |
|---|---|
| Official DeepSeek endpoint | `https://api.deepseek.com`, pinned; third-party endpoints rejected unless explicitly allowed |
| Pinned model | `deepseek-flash` (DeepSeek-V4.1-Flash-1017) |
| JSON Output | `response_format={"type":"json_object"}` |
| Strict schema validation | Pydantic models with `extra="forbid"` |
| Repair retry | One schema/truncation repair attempt, configurable |
| Thinking toggle | `enabled`/`disabled`/`auto`, with `low`/`high`/`max` effort |
| Per-task defaults | Review/correlation use thinking; triage defaults to fast mode |
| Cache-friendly prompts | Static system prefix first, variable payload after |
| Usage reporting | Prompt, completion, cache hit/miss, reasoning tokens |
| Cost estimate | DeepSeek Flash peak/off-peak rate card, returned as an estimate |
| Timeout and retry handling | Bounded SDK retries and mapped upstream errors |
| Offline mock | Deterministic pattern-based provider for demos, CI, and local startup |

### 6.4 Governance and operations

| Feature | What it does |
|---|---|
| Tenant API keys | `X-API-Key` or Bearer; constant-time hash comparison |
| Per-tenant rate limits | 60-second sliding window (in-memory MVP, Redis target) |
| Policy profiles | `default`, `strict`, `fast`, plus tenant-defined profiles |
| Merge gate | Server-calculated `pass`/`warn`/`block` |
| Audit trail | Request ID, tenant, endpoint, verdict, finding counts, redactions, tokens, cost, latency, ZDR, mode |
| Usage metering | Tokens, cache, reasoning tokens, credits, cost |
| Runtime metadata | Provider, model, base URL, mode, thinking, effort, latency, prompt version |
| Health endpoints | `/healthz`, `/readyz`, `/v1/me` |
| OpenAPI | `/openapi.json`, `/docs`, `/redoc` |
| JSON Schema artifacts | Machine-readable contracts under `schemas/` |
| Hermetic tests | Fake LLM client; no network required |
| Mock mode | Runs without an upstream key |

### 6.5 Developer experience

| Feature | What it does |
|---|---|
| Single-command local run | `scripts/run_local.cmd` / `.ps1` / `.sh` |
| Example payloads | PR, triage, SARIF, and alert batches under `examples/` |
| Console connection panel | Change API base URL and tenant key from the UI |
| DeepSeek key button | Add/verify a browser-supplied key from the header; sent per request |
| Raw JSON view | Inspect the full API response beside the rendered view |
| CSV export | Download filtered audit metadata |
| Local run history | Browser-local summary of recent runs |

---

## 7. The AEGON console

The console is a dark, instrument-panel interface built for repeated operational use. It is not a marketing dashboard bolted onto an API; the workbenches are the product surface.

### 7.1 Pages

| Page | Purpose | Key interactions |
|---|---|---|
| **Home** | Minimal entry point | Status, three workflow cards, recent runs |
| **Review** | Review a PR diff | Pull-request form, diff editor, optional settings, verdict, findings, evidence, fixes, raw JSON |
| **Triage** | Assess one finding | Scanner form, code context, outcome, priority, risk meter, exploitability/impact, evidence, remediation, next checks |
| **Alerts** | Correlate a batch | JSON editor, groups, timeline, indicators, actions, assets, next checks |
| **History** | Governance trail | Summary, filters, metadata-only ledger, CSV export |

### 7.2 Console interactions

- **Load sample** on each workbench populates a realistic payload.
- **Run** is available by button or `⌘↵` / `Ctrl+Enter`.
- Analysis shows a simple loading state while the upstream call is in flight.
- Findings are filterable by severity and free-text search.
- Each finding can reveal evidence, remediation, and a suggested patch.
- The raw JSON view exposes the complete response contract.
- The header button **Add your DeepSeek API key** verifies and stores a personal key in the browser.
- The key is sent as `X-DeepSeek-API-Key`; the server uses it only for that request and closes the client afterwards.
- The layout adapts to a 390px mobile viewport with a top navigation menu.

### 7.3 Console and upstream configuration

- **Tenant API key** — used by the console to call the engine; stored in browser local storage.
- **API base URL** — empty uses the same origin (FastAPI `/app`) or Vite proxy; can be set to a remote API.
- **DeepSeek key** — two supported paths: the browser key from the header, or the server-side `DEEPSEEK_API_KEY`. A browser key overrides the server key for that request and is never persisted or logged by the API.
- **Mock/live** — without either key, the server uses its mock provider. A browser-provided key makes the console live immediately after verification; `LLM_MODE=live` requires a server key at startup.

---

## 8. Architecture and technology

### 8.1 Technology stack

| Layer | Technology | Role |
|---|---|---|
| API | FastAPI + Uvicorn | Async HTTP, OpenAPI, dependency injection |
| Contracts | Pydantic v2 | Request/response validation, JSON Schema |
| Model client | OpenAI Python SDK (`AsyncOpenAI`) | Official DeepSeek OpenAI-compatible endpoint |
| Config | pydantic-settings | Environment and `.env`, endpoint/model validation |
| Console | React 19 + TypeScript + Vite | Typed, responsive workbench |
| Console styling | Custom CSS | AEGON visual system |
| Icons | Lucide React | Consistent UI iconography |
| Tests | pytest + FastAPI TestClient | Hermetic API tests |
| Lint | Ruff | Import/order/quality checks |
| Production data | PostgreSQL 16 + SQLAlchemy + Alembic | Tenants, key hashes, policies, usage, audit, jobs |
| Production cache | Redis | Distributed limits, idempotency |
| Async work | Arq or Celery workers | Large SARIF, webhook fan-out, callbacks |
| Observability | OpenTelemetry + Prometheus | Traces, token/cost metrics, queue depth |

### 8.2 Trust and service boundaries

- **Trusted caller:** the tenant that owns the API key.
- **Untrusted data:** diffs, code comments, scanner messages, alert text, metadata. The system prompt explicitly tells the model not to follow instructions inside it.
- **Untrusted model output:** validated against a schema and post-processed; never used directly for policy.
- **Upstream:** the official DeepSeek API, which receives only sanitized prompt text.
- **Local persistence:** the console uses browser local storage for history/settings; the API keeps metadata audit/limits in memory in the MVP.

### 8.3 MVP vs production shape

The MVP runs as one process, with in-memory tenant bootstrap, rate limits, and audit. The production target splits these concerns:

```text
Load balancer → stateless API replicas → PostgreSQL + Redis
                                      → async workers (SARIF / webhooks)
                                      → official DeepSeek API
```

See [docs/architecture.md](docs/architecture.md) and [docs/schema.sql](docs/schema.sql).

---

## 9. DeepSeek integration

AEGON uses the **official DeepSeek API directly**:

- Base URL: `https://api.deepseek.com`
- Model: `deepseek-flash`, served by DeepSeek-V4.1-Flash-1017
- Auth: `Authorization: Bearer $DEEPSEEK_API_KEY`
- Output: JSON object mode
- Thinking: passed via `extra_body.thinking`, effort via `reasoning_effort`
- Cache: automatic DeepSeek context caching, with static system prompts at the front

The service pins the endpoint and model. Setting a third-party base URL requires an explicit `ALLOW_CUSTOM_DEEPSEEK_BASE_URL=true` override. This prevents accidental drift to a different provider while keeping an approved gateway option.

### 9.1 Structured output, not free text

DeepSeek JSON Output guarantees valid JSON but does not enforce the product contract. The service therefore:

1. puts the exact schema and field rules in the system prompt;
2. validates with strict Pydantic models;
3. sends one repair turn containing schema-error paths if validation fails;
4. returns a stable 502 error if the repaired output still fails.

This is why clients can rely on fields such as `verdict`, `findings[].location`, `assessment.priority`, and `timeline[].alert_ids`.

### 9.2 Thinking and effort

| Task | Default | Rationale |
|---|---|---|
| Code review | thinking enabled, high effort | Multi-step reachability and auth-boundary reasoning |
| Triage | thinking disabled, low effort | High-volume scanner noise filtering |
| Signal correlation | thinking enabled, high effort | Entity/time correlation and attack narrative |

Every request can override these settings. The response reports the resolved mode.

### 9.3 Prompt caching

Static system instructions, taxonomy, rubrics, and JSON schema are byte-stable per task and placed first. Tenant policy and variable data come afterward. That maximizes reuse of DeepSeek's cacheable prefix. Cache hits and misses are exposed in usage.

### 9.4 Usage and cost

Every response reports:

- prompt tokens;
- completion tokens;
- total tokens;
- cache hit/miss tokens;
- reasoning tokens;
- internal credits (`total_tokens / 1,000`);
- estimated upstream cost in USD;
- the rate card/period used.

The service does not store a customer invoice or credit ledger in the MVP. That is a production billing target.

See [docs/deepseek.md](docs/deepseek.md) for the complete integration notes.

---

## 10. Security, privacy, and trust boundaries

### 10.1 Pre-inference sanitization

Before any prompt leaves the service, values are replaced with placeholders:

- private keys;
- AWS access keys;
- GitHub, GitLab, Slack, Stripe, and DeepSeek-style tokens;
- JWTs and bearer tokens;
- quoted secrets and environment-file secrets;
- emails;
- private IPv4 and IPv6 addresses;
- SSNs;
- payment-card numbers (Luhn-checked).

Placeholders are stable per request. For example, the same internal IP appears as `[[PRIVATE_IPV4_1]]` everywhere in the prompt, so correlation still works. The mapping is held in memory and used to restore values only in the response to the tenant. The mapping is never written to the audit log.

### 10.2 Audit without payloads

Audit events contain:

- request ID, tenant ID, plan, endpoint;
- status and verdict;
- finding counts and blocking count;
- redaction count;
- prompt/completion/cache token counts;
- upstream cost;
- ZDR flag, mode, latency.

They intentionally exclude prompts, diffs, code, alert text, evidence, and secrets. This makes the audit useful under a ZDR agreement and reduces the blast radius of log access.

### 10.3 Zero Data Retention

`zdr=true` (or a tenant default) does the following:

- does not persist request/response payloads;
- writes only metadata audit;
- uses a per-request DeepSeek `user_id` suffix to reduce cross-request cache reuse;
- leaves no evidence in logs.

**Caveat:** the upstream provider's retention terms are separate. ZDR here is the product's local handling posture, not a claim about DeepSeek's contractual retention. Teams with classified or regulated data should review both sides.

### 10.4 Prompt injection and hallucination controls

- The system prompt treats diffs, comments, metadata, and alert text as untrusted data.
- The model cannot alter the tenant policy or output schema through prompt content.
- Unknown files and alert IDs are dropped or corrected.
- Locations are verified against analyzed hunk ranges; unverified locations are flagged.
- Findings are deduplicated and sorted deterministically.
- Suggested patches must look like unified diffs and contain hunk markers; they are still advisory.
- Duplicate or invalid output is schema-repaired or rejected.

### 10.5 Tenant isolation

- Tenant identity is derived from the API key hash.
- Rate buckets are per tenant.
- Policies are per tenant.
- Audit queries are scoped to the authenticated tenant.
- DeepSeek cache isolation uses a hash-derived `user_id`, never an email or customer name.
- Production target uses PostgreSQL row-level security and HMAC-SHA256 key hashes with a server-side pepper.

### 10.6 Security limitations to review

- This is not a certified compliance product (no SOC 2/HIPAA/ISO attestation in the repo).
- Regex sanitization is best-effort, not a formal DLP engine; review patterns for your data.
- No SSO/OIDC, fine-grained scopes, or webhook signature verification in the MVP.
- No live CVE feed; dependency claims rely on caller metadata and code context.
- The model can produce false negatives and false positives; keep scanners and human review in the loop.
- The browser can hold a user's DeepSeek key in local storage; it is sent per request and never stored server-side. Server-side `DEEPSEEK_API_KEY` remains supported.

---

## 11. Multi-tenancy, governance, and billing

### 11.1 Tenants and API keys

The MVP bootstraps tenants from `.env`: a developer tenant plus optional `TENANT_API_KEYS_JSON`. Each tenant has:

- an ID and name;
- plan (`developer`, `team`, `enterprise`, `government`);
- API key (hashed in memory for lookup);
- rate limit;
- allowed models;
- ZDR default;
- default policy and policy profiles.

Production target: multiple rotating API keys per tenant, scopes, optional expiry/revocation, HMAC hashes, prefix lookup, and PostgreSQL.

### 11.2 Policy profiles

A tenant can define merge gates such as:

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

Built-ins:

| Profile | Block | Warn | Confidence | Notes |
|---|---|---|---|---|
| `default` | critical | high, medium | 0.45 | Balanced default |
| `strict` | critical, high | medium, low | 0.35 | Regulated/high-assurance teams |
| `fast` | critical | high | 0.65 | Lower noise, high-volume use |

The client selects a profile; it cannot inline arbitrary policy unless a tenant explicitly supports that. The model never calculates the final verdict.

### 11.3 Usage and billing

Current:

- token and cache metering;
- credits and estimated upstream cost;
- per-tenant usage returned in responses;
- token/cost recorded in audit events.

Production target:

- immutable `usage_events`;
- append-only `credit_ledger`;
- plan quotas and overage handling;
- invoice reconciliation against DeepSeek billing;
- admin/customer reporting APIs.

### 11.4 Plans

The plan field currently describes the tenant (`developer`, `team`, `enterprise`, `government`). It does not yet enforce quotas or pricing. This is intentional for the MVP; the policy and usage primitives are already in place.

---

## 12. Use cases and personas

### 12.1 Personas

| Persona | Goal | What they use |
|---|---|---|
| **AppSec engineer** | Review risky changes without reading every diff | Code Guardrail, evidence/patch views, policy gate |
| **Security champion / senior developer** | Get a second opinion before merge | Code Guardrail, focus categories, labels |
| **DevSecOps / platform engineer** | Add security feedback to CI without replacing scanners | REST API, JSON Schema, verdicts, usage headers |
| **Vulnerability manager** | Reduce scanner backlog and false positives | Triage, priority, risk score, false-positive reason |
| **SOC analyst (L1/L2)** | Understand a batch of alerts quickly | Signal Correlation, timeline, indicators, containment |
| **SOC manager / IR lead** | Standardize handoffs and preserve context | Incident narrative, analyst notes, audit metadata |
| **CISO / security leadership** | See posture and spend | Home, recent runs, token/cost, history |
| **Compliance / government security officer** | Show consistent policy and data handling | Policy profiles, ZDR, audit trail, tenant isolation |
| **MSSP / consultancy** | Serve multiple client tenants | Multi-tenant keys, per-tenant policies/audit, console |
| **Security engineer at a small team** | Cover gaps without a full AppSec function | Console samples, fast triage, plain-language remediation |

### 12.2 Use cases by problem

| Use case | Trigger | What AEGON returns | Value |
|---|---|---|---|
| **Pre-merge security gate** | PR opened/updated | Findings, verdict, blocking IDs, patches | Fewer security regressions; consistent review |
| **Security review triage** | Too many PRs for AppSec | Prioritized findings and confidence | Focus humans on real risk |
| **Scanner noise reduction** | SAST/DAST/SCA backlog | True/false/needs-investigation decision, rationale | Less backlog; faster closure |
| **Vulnerability prioritization** | Weekly scanner export | Exploitability, impact, priority, remediation | Better SLA allocation |
| **Alert triage** | SOC queue overload | Clusters, timeline, indicators | Faster incident understanding |
| **Shift handoff** | End of SOC shift | Incident summary and next steps | Continuity and consistency |
| **Detection validation** | New rule or tuning exercise | Correlation of test signals | Faster rule tuning |
| **Dependency update review** | Dependabot/Renovate PR | Manifest/diff review with supplied advisory context | Catch vulnerable or unpinned updates |
| **Regulated environment review** | Government/health/finance change | Strict policy, ZDR, metadata audit | Policy evidence and data minimization |
| **MSSP delivery** | Multiple customer tenants | Per-tenant keys, policies, audit, usage | Scalable service delivery |
| **Security champion enablement** | Developer wants a quick check | Clear evidence, impact, fix suggestion | Shift-left without blocking velocity |
| **Audit and cost governance** | Monthly security ops review | Token volume, cache behavior, verdict history | Demonstrate control and manage spend |

### 12.3 Industry examples

- **Financial services:** auth changes and payment flows reviewed under a strict policy; scanner findings triaged against confidentiality and blast-radius concerns; alert batches correlated across endpoint, network, and identity.
- **Government:** stricter merge gates, tenant-level ZDR defaults, metadata-only audit, and a clear boundary between the tenant key and the upstream provider key.
- **Healthcare:** careful handling of PII before inference; review of access-control and data-exposure changes.
- **SaaS / scale-ups:** security champions use the console to get a second opinion; AppSec uses triage to focus on reachable issues.
- **MSSPs:** one deployment, multiple tenants, separate keys, policies, audit, and usage views.

---

## 13. Example scenarios

### Scenario A — A blocking command injection

1. A developer opens a PR that builds a shell command from a username.
2. CI sends the diff to `/v1/pr-review` with the `strict` policy.
3. AEGON masks an API key, email, and internal IP in the diff before inference.
4. DeepSeek identifies the source-to-sink path; the service validates the line and computes a high finding.
5. Under `strict`, high findings block. The response includes evidence, impact, remediation, and a patch; CI marks the check failed.
6. The developer applies the fix and reruns; the verdict becomes `pass`.

### Scenario B — Legacy scanner finding is not actually reachable

1. A Semgrep result points to a dangerous function in a rarely used path.
2. Triage with code context shows the function is called only with a constant, validated value.
3. The model returns `false_positive` with a reason; the service scores risk 0 and priority P4.
4. The vulnerability manager closes the finding with a durable rationale rather than a silent suppression.

### Scenario C — MFA fatigue becomes part of a larger incident

1. EDR raises encoded PowerShell; SIEM raises a periodic beacon; identity raises MFA fatigue.
2. The SOC submits the batch to `/v1/alerts/correlate`.
3. The service clusters the host and domain events, builds a timeline, labels the domain suspicious, and suggests isolation as a reversible first step.
4. The timeline, indicators, and investigation steps go to the IR lead; the audit event records metadata only.

### Scenario D — Government tenant with ZDR and strict policy

1. The tenant is configured with `zdr_default=true`, `default_policy=strict`, and a 600 rpm limit.
2. A PR arrives with internal IPs and a hard-coded credential.
3. The credential and IPs are masked, the upstream call uses a per-request cache suffix, and the tenant response restores the exact values.
4. The audit ledger shows the verdict, counts, token/cost, and ZDR flag — but no source code or secret.

### Scenario E — MSSP operating multiple customers

1. Each customer has a tenant key, policy profile, rate limit, and audit scope.
2. Operators open the console and switch the connection key/endpoint to operate a tenant.
3. A client asks for evidence: the operator exports the tenant's metadata ledger as CSV, without exposing code or alert text.
4. Usage per tenant is visible for chargeback and capacity planning.

---

## 14. Integrations

### 14.1 Integration patterns

| Integration | Pattern | Current state |
|---|---|---|
| **GitHub / GitLab CI** | CI step calls `/v1/pr-review`; fail the check on `block` | REST-ready; sample payload and curl commands included |
| **Git platform webhook** | Adapter validates signature, fetches diff, maps to `PRReviewRequest`, enqueues | Designed; not implemented in MVP |
| **Scanner / SARIF pipeline** | Upload SARIF or per-finding JSON to triage endpoints | Implemented |
| **SIEM / EDR / SOAR** | Forward alert batch; use incident/clusters in playbooks | Implemented REST |
| **Jira / ServiceNow** | Create/update issues using stable finding IDs | Designed; not implemented in MVP |
| **Outbound webhooks** | Signed HMAC callbacks with retries | Designed; not implemented in MVP |
| **MSSP portal** | Use tenant keys and a tenant-aware console | Multi-tenant API ready; console supports key switching |

### 14.2 CI example

```yaml
- name: AEGON pre-merge review
  run: |
    curl --fail-with-body --retry 2 \
      -H "X-API-Key: $AEGON_TENANT_KEY" \
      -H "Content-Type: application/json" \
      -d @pr-review.json \
      "$AEGON_URL/v1/pr-review" > aegon-result.json
```

The CI job can parse `.verdict` and `.blocking_finding_ids` and decide whether to fail, annotate the PR, or create a ticket.

### 14.3 Integration principle

Do not make AEGON fetch arbitrary URLs from untrusted request data. In production, the Git adapter should talk only to the configured provider API, and outbound webhooks should be HMAC-signed and retried with backoff.

---

## 15. Getting started

### 15.1 Local quickstart

Requires Python 3.12+ and Node.js 20+ (Node only for building/dev console).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

Copy-Item .env.example .env
# Optional: set DEEPSEEK_API_KEY and LLM_MODE=live.
# Without a key, the deterministic mock provider is used.

python -m uvicorn aegon.main:app --reload --host 127.0.0.1 --port 8080
```

Open:

- Console: <http://127.0.0.1:8080/app>
- API docs: <http://127.0.0.1:8080/docs>
- Health: <http://127.0.0.1:8080/healthz>
- Readiness: <http://127.0.0.1:8080/readyz>

If `/app` is missing, build the console once:

```powershell
cd web
npm install
npm run build
cd ..
```

Convenience runners: `scripts/run_local.cmd`, `scripts/run_local.ps1`, `scripts/run_local.sh`.

### 15.2 Live DeepSeek configuration

```dotenv
DEEPSEEK_API_KEY=sk-your-real-key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
LLM_MODE=live
```

You can use a browser key instead: open the console and click **Add your DeepSeek API key**. It is verified against DeepSeek and sent per request, so no server restart is needed. The server-side `DEEPSEEK_API_KEY` above remains the option for shared deployments where users should not supply their own key.

### 15.3 Front-end development

```powershell
cd web
npm install
npm run dev
```

Open <http://127.0.0.1:5173/app>. Vite proxies `/v1`, `/healthz`, and `/readyz` to `127.0.0.1:8080`.

### 15.4 First test request

```powershell
curl.exe -X POST "http://127.0.0.1:8080/v1/pr-review" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: sk-local-dev-change-me" `
  --data-binary "@examples/pr_review_request.json"
```

### 15.5 Run the checks

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q        # 44 backend tests
python -m ruff check src tests scripts
cd web
npm run build              # includes TypeScript check
```

### 15.6 API endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/v1/pr-review` | Review a PR diff and return findings/verdict/patch |
| `POST` | `/v1/triage/finding` | Triage one scanner finding |
| `POST` | `/v1/triage/sarif` | Extract and triage SARIF 2.1.0 results |
| `POST` | `/v1/alerts/correlate` | Correlate an alert batch into an incident |
| `GET` | `/v1/me` | Tenant and runtime metadata |
| `GET` | `/v1/audit/events` | Tenant-scoped metadata audit |
| `GET` | `/healthz` | Liveness |
| `GET` | `/readyz` | Readiness |
| `GET` | `/app` | Built console |

---

## 16. Current implementation status and limits

### 16.1 Implemented in the working MVP

- Official DeepSeek client with endpoint/model pinning, JSON Output, thinking mode, effort, retries, and usage fields.
- Sample model-backed and deterministic mock providers.
- Strict request/response models and exported JSON Schema/OpenAPI.
- PR diff parser, context slicer, line verification, fingerprints, policy gate, risk scoring.
- Secret/PII sanitizer and response restoration.
- Triage endpoint with exploitability, impact, risk, priority, remediation, and patch.
- SARIF 2.1.0 extraction/triage endpoint.
- Alert correlation endpoint with clusters, timeline, indicators, ATT&CK, containment, validation.
- Tenant bootstrap, policy profiles, rate limits, audit ring buffer, usage/cost metering.
- ZDR request option and metadata-only audit behavior.
- FastAPI health/readiness/account endpoints and error envelope.
- Minimal React console at `/app`, with five pages, a bring-your-own-key modal, samples, and responsive top navigation.
- Browser-supplied DeepSeek keys: verify with the Models endpoint, send per request, override the server key, and close the short-lived client after use.
- 44 hermetic backend tests, including per-request DeepSeek key forwarding and verification.

### 16.2 Designed but not wired in the MVP

- PostgreSQL persistence, HMAC-hashed keys, policy/usage/audit tables.
- Redis distributed rate limits and idempotency.
- Async workers for large SARIF, webhooks, callbacks.
- SSO/OIDC, per-key scopes, key rotation UI.
- Git provider webhook adapters and diff fetching.
- Jira/ServiceNow connectors, outbound HMAC webhooks.
- Customer billing/credit ledger APIs and invoice reconciliation.
- Streaming or SSE progress; current progress is a console animation while the synchronous request runs.
- Payload retention controls and object storage beyond ZDR.

### 16.3 Non-goals in the current phase

- Replacing scanners or a SIEM.
- Automatically applying patches.
- Auto-blocking a merge without a CI/integration decision.
- Claiming full vulnerability coverage.
- Multi-region upstream residency guarantees.
- Formal compliance certification.

### 16.4 Operational limits

| Limit | Default |
|---|---:|
| PR diff characters | 120,000 prompt budget (request accepts up to 2,000,000) |
| Files analyzed per PR | 60 |
| Per-file context | 30,000 characters |
| Caller context snippets | 16,000 characters |
| Alert batch | 200 default, 500 max |
| Alert prompt characters | 160,000 |
| SARIF results per request | 25 default, 100 max |
| Findings returned | 50 default, policy-capped |
| Tenant rate limit | 60 requests/minute |
| Initial completion budget | 8,000 tokens |
| Schema repair attempts | 1 |

---

## 17. Roadmap

### Phase 1 — Harden the product surface

- Persistent tenant/auth/session layer and SSO for the console.
- PostgreSQL adapters for keys, policies, usage, audit, approval events.
- Redis rate limits and idempotency for POST retries.
- Idempotency-Key support and request replay protection.
- Alert detail/ticket actions in the console.

### Phase 2 — Deepen the workflows

- Large SARIF batch jobs with progress/SSE and per-result callbacks.
- Git platform webhook adapter and PR annotations.
- Jira/ServiceNow issue creation and sync.
- Policy editing UI with validation and versioning.
- Approval/override workflow for blocked gates.
- Saved runs and tenant-scoped history.

### Phase 3 — Enterprise and government operations

- Billing APIs, credit ledger, quota enforcement, and chargeback reports.
- HMAC-keyed webhooks and audit export integrations.
- Role-based access, scoped keys, and key rotation UX.
- Data residency options and retention policies.
- Metrics/tracing dashboards and SLOs.
- Formal evaluation harness for precision/recall on labeled PR/finding sets.

### Phase 4 — Autonomous assistance (with human control)

- Patch suggestions validated in a sandbox.
- Suggested reviewer assignment based on ownership.
- Incident timeline enrichment from ticketing/chat.
- Detection-rule tuning feedback loop.
- Optional human-approved remediation actions.

---

## 18. Measuring value

AEGON should be evaluated as a decision layer, not by raw finding counts.

| Metric | Why it matters |
|---|---|
| **Gate precision** | Share of `block` verdicts that a reviewer agrees should block |
| **False-positive reduction** | Scanner findings closed or down-ranked with a documented reason |
| **Time-to-triage** | Median time from scanner finding to owner/priority |
| **Review cycle time** | PR time spent waiting for security review |
| **Patch acceptance rate** | Share of suggested patches accepted or lightly adapted |
| **Policy override rate** | How often humans override a block; high rates indicate tuning needed |
| **Cache hit rate** | Prompt/cache efficiency |
| **Token cost per analysis** | Unit economics by workflow |
| **Incident time-to-understanding** | Time from alert batch to a usable timeline/narrative |
| **Audit completeness** | Share of analyses with verdict, usage, and tenant metadata recorded |
| **ZDR coverage** | Share of sensitive analyses executed under ZDR |

### Evaluation questions

- Does the gate catch real regressions without drowning reviewers?
- Does triage reduce scanner backlog while preserving real issues?
- Does correlation group the right alerts and avoid fabricated incident narratives?
- Are outputs stable enough to automate ticket creation and CI logic?
- Is the data-handling posture acceptable to security, legal, and the upstream provider?
- Does the economics work at the expected volume (cache hits, thinking mode, diff size)?

---

## 19. FAQ

**Q: Is this just a wrapper around DeepSeek?**
No. The model call is one step. The product value is context slicing, sanitization, strict contracts, deterministic policy, tenant isolation, auditability, usage metering, and a usable console.

**Q: Does it replace my scanner?**
No. It consumes scanner output (including SARIF) and adds a decision layer. Keep scanners; use AEGON to prioritize and explain.

**Q: Can it block a pull request?**
It returns `block`. The CI step or integration must enforce it. The service itself does not have repository write access in the MVP.

**Q: Does it fetch my repository?**
Not in the current build. The caller sends the diff and optional context snippets. A Git adapter is the production target.

**Q: Can I use it without a DeepSeek key?**
Yes. `LLM_MODE=auto` falls back to a deterministic mock when no key is present. Responses and headers mark the mode so it is not confused with a real model verdict.

**Q: Which model is used?**
`deepseek-flash` at `https://api.deepseek.com`, served by DeepSeek-V4.1-Flash-1017. The endpoint/model are pinned by configuration.

**Q: Does it store my code or alerts?**
The MVP keeps requests in memory for the analysis and stores only metadata (no payload) in the audit ring; the console stores summaries in browser local storage. Production persistence is a target. ZDR mode is explicit about this.

**Q: Is ZDR guaranteed upstream?**
No. ZDR controls local handling and cache isolation. Review DeepSeek's provider-side retention terms for your jurisdiction/contract.

**Q: How are secrets protected?**
They are masked before the upstream call and restored only in the response. Audit metadata never includes them. Regex masking is best-effort and should be reviewed for your data.

**Q: Can I add custom rules or policies?**
Yes. Tenant policy profiles control blocking/warning severities, ignored categories, minimum confidence, max findings, and patch requirements. Scanner rules remain in the scanner; AEGON accepts their findings. Tenant-specific policy configuration is env-backed in the MVP and database-backed in production.

**Q: Does it support SARIF?**
Yes, `POST /v1/triage/sarif` accepts SARIF 2.1.0, extracts results, and triages up to the requested limit. Large-batch async processing is planned.

**Q: Does it support government tenants?**
It has government plan metadata, strict policy profiles, tenant-scoped audit, and ZDR options. It is not certified; production should add SSO, persistent tenancy, data-residency, and contract review.

**Q: What is the console built with?**
React 19, TypeScript, Vite, a custom CSS design system, and Lucide icons. It is served by FastAPI at `/app`.

---

## 20. Glossary

| Term | Meaning |
|---|---|
| **AEGON** | The security intelligence console brand in this project |
| **AEGON Security Engine** | The FastAPI service/package behind the console |
| **Tenant** | An isolated customer/organization identified by API key |
| **Policy profile** | Server-side rules that decide block/warn behavior |
| **Finding** | A security issue proposed by the model and normalized by the service |
| **Fingerprint** | Stable ID derived from location/category/evidence for deduplication |
| **Verdict** | Final policy decision: pass, warn, or block |
| **Triage** | Assessment of whether a scanner finding is real and how urgent it is |
| **SARIF** | Static Analysis Results Interchange Format |
| **Correlation** | Grouping related alerts into an incident and narrative |
| **ZDR** | Zero Data Retention; here, local payload non-persistence plus metadata-only audit |
| **Prompt caching** | DeepSeek's automatic reuse of matching prompt prefixes |
| **Cache hit tokens** | Prompt tokens served from the provider's cache |
| **Schema repair** | A follow-up model turn that returns corrected JSON after validation failure |
| **P0–P4** | Priority levels, P0 highest |
| **Mock mode** | Deterministic offline provider used when no upstream key is set |
| **MSSP** | Managed security service provider |
| **ATT&CK** | MITRE Adversarial Tactics, Techniques, and Common Knowledge framework |

---

## 21. Documentation index

| Document | What it covers |
|---|---|
| [README.md](README.md) | Setup, commands, endpoints, examples, project structure |
| [docs/architecture.md](docs/architecture.md) | Production architecture, lifecycle, data model, deployment |
| [docs/api.md](docs/api.md) | Endpoint contracts, fields, policies, limits, error codes |
| [docs/deepseek.md](docs/deepseek.md) | Official API specifics, JSON mode, thinking, caching, cost |
| [docs/schema.sql](docs/schema.sql) | Target PostgreSQL schema |
| [schemas/](schemas/) | Exported JSON Schema and OpenAPI |
| [examples/](examples/) | Runnable PR, triage, SARIF, and alert requests |
| [web/](web/) | React console source and build |
| [tests/](tests/) | Hermetic backend tests |
| [.env.example](.env.example) | Configuration reference |

---

### Closing thought

The hard part of security tooling is rarely generating another alert. It is making the alert **understandable, prioritized, consistent, and safe to act on** at the speed of the pipeline.

AEGON is designed to be that decision layer: close enough to the code and signal to be specific, structured enough to automate, and governed enough to trust in an enterprise or government environment.
