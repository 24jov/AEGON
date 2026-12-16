# Runnable examples

All files use the local development key from `.env.example`:

```text
X-API-Key: sk-local-dev-change-me
```

| File | Endpoint |
|---|---|
| `pr_review_request.json` | `POST /v1/pr-review` |
| `triage_finding_request.json` | `POST /v1/triage/finding` |
| `sarif_request.json` | `POST /v1/triage/sarif` |
| `alerts_correlate_request.json` | `POST /v1/alerts/correlate` |

`sample.diff` is the diff embedded in `pr_review_request.json`. It includes deliberately dangerous code, a hard-coded API key, an email, and a private IP so you can see findings and redaction behavior.

## PowerShell

```powershell
curl.exe -X POST "http://127.0.0.1:8080/v1/pr-review" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: sk-local-dev-change-me" `
  --data-binary "@examples/pr_review_request.json"
```

## bash

```bash
curl -sS -X POST "http://127.0.0.1:8080/v1/pr-review" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: sk-local-dev-change-me" \
  --data-binary "@examples/pr_review_request.json" | jq
```

Without `DEEPSEEK_API_KEY` the deterministic offline provider responds with `runtime.mode: "mock"`. With a live key and `LLM_MODE=live` (or `auto`), the official DeepSeek API is used.
