# AEGON — Handover

**Last updated:** 2026-12-16
**Project:** AEGON (formerly AEGIS)
**GitHub:** <https://github.com/24jov/AEGON> (public, `main`)
**Repository root:** the current workspace
**Brand rule:** user-facing name is **AEGON**. Python package is `aegon`. Distribution name is `aegon-security-engine`. Console package is `aegon-security-console`.
**Credit requirement:** every console footer must keep **“made by 24Jov”** linked to <https://github.com/24jov>.

---

## 1. Where things stand

AEGON is a working local MVP plus a redesigned, minimal, consumer-facing console. It has:

- Pre-merge code review (`POST /v1/pr-review`)
- Vulnerability triage for one finding (`POST /v1/triage/finding`)
- SARIF 2.1.0 extraction and triage (`POST /v1/triage/sarif`)
- Alert correlation (`POST /v1/alerts/correlate`)
- Metadata audit (`GET /v1/audit/events`)
- Tenant/runtime info (`GET /v1/me`)
- DeepSeek key verification (`POST /v1/account/deepseek/verify`)
- A minimal React console at `/app`
- Browser-supplied DeepSeek keys with per-request forwarding
- 44 hermetic backend tests; Ruff passes
- Production frontend build in `web/dist`

At handover, the local API can be running at <http://127.0.0.1:8080/app>. If it is not running, start it with the commands below.

**Current mode:** no `.env` and no `DEEPSEEK_API_KEY` are present. The server therefore starts in **Demo mode** using the deterministic mock provider. The console's **Add your DeepSeek API key** button makes it live without a server restart.

---

## 2. What changed most recently

1. **Brand renamed from AEGIS to AEGON everywhere**
   - Python package directory: `src/aegon/` (was `src/security_engine/`)
   - Imports: `aegon.*`
   - FastAPI module: `aegon.main:app`
   - FastAPI app name: `AEGON Security Engine`
   - Frontend package: `aegon-security-console`
   - Browser storage now uses `aegon.settings.v1` / `aegon.history.v1`
   - Old `aegis.*` localStorage keys are still read as a migration fallback and removed after the next save
   - Console footer credit added

2. **Consumer-facing minimal redesign**
   - Removed sidebar, command palette, telemetry panel, radar visual, risk gauge, staged-progress panel, and dashboard clutter
   - Replaced with top navigation: **Home, Review, Triage, Alerts, History**
   - Flat dark palette: `#0b0b0c` background, `#111112` surfaces, warm ivory accents
   - Simple loading states and horizontal risk bars
   - Options are collapsed under an **Options** disclosure
   - Mobile nav is a top dropdown; no off-canvas sidebar
   - All pages tested at 1440px and 390px with no horizontal overflow

3. **Bring-your-own DeepSeek key**
   - Persistent header button: **“Add your DeepSeek API key”**
   - Modal collects one key, verifies it, stores it in browser local storage
   - Key is sent on requests as `X-DeepSeek-API-Key`
   - `DeepSeekKeyModal` handles verification and removal
   - Backend builds a short-lived `DeepSeekClient` per request and closes it afterward
   - Per-request key overrides the server `DEEPSEEK_API_KEY` for that request
   - New verification endpoint reports invalid keys with `deepseek_auth_failed`

4. **Footer credit**
   - Global `AppShell` footer displays `© <year> AEGON` and **“made by 24Jov”**
   - Whole credit is linked to <https://github.com/24jov>
   - Do not remove or rename this credit without an explicit user request

5. **Docs**
   - [PRODUCT.md](PRODUCT.md) is the long-form product guide
   - [README.md](README.md) is the setup/operating overview
   - [docs/architecture.md](docs/architecture.md) is the production architecture
   - [docs/api.md](docs/api.md) has endpoint/header details including `X-DeepSeek-API-Key`
   - [docs/deepseek.md](docs/deepseek.md) covers the official API, JSON mode, thinking, caching, user keys
   - [docs/schema.sql](docs/schema.sql) is the target PostgreSQL schema

---

## 3. Run it

From the workspace root on Windows:

```powershell
.\scripts\run_local.cmd
```

The convenience scripts set `PYTHONPATH=src` and launch:

```text
uvicorn aegon.main:app --host 127.0.0.1 --port 8080
```

Open:

- Console: <http://127.0.0.1:8080/app>
- Swagger: <http://127.0.0.1:8080/docs>
- Health: <http://127.0.0.1:8080/healthz>
- Readiness: <http://127.0.0.1:8080/readyz>

The scripts are:

- `scripts/run_local.cmd` (recommended on Windows)
- `scripts/run_local.ps1`
- `scripts/run_local.sh`

### Frontend development

```powershell
cd web
npm install
npm run dev
```

Open <http://127.0.0.1:5173/app>. Vite proxies `/v1`, `/healthz`, and `/readyz` to `127.0.0.1:8080`.

### Production build

```powershell
npm --prefix web run build
```

The API serves `web/dist` at `/app` and `/` redirects there when the build exists. If the API was started before the first build, restart it.

### Live DeepSeek key options

**Option A — browser key (consumer path):** open `/app`, click **Add your DeepSeek API key**, paste a key from <https://platform.deepseek.com/api_keys>, click **Save key**.

**Option B — server key (shared deployment):**

```dotenv
DEEPSEEK_API_KEY=sk-your-real-key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
LLM_MODE=live
```

Then restart the API. `LLM_MODE=live` with no server key fails at startup by design. `LLM_MODE=auto` or `mock` keeps the server running for browser-key use.

---

## 4. Frontend map

| File | Purpose |
|---|---|
| `web/src/components/AppShell.tsx` | Header + page outlet + **global footer credit** + modal + toasts |
| `web/src/components/Header.tsx` | Brand, nav, persistent **Add your DeepSeek API key** button, mobile nav |
| `web/src/components/DeepSeekKeyModal.tsx` | Key entry, verification, remove key, collapsed connection details |
| `web/src/components/FindingCard.tsx` | Minimal finding card with evidence/fix/patch disclosures |
| `web/src/components/RiskMeter.tsx` | Horizontal risk bar |
| `web/src/components/DiffViewer.tsx` | Diff rendering |
| `web/src/components/CodeBlock.tsx` | Code display + copy |
| `web/src/components/EmptyState.tsx` | Simple empty states |
| `web/src/pages/OverviewPage.tsx` | **Home**: hero, three actions, recent runs |
| `web/src/pages/ReviewPage.tsx` | Pull-request review |
| `web/src/pages/TriagePage.tsx` | Finding triage |
| `web/src/pages/AlertsPage.tsx` | Alert correlation |
| `web/src/pages/AuditPage.tsx` | **History** |
| `web/src/state/AppContext.tsx` | Settings, connection, history, modal, toasts |
| `web/src/lib/storage.ts` | localStorage + legacy `aegis.*` migration |
| `web/src/api/client.ts` | Typed fetch client, tenant key and DeepSeek key headers |
| `web/src/styles.css` | All console styles (minimal dark system) |

### Design constraints from the user

- More consumer-facing; less technical dashboard feel
- **Minimal**
- **Dark colors**
- **Not** “AI futuristic” (no neon, glow, radar, sci-fi instrument panels)
- Keep the persistent **Add your DeepSeek API key** button
- Keep the footer credit exactly: **made by 24Jov** → <https://github.com/24jov>

Avoid reintroducing a sidebar, command palette, telemetry panels, or heavy dashboard chrome unless asked.

---

## 5. Backend map

| File | Purpose |
|---|---|
| `src/aegon/main.py` | App factory, static console serving, CORS, lifecycle |
| `src/aegon/api/deps.py` | Tenant auth, rate limits, `X-DeepSeek-API-Key` dependency |
| `src/aegon/api/v1/account.py` | `/v1/me`, `/v1/account/deepseek/verify` |
| `src/aegon/api/v1/pr_review.py` | PR review route |
| `src/aegon/api/v1/triage.py` | Triage + SARIF routes |
| `src/aegon/api/v1/alerts.py` | Alert correlation route |
| `src/aegon/api/v1/audit.py` | Audit list |
| `src/aegon/services/deepseek.py` | Official DeepSeek client; per-request key support; `verify_key()` |
| `src/aegon/services/analysis.py` | JSON parse + strict Pydantic validation + repair retry |
| `src/aegon/services/sanitizer.py` | Secret/PII masking and restoration |
| `src/aegon/services/diff.py` | Diff parsing and security-aware slicing |
| `src/aegon/services/pr_review.py` | Review orchestration + policy/risk |
| `src/aegon/services/triage.py` | Finding + SARIF orchestration |
| `src/aegon/services/alerts.py` | Alert correlation orchestration |
| `src/aegon/services/billing.py` | Token/cost estimate |
| `src/aegon/core/` | Settings, tenants, rate limit, audit, logging, middleware |

### Key header contract

- `X-API-Key` — tenant key (default local value: `sk-local-dev-change-me`)
- `X-DeepSeek-API-Key` — optional user/upstream key; overrides server key for that request
- `Authorization: Bearer ...` — alternative tenant auth
- Response headers include `X-LLM-Mode`, model name, token counts, cost, and request ID

`/v1/me`, analysis routes, and `/v1/account/deepseek/verify` understand the DeepSeek key header. `get_request_llm()` returns a temporary `DeepSeekClient` when the header is present; it is closed after the dependency yields.

---

## 6. Validation and known limits

### Verified at handover

- `44 passed` via `pytest`
- Ruff clean
- TypeScript clean
- `vite build` succeeds (`web/dist` current)
- Browser checks:
  - Home renders; button exactly says **Add your DeepSeek API key**
  - Key modal opens; advanced details are collapsed
  - Key error path shows: “DeepSeek rejected this key. Check it and try again.”
  - Mocked successful verification stores the key, closes the modal, marks header as connected, and shows “Using your DeepSeek key”
  - Sample review, triage, alert correlation, and history all render results
  - No JS runtime exceptions
  - 1440px and 390px layouts have no horizontal overflow
  - Mobile nav opens with five links
- `/v1/account/deepseek/verify` was tested against the real DeepSeek API with an invalid key and returned `deepseek_auth_failed`
- **No valid DeepSeek key was available**, so the full live model analysis was not exercised end-to-end. Server request shape and key routing are covered by tests.

### Limits / deliberately not done

- Tenant bootstrap, rate limits, and audit are still in-memory; PostgreSQL/Redis are documented targets only
- No SSO, scopes, ticket connectors, webhook adapters, or async workers yet
- No live CVE feed; dependency claims rely on supplied metadata
- Suggested patches are advisory and not executed
- The service returns a merge verdict; CI/integration must enforce it
- The mock provider is deterministic and heuristic, not a fallback model
- No real `DEEPSEEK_API_KEY` in the workspace; browser key is the consumer path
- Upstream provider-side ZDR/retention is not controlled by this app

---

## 7. Suggested next steps

1. **Persistent tenant/user data**: PostgreSQL adapters for tenants, key hashes, policies, usage, audit; Redis rate limits/idempotency.
2. **Real auth for the console**: sessions/SSO, tenant switching, per-user saved history.
3. **Live key success test**: run the key modal with a real DeepSeek key and validate a full review end-to-end.
4. **Large-batch SARIF**: async job + progress; current endpoint is bounded and synchronous.
5. **Integrations**: GitHub/GitLab webhook adapter, CI action, Jira issue creation.
6. **Streaming**: optional SSE for long analyses, while keeping the current simple loading states.
7. **Evaluation harness**: labeled PRs/findings to measure gate precision, false positives, and correlation quality.
8. **Billing**: use the existing usage/cost fields to build credits and invoices.

---

## 8. First 10 minutes for the next thread

1. Read `PRODUCT.md` for the product context and user-facing language.
2. Read this file, then `README.md`.
3. Check `git` status / workspace state (the workspace may not be a git repo).
4. Start the API and open `/app`.
5. Confirm the header button and footer credit still exist.
6. Run:
   ```powershell
   $env:PYTHONPATH = "src"
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\ruff.exe check src tests scripts
   npm --prefix web run build
   ```
7. Ask the user what to deepen next; do not reintroduce dashboard/AI-futuristic clutter unless requested.

---

## 9. Quick reference

| Item | Value |
|---|---|
| GitHub | https://github.com/24jov/AEGON |
| Default branch | `main` |
| Brand | AEGON |
| API package | `aegon` |
| API module | `aegon.main:app` |
| Python distribution | `aegon-security-engine` |
| Console package | `aegon-security-console` |
| Official DeepSeek base URL | `https://api.deepseek.com` |
| Model | `deepseek-flash` (DeepSeek-V4.1-Flash-1017) |
| Auth header | `X-API-Key` / Bearer |
| User DeepSeek key header | `X-DeepSeek-API-Key` |
| Verify endpoint | `POST /v1/account/deepseek/verify` |
| Console URL | `/app` |
| Credit | made by 24Jov → https://github.com/24jov |
| Tests | 44 passing |
| Frontend storage | `aegon.settings.v1`, `aegon.history.v1` (reads legacy `aegis.*`) |
| Product guide | `PRODUCT.md` |
