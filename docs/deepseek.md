# DeepSeek integration notes

This service deliberately targets the official DeepSeek API, not a reseller or the Void API.

| Setting | Value |
|---|---|
| Base URL | `https://api.deepseek.com` |
| OpenAI-compatible path | `/chat/completions` |
| Auth | `Authorization: Bearer $DEEPSEEK_API_KEY` (server) or a per-request user key |
| Model | `deepseek-flash` |
| Model version | DeepSeek-V4.1-Flash-1017 |
| JSON output | `response_format: {"type": "json_object"}` |
| Thinking toggle | `extra_body.thinking.type = "enabled" \| "disabled"` |
| Thinking effort | `reasoning_effort = "low" \| "high" \| "max"` |
| Context cache | Automatic; usage exposes `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens` |

Implementation: [`src/aegon/services/deepseek.py`](../src/aegon/services/deepseek.py).

## Why the configuration validator pins the endpoint

`Settings` rejects a base URL whose host is not `api.deepseek.com` unless `ALLOW_CUSTOM_DEEPSEEK_BASE_URL=true`. That prevents a deployment from accidentally switching to a different “OpenAI-compatible” vendor and silently changing model behavior or data handling. It also pins `DEEPSEEK_MODEL=deepseek-flash`.

The OpenAI SDK receives:

```python
AsyncOpenAI(
    api_key=settings.deepseek_api_key.get_secret_value(),
    base_url=settings.deepseek_base_url,   # https://api.deepseek.com
    timeout=settings.deepseek_timeout_seconds,
    max_retries=settings.deepseek_max_retries,
)
```

### Bring your own key

The console can operate with the user's own DeepSeek key:

1. The user clicks **Add your DeepSeek API key** and pastes a key.
2. The console verifies it with `POST /v1/account/deepseek/verify` (Models endpoint, no inference tokens).
3. The key is stored only in browser local storage.
4. Each request sends `X-DeepSeek-API-Key`.
5. The API constructs a short-lived `DeepSeekClient` for that request and closes it afterwards.

The per-request key overrides the server's `DEEPSEEK_API_KEY` for that request and is never logged or persisted. This makes the app usable without a server-side key, while preserving the env-key option for shared deployments. If the key is absent, the server-configured provider (live or mock) is used.

The official base URL does not need `/v1`. The SDK appends `/chat/completions`.

## Chat completion body

```json
{
  "model": "deepseek-flash",
  "messages": [
    {"role": "system", "content": "<static rules + JSON schema>"},
    {"role": "user", "content": "<variable diff, finding, or alert batch>"}
  ],
  "response_format": {"type": "json_object"},
  "reasoning_effort": "high",
  "max_tokens": 8000,
  "extra_body": {
    "thinking": {"type": "enabled"},
    "user_id": "tenant_<hash>"
  }
}
```

For non-thinking calls the service also sets `temperature: 0.0` for stable high-volume triage. DeepSeek documents that temperature is ignored in thinking mode; the service omits it there. `top_p` is left at the model default because `deepseek-flash` fixes it to 1.0 outside thinking mode.

## Structured output

DeepSeek JSON Output guarantees a syntactically valid JSON object, but it does not enforce *our* schema. DeepSeek’s request API supports `response_format.type = "json_object"`, not `json_schema`, so the service does three things:

1. Places the exact output contract (field names, enums, nullability) in the static system prompt.
2. Parses the response and validates it with a strict Pydantic model (`extra="forbid"`).
3. On a validation error, sends a second turn containing only the schema errors (paths/types/messages, never the original payload) and asks for a complete corrected object.

This is implemented in [`services/analysis.py`](../src/aegon/services/analysis.py). The retry count is `LLM_SCHEMA_RETRIES` (default `1`). If both attempts fail, the API returns HTTP 502 with code `deepseek_schema_invalid` and machine-readable error paths.

DeepSeek JSON Output can return only spaces when it cannot recognize JSON; the DeepSeek client treats a blank content string as `deepseek_empty_json` rather than passing it to the validator. A `finish_reason="length"` response is retried with a doubled token budget up to 384K.

## Thinking mode

The service maps request options as follows:

| Task | Default | Typical use |
|---|---|---|
| PR review | enabled / high | Multi-step reachability and auth-boundary reasoning |
| Triage | disabled / low | High-volume scanner noise filtering |
| Alert correlation | enabled / high | Entity/time correlation and attack narrative |

Every request can override:

```json
{
  "options": {
    "thinking": "disabled",
    "reasoning_effort": "low"
  }
}
```

`thinking` accepts `auto`, `enabled`, `disabled`. `auto` follows the task default. `reasoning_effort` accepts `low`, `high`, `max`, matching the official API. The response reports the resolved values in `runtime.thinking` and `runtime.reasoning_effort`. Chain-of-thought is not returned to API callers; only `usage.reasoning_tokens` is exposed.

## Prefix caching

DeepSeek context caching is automatic and best-effort. A cache hit requires a fully matching cache prefix unit, and the service does not control cache eviction.

The prompt layout is designed for cache reuse:

```text
SYSTEM (identical per task, first):
  role
  security rules
  severity/confidence rubric
  exact JSON schema
  output constraints
USER (variable):
  task marker
  tenant policy / limits
  metadata
  diff or finding or alert batch
  context snippets
```

Static system prompts live in [`src/aegon/prompts/`](../src/aegon/prompts/). Do not inject tenant names, timestamps, request IDs, or policy text into the system prompt: doing so fragments the cacheable prefix. Policy and request metadata belong in the user message.

`user_id` is set to `tenant_<hash>` for cache isolation and scheduling. This avoids sharing a KV cache across tenants. In `zdr=true`, the service appends a request suffix (`tenant_<hash>_<request-id-prefix>`) so cross-request cache reuse is intentionally reduced; expect higher cache-miss cost in ZDR mode.

## Usage and cost

DeepSeek returns:

```json
{
  "usage": {
    "prompt_tokens": 1200,
    "completion_tokens": 350,
    "total_tokens": 1550,
    "prompt_cache_hit_tokens": 800,
    "prompt_cache_miss_tokens": 400
  }
}
```

The service exposes these counts, plus `credits` (total tokens / 1,000) and `usage.upstream_cost_usd`. The cost is calculated from the configured Flash rate card:

| Item | Peak USD / 1M tokens | Off-peak |
|---|---:|---:|
| Input cache hit | 0.006 | 0.003 |
| Input cache miss | 0.30 | 0.15 |
| Output | 1.20 | 0.60 |

Peak is 01:00–04:00 and 06:00–10:00 UTC on weekdays, except Chinese public holidays. The holiday exception is not encoded in the local estimate. Override rates with `PRICE_*` settings if DeepSeek changes pricing. Treat this as an upstream cost estimate, not a customer invoice; commercial markup/credits belong to the billing service.

## Error handling and retries

| Condition | Behavior |
|---|---|
| Connection / DNS / timeout | SDK retries up to `DEEPSEEK_MAX_RETRIES`, then 503/504 `deepseek_*` |
| Upstream 429 | SDK retry, then 503 `deepseek_rate_limited` |
| Invalid key | 503 `deepseek_auth_failed` (key never logged or returned) |
| Upstream 5xx | 502 `deepseek_unavailable` with upstream status |
| Invalid/truncated JSON | one schema/truncation repair, then 502 |
| Content filter | 502 `deepseek_content_filtered` |

The service does not retry a semantic failure (for example, a well-formed response with an implausible finding). Policy suppression and location validation are deterministic post-processing steps.

## Data handling

- Only sanitized prompt text is sent to DeepSeek.
- The sanitizer replaces secrets, emails, private IPs, SSNs, payment-card numbers, JWTs, bearer tokens, and common provider keys with stable placeholders such as `[[EMAIL_1]]`.
- The placeholder map exists only for the duration of the request. It is not stored in the audit log.
- `data_handling.zdr=true` means: no local payload persistence, metadata-only audit, per-request cache isolation. It does not override DeepSeek’s provider-side retention terms; enterprise/government deployments should review those separately.

## Official documentation

- [Your First API Call](https://api-docs.deepseek.com/)
- [Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing/)
- [Thinking Mode](https://api-docs.deepseek.com/guides/thinking_mode/)
- [JSON Output](https://api-docs.deepseek.com/guides/json_mode/)
- [Context Caching](https://api-docs.deepseek.com/guides/kv_cache/)
- [Rate Limit & Isolation](https://api-docs.deepseek.com/quick_start/rate_limit/)
- [Chat Completions API](https://api-docs.deepseek.com/api/create-chat-completion/)
