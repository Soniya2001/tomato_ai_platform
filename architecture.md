# Tomato AI Platform — Architecture

This document describes the runtime architecture, request flows, module responsibilities, security model, and cloud deployment topology of the **Tomato AI Platform** gateway (`services/gateway/app`).


---

## 1. System Context & Deployment Architecture

The gateway is a single **FastAPI** service packaged in a `python:3.11-slim` container and deployed to **Google Cloud Run** (`asia-south1`). External LLM providers are accessed over HTTPS, and provider credentials are injected at startup from **Google Secret Manager**.

```mermaid
flowchart LR
    Client["Client / Evaluator"] -->|HTTPS| CR["Cloud Run: tomato-ai-gateway<br/>(asia-south1, 1 CPU, 1 GiB, max-instances=1)"]
    CR -->|Secret env injection| SM["Google Secret Manager<br/>(GEMINI_API_KEY, GROQ_API_KEY)"]
    SA["Runtime Service Account<br/>tomato-ai-gateway-sa"] -.->|secretAccessor| SM
    CR -.->|Runs as| SA

    CR -->|Chat + Streaming + Tool Calling| Groq["Groq API<br/>(openai/gpt-oss-20b)"]
    CR -->|Chat Generation + Embeddings| Gemini["Google Gemini API<br/>(gemini-3.8-flash, gemini-embedding-001)"]
    CR -->|Structured stdout/stderr| Logs["Cloud Logging"]
```

### Runtime Configuration

| Layer | Setting |
| :--- | :--- |
| **Entrypoint** | `uvicorn services.gateway.app.main:app --host 0.0.0.0 --port ${PORT:-8080}` |
| **Container** | `python:3.11-slim`, non-root `appuser`, `PYTHONUNBUFFERED=1`, `PYTHONDONTWRITEBYTECODE=1` |
| **Cloud Run Project / Region** | `buildathon-504708` / `asia-south1` |
| **Scaling** | `max-instances=1` (preserves in-memory state consistency), `timeout=300s` |
| **Public Access** | `allUsers` → `roles/run.invoker` (application-level API key auth guards protected routes) |

---

## 2. Core Request Flow (`/v1/chat/completions`)

Every chat completion request passes through authentication, rate limiting, token budgeting, PII redaction, topic guardrails, semantic caching, provider failover, billing, and background tracing.

```mermaid
sequenceDiagram
    participant C as Client
    participant GW as FastAPI Gateway (main.py)
    participant GR as Guardrails (guardrails.py)
    participant SC as Semantic Cache (semantic_cache.py)
    participant CB as Circuit Breaker (circuit_breaker.py)
    participant P as Provider (Groq / Gemini)
    participant T as Refund Tools (refund_agent.py)
    participant B as Billing (billing.py)
    participant TR as Tracing (tracing.py)

    C->>GW: POST /v1/chat/completions (Bearer / X-API-Key)
    GW->>GW: Authenticate team API key
    GW->>GW: enforce_rate_limit (60s sliding RPM)
    GW->>GW: check_token_budget
    GW->>GR: validate_guardrails (redact PII + check blocked topics)
    alt Blocked topic detected
        GR-->>GW: ValueError
        GW-->>C: 400 Bad Request
    end

    alt No tools in request
        GW->>SC: get_cached_response (gemini-embedding-001)
        alt Cache HIT and not streaming
            SC-->>GW: Cached response
            GW-->>C: 200 OK (cache hit)
            GW-)TR: BackgroundTasks: record_trace (cache_hit=true, cost=0)
        end
    end

    GW->>GW: check_budget (remaining > 0)

    alt stream == true
        GW->>CB: is_provider_available("groq")
        GW->>P: generate_groq_stream
        P-->>GW: Token chunks
        GW-->>C: text/event-stream SSE chunks + [DONE]
    else Non-streaming
        loop Provider order (auto/groq: groq -> gemini, gemini: gemini -> groq)
            GW->>CB: is_provider_available(provider)
            opt EVAL_MODE and X-Tomato-Chaos matches
                GW->>CB: record_provider_failure(provider)
            end
            GW->>P: Call provider
            alt Tool calls returned (Groq)
                GW->>T: Execute up to 2 tool calls
                T-->>GW: Tool JSON results
                GW->>P: Follow-up Groq call with tool outputs
            end
            alt Success
                GW->>CB: record_provider_success(provider)
            else Failure
                GW->>CB: record_provider_failure(provider)
            end
        end
        GW->>B: calculate_cost (USD & INR)
        GW->>GW: ensure_budget_available, deduct_budget, deduct_tokens
        opt No tools in request
            GW->>SC: store_cached_response (gemini-embedding-001)
        end
        GW-->>C: 200 OK (OpenAI-compatible response)
        GW-)TR: BackgroundTasks: record_trace (cache_hit=false)
    end
```

> **Note:** On streaming requests (`stream: true`), the gateway currently routes directly to Groq, checks Groq's circuit breaker and chaos header, and emits OpenAI-style `chat.completion.chunk` SSE events terminated by `data: [DONE]`.

---

## 3. Component Breakdown

| Module | Responsibility | Key Details |
| :--- | :--- | :--- |
| `services/gateway/app/main.py` | FastAPI app, routing, auth dependency, orchestration | Exposes health, teams, chat completions, prompts, traces, dashboard, refund check, and `EVAL_MODE` endpoints |
| `services/gateway/app/config.py` | Configuration, model names, pricing table | Reads `EVAL_MODE`; defines `GEMINI_MODEL`, `GROQ_MODEL`, per-1M-token USD pricing, and `USD_TO_INR = 92.86` |
| `services/gateway/app/providers/groq.py` | Groq SDK wrapper | `generate_groq_response` (supports `tools`/`tool_choice`) and `generate_groq_stream` using `openai/gpt-oss-20b` |
| `services/gateway/app/providers/gemini.py` | Google GenAI SDK wrapper | Reuses a module-level `genai.Client` with `10000ms` HTTP timeout and `thinking_level="LOW"` on `gemini-3.8-flash` |
| `services/gateway/app/schemas/chat.py` | Chat request/response Pydantic models | OpenAI-compatible `ChatMessage`, `ChatTool`, `ChatCompletionRequest`, `ChatCompletionResponse` |
| `services/gateway/app/schemas/team.py` | Team & eval Pydantic models | `TeamCreate`, `TeamResponse`, `EvalTeamRequest` |
| `services/gateway/app/guardrails.py` | PII redaction & topic filtering | Regex redaction (`email`, `phone`, `aadhaar`, `pan`, `credit_card`) + case-insensitive blocked-topic matching |
| `services/gateway/app/semantic_cache.py` | Per-team semantic cache | Embeds prompts via `gemini-embedding-001`; cosine similarity threshold `0.90`; TTL `300s` |
| `services/gateway/app/circuit_breaker.py` | Provider fault isolation | `FAILURE_THRESHOLD = 3`, `RECOVERY_TIMEOUT = 120s`, states `CLOSED`/`OPEN`/`HALF_OPEN` |
| `services/gateway/app/billing.py` | Cost accounting | Computes `cost_usd` and `cost_inr`; bills Gemini `thinking_tokens` as output tokens |
| `services/gateway/app/refund_agent.py` | Mock order/refund domain logic | Orders `ORD1001`, `ORD1002`, `ORD1003`; 7-day delivery refund window; exposes tool helpers |
| `services/gateway/app/prompt_registry.py` | In-memory prompt versioning | Register versions, retrieve active/specific version, promote active version, compare two versions |
| `services/gateway/app/evaluation.py` | Prompt evaluation | Case-insensitive keyword matching across test cases; returns pass/fail breakdown and score % |
| `services/gateway/app/tracing.py` | Request observability | Records traces with UTC timestamps; computes `p50`/`p95` latency and error rate % |
| `services/gateway/app/mcp_server/server.py` | Standalone FastMCP analytics server | Exposes 6 analytics tools over gateway traces (*not yet mounted in `main.py`*) |
| `services/gateway/app/mcp_server/auth.py` | MCP bearer-token middleware | Constant-time (`hmac.compare_digest`) validation against `MCP_ACCESS_TOKEN` |

---

## 4. Provider Routing & Circuit Breaker

### Routing Order
- `preferred_provider = "auto"` or `"groq"` → `["groq", "gemini"]`
- `preferred_provider = "gemini"` → `["gemini", "groq"]`

### Circuit Breaker State Machine

```mermaid
stateDiagram-v2
    [*] --> CLOSED
    CLOSED --> CLOSED: success (reset failures = 0)
    CLOSED --> OPEN: failures >= 3
    OPEN --> HALF_OPEN: elapsed >= 120s
    HALF_OPEN --> CLOSED: success (reset failures = 0)
    HALF_OPEN --> OPEN: failure (re-open timer)
```

- When a provider's circuit is `OPEN`, the gateway skips it immediately and tries the fallback provider.
- If all providers are skipped or fail, the gateway responds with `502 Bad Gateway` (`"All configured providers are unavailable"`).

---

## 5. Guardrails & Semantic Caching

1. **Redaction before caching and inference:** `validate_guardrails` mutates `message.content` in place, replacing detected PII patterns with `[REDACTED:<TYPE>]` before constructing the cache key or invoking any LLM provider.
2. **Blocked-topic enforcement:** After redaction, messages are checked against the team's `blocked_topics` list; matches return `400 Bad Request`.
3. **Cache key & isolation:** The cache key combines `model`, `temperature`, and redacted `role: content` lines. Entries are strictly scoped by `team_id` so teams never read each other's cached responses.
4. **Bypass for tools:** Requests containing `tools` skip both cache lookup and cache storage to avoid serving stale tool decisions.
5. **Embedding dependency:** Semantic cache lookup calls `gemini-embedding-001` before provider dispatch, so `GEMINI_API_KEY` is required at startup and for cache operations even when Groq serves chat completions.

---

## 6. Tool Calling & Refund Agent

For non-streaming Groq calls returning `tool_calls`:
1. The gateway appends the assistant message (with `tool_calls`) to a local conversation copy.
2. Up to **2** tool calls are executed via `execute_refund_tool`:
   - `get_order_status(order_id)`
   - `check_refund(order_id)`
3. Tool outputs (or validation errors) are appended as `role: "tool"` messages with matching `tool_call_id`.
4. A second call is made to Groq to synthesize the final user-facing answer, and token counts from both calls are summed for billing.

---

## 7. Billing, Budgets & Rate Limiting

### Configured Model Pricing (USD per 1M tokens)

| Model | Input | Output |
| :--- | :---: | :---: |
| `gemini-3.8-flash` | `$0.75` | `$3.75` |
| `openai/gpt-oss-20b` | `$0.17` | `$0.36` |

- Conversion rate: `USD_TO_INR = 92.86`
- Gemini `thinking_tokens` are added to `completion_tokens` as billable output tokens.
- **Rate limiting:** 60-second sliding timestamp window per team (`429 Rate limit exceeded`).
- **Monetary budget:** Checked pre-call (`remaining <= 0` → `402`) and post-call (`cost > remaining` → `402`) before deducting from `team_spending`.
- **Token budget:** Checked pre-call and post-call (`used >= limit` → `429`) before adding to `team_token_usage`.

---

## 8. Security Architecture

- **Secrets Management:** `GEMINI_API_KEY` and `GROQ_API_KEY` are stored in Google Secret Manager and injected as environment variables into Cloud Run. Neither `.env` nor secret values enter Git or the container image (`.gitignore`, `.gcloudignore`, and explicit `COPY` rules in `Dockerfile`).
- **Least-Privilege Runtime Identity:** Cloud Run runs as `tomato-ai-gateway-sa@buildathon-504708.iam.gserviceaccount.com` with `roles/secretmanager.secretAccessor` scoped strictly to the two secret resources.
- **API Authentication:** Protected gateway endpoints require a valid team key (`tomato_<urlsafe-32>`) via `Authorization: Bearer <key>` or `X-API-Key`.
- **Evaluation Mode Controls:** `/api/eval/providers`, `/api/eval/team`, and the `X-Tomato-Chaos: fail-provider=<name>` header are active only when `EVAL_MODE=true`.
- **MCP Auth Middleware:** `MCPBearerAuthMiddleware` returns `503` if `MCP_ACCESS_TOKEN` is unset and `401` on invalid/missing tokens, using `hmac.compare_digest` to prevent timing attacks.

---

## 9. In-Memory State Map

All runtime state is currently stored in module-level Python data structures inside the single process:

| Store | Module | Purpose |
| :--- | :--- | :--- |
| `teams` | `main.py` | Team records & API keys indexed by `team_id` |
| `team_spending` | `main.py` | Cumulative INR spend per `team_id` |
| `team_token_usage` | `main.py` | Cumulative tokens per `team_id` |
| `request_timestamps` | `main.py` | Per-team timestamps for 60s RPM sliding window |
| `provider_states` | `circuit_breaker.py` | Failure count, state, and `opened_at` per provider |
| `semantic_cache` | `semantic_cache.py` | List of cached prompts, embeddings, responses, and timestamps |
| `traces` | `tracing.py` | Append-only request trace records |
| `prompt_registry`, `active_prompts` | `prompt_registry.py` | Prompt versions and active version pointers |
| `orders` | `refund_agent.py` | Static mock order database |

---

## 10. MCP Analytics Server (Standalone Module)

`services/gateway/app/mcp_server/` defines a `FastMCP("Tomato AI Platform")` server reading from `tracing.get_all_traces()` with six tools:

- `get_platform_summary`
- `get_team_spending`
- `get_top_spending_team`
- `get_provider_stats`
- `get_latency_metrics_tool`
- `get_cache_metrics`

It is currently **not mounted** inside `main.py`, and the `mcp` package is not yet listed in `requirements.txt`. Because `tracing.traces` is in-memory, mounting the MCP server inside the same FastAPI process (wrapped with `MCPBearerAuthMiddleware`) or backing traces with shared storage is required for it to read live gateway metrics.

---

## 11. Known Limitations & Production Roadmap

| Limitation | Impact | Recommended Upgrade |
| :--- | :--- | :--- |
| **In-memory state** | Lost on restart/redeploy; requires `max-instances=1` on Cloud Run | Move teams, billing, traces, prompts, and rate limits to Firestore / Cloud SQL / Redis |
| **Semantic cache embeds every non-tool request** | Adds a Gemini embedding round-trip and depends on `GEMINI_API_KEY` even on Groq-only paths | Make cache optional/configurable and reuse a singleton `genai.Client` in `semantic_cache.py` |
| **Streaming path is Groq-only & unbilled** | Does not fall back to Gemini, does not record traces, and does not deduct tokens/cost | Add streaming usage capture, post-stream trace/billing hooks, and Gemini streaming fallback |
| **`EVAL_MODE=true` in live deployment** | Exposes `/api/eval/*` and `X-Tomato-Chaos` for buildathon testing | Set `EVAL_MODE=false` after evaluation completes |
| **Transient Gemini `503` responses** | Handled by automatic failover to Groq | Keep failover enabled; optionally add retry with short backoff before tripping circuit breaker |
| **`guardrails.py` assumes `str` content** | `redact_pii(message.content)` raises if `content` is `None` | Guard with `if message.content:` before calling `redact_pii` and `.lower()` |
| **Prompt/refund routes lack team auth** | `/api/prompts/*` and `/api/refunds/check` are unauthenticated | Add `Depends(get_current_team)` and team-scoping if exposed beyond evaluation |
