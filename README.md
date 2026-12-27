# Tomato AI Platform

Multi-team AI Gateway built with **FastAPI** and deployed to **Google Cloud Run**. It provides an OpenAI-compatible chat completions API with multi-provider routing (Groq & Gemini), automatic failover, streaming, tool calling, semantic caching, PII guardrails, cost/token billing, rate limiting, prompt versioning, and observability.

## Live Deployment

| Property | Value |
| :--- | :--- |
| **Service URL** | `https://tomato-ai-gateway-3szof4ofua-el.a.run.app` |
| **Swagger Docs** | `https://tomato-ai-gateway-3szof4ofua-el.a.run.app/docs` |
| **Health Check** | `https://tomato-ai-gateway-3szof4ofua-el.a.run.app/health` |
| **MCP Endpoint** | `https://tomato-ai-gateway-3szof4ofua-el.a.run.app/mcp` *(Bearer auth)* |
| **Current Revision** | `tomato-ai-gateway-00004-5xd` |
| **Platform** | Google Cloud Run (source deployment via Dockerfile) |
| **Project ID** | `buildathon-504708` |
| **Region** | `asia-south1` (Mumbai) |
| **Service Name** | `tomato-ai-gateway` |
| **Resources** | 1 CPU, 1 GiB memory, 300s timeout, `max-instances=1` |
| **Runtime SA** | `tomato-ai-gateway-sa@buildathon-504708.iam.gserviceaccount.com` |

## Architecture Overview

```text
Client / Refund Agent
        │
        ▼
  FastAPI Gateway (Cloud Run)
        │
        ├── Authentication (per-team API keys)
        ├── Rate Limits / Monetary & Token Budgets
        ├── PII Guardrails & Blocked Topics
        │
        ▼
  Semantic Cache (Gemini embeddings, per-team, 300s TTL)
        │
        ▼
  Preferred-Provider Router & Circuit Breaker
      /   \
   Groq   Gemini
      \   /
   Automatic Fallback
        │
        ▼
  Response + Token/Cost Usage
        │
        ▼
  Tracing / Metrics (in-memory)
        │
        ▼
  MCP Analytics Server (/mcp, Bearer auth)
```

For full sequence diagrams, state machines, and module details, see [architecture.md](architecture.md).

## Features

- **Multi-Team API Key Auth:** Create isolated teams with per-team API keys (`Authorization: Bearer <key>` or `X-API-Key`).
- **Preferred-Provider Routing & Automatic Fallback:** Routes between **Groq** (`openai/gpt-oss-20b`) and **Gemini** (`gemini-3.8-flash`) based on team `preferred_provider` (`auto`, `groq`, `gemini`) with automatic failover (no cost/latency/quality-policy routing or exponential backoff retries).
- **Circuit Breaker:** Tracks consecutive failures per provider (opens after 3 failures, enters half-open after 120s) and skips open providers.
- **OpenAI-Compatible Chat & Streaming:** Supports `/v1/chat/completions` for standard JSON responses; Server-Sent Events (SSE) streaming is currently supported through **Groq**.
- **Tool Calling & Refund Agent:** Supports OpenAI-style function calling for `get_order_status` and `check_refund` tools, plus a direct `/api/refunds/check` endpoint.
- **Semantic Caching:** Uses Gemini embeddings (`gemini-embedding-001`) with cosine similarity (`>= 0.90`) and a 300s TTL, isolated per team.
- **Guardrails:** Redacts PII (email, phone, Aadhaar, PAN, credit card) before cache lookup and provider calls, and enforces per-team blocked topics.
- **Billing, Budgets & Rate Limiting:** Calculates request costs in USD/INR (including Gemini thinking tokens), enforces monetary budgets, token budgets, and per-minute RPM limits.
- **Prompt Registry & Keyword Evaluation:** Version, list, promote, compare, and run keyword-based evaluation against expected keywords (not a multi-model benchmark).
- **Observability:** In-memory per-team request traces, latency percentiles (`p50`/`p95`), error rate, cache hit rate, and dashboard summary (reset on restart/redeploy).
- **Evaluation & Chaos Hooks:** Conditional `/api/eval/*` endpoints and `X-Tomato-Chaos` header controlled by `EVAL_MODE`.
- **MCP Analytics Server:** Integrated `FastMCP` server mounted under `/mcp` exposing platform/team/provider/latency/cache analytics tools with Streamable HTTP transport, bearer-token authentication (`MCP_ACCESS_TOKEN`), and DNS rebinding protection.

## Project Structure

```text
tomato_ai_platform/
├── Dockerfile                    # Python 3.11-slim container image for Cloud Run
├── .gcloudignore                 # Excludes .env, .git, .venv, caches, docs, and tests
├── .gitignore                    # Excludes .env, .venv, and Python caches
├── .env.example                  # Safe environment variable placeholders
├── requirements.txt              # Pinned runtime dependencies (includes mcp==1.23.1)
├── pyproject.toml                # Project metadata & dependencies (Python 3.11)
├── README.md
├── architecture.md
│
├── services/
│   └── gateway/
│       └── app/
│           ├── main.py           # FastAPI app, routes, and /mcp mount
│           ├── billing.py        # USD/INR cost calculation
│           ├── config.py         # Environment config, model names, pricing
│           ├── circuit_breaker.py
│           ├── evaluation.py     # Keyword-based prompt evaluation
│           ├── guardrails.py     # PII redaction & blocked-topic checks
│           ├── prompt_registry.py
│           ├── refund_agent.py   # Mock order lookup & refund eligibility
│           ├── semantic_cache.py # Gemini embedding semantic cache
│           ├── tracing.py        # In-memory request traces & latency metrics
│           ├── providers/
│           │   ├── gemini.py
│           │   └── groq.py
│           ├── schemas/
│           │   ├── chat.py
│           │   └── team.py
│           └── mcp_server/       # FastMCP analytics server (mounted at /mcp)
│               ├── auth.py       # Bearer token middleware (MCP_ACCESS_TOKEN)
│               └── server.py     # 6 MCP analytics tools + DNS rebinding protection
│
└── tests/
    ├── test_budget.py
    ├── test_circuit_breaker.py
    ├── test_evaluation.py
    ├── test_gemini.py
    ├── test_groq.py
    ├── test_guardrails.py
    ├── test_prompt_registry.py
    ├── test_redaction.py
    ├── test_refund_agent.py
    ├── test_semantic_cache.py
    ├── test_stream.py
    ├── test_tool_calling.py
    └── testing_billing.py
```

## API Endpoints

### Public / Health
- `GET /` — Welcome message
- `GET /health` — Service health check
- `GET /docs` — Interactive OpenAPI / Swagger documentation

### Teams & Authentication
- `POST /api/teams` — Create a team and generate a `tomato_...` API key
- `GET /api/me` *(auth)* — Verify API key and return current team details
- `GET /api/teams` *(auth)* — List teams (keys omitted)

### Chat Completions
- `POST /v1/chat/completions` *(auth)* — OpenAI-compatible chat completions (supports `stream: true`, `tools`, `tool_choice`, and `X-Tomato-Chaos` when `EVAL_MODE=true`)

### Prompts & Evaluation
- `POST /api/prompts` — Register a new prompt version
- `GET /api/prompts` — List registered prompts and version counts
- `GET /api/prompts/{name}` — Retrieve active or specific prompt version
- `POST /api/prompts/{name}/evaluate` — Evaluate prompt outputs against expected keywords
- `POST /api/prompts/{name}/promote` — Promote a specific prompt version as active
- `GET /api/prompts/{name}/compare` — Compare two versions of a prompt

### Observability & Refunds
- `GET /api/traces` *(auth)* — Get traces for the authenticated team
- `GET /api/traces/all` *(auth)* — Alias returning traces for the authenticated team
- `GET /api/dashboard/summary` *(auth)* — Aggregated requests, errors, `p50`/`p95` latency, cache hit rate, tokens, and cost
- `POST /api/refunds/check` — Check refund eligibility for a mock order (`ORD1001`, `ORD1002`, `ORD1003`)

### Buildathon Evaluation Hooks (`EVAL_MODE=true`)
- `GET /api/eval/providers` — List configured providers (`["gemini", "groq"]`)
- `POST /api/eval/team` — Create an evaluation team with custom `rpm`, `budget_inr`, `token_budget`, and `blocked_topics`

## Environment Variables

Copy `.env.example` to `.env` for local development (never commit `.env`):

| Variable | Required | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Yes (at startup) | Google Gemini API key (used for Gemini generation and semantic cache embeddings) |
| `GROQ_API_KEY` | Yes | Groq API key (used for Groq chat completions, streaming, and tool calling) |
| `EVAL_MODE` | No (default `false`) | Set to `true` to enable `/api/eval/*` endpoints and `X-Tomato-Chaos` header |
| `PORT` | No (default `8080`) | HTTP port (automatically injected by Cloud Run) |
| `MCP_ACCESS_TOKEN` | Yes (for `/mcp`) | Bearer token required by `MCPBearerAuthMiddleware` |
| `MCP_ALLOWED_HOST` | Cloud Run | Deployed hostname allowed by FastMCP DNS rebinding protection |

## Local Development

```powershell
# Python 3.11 recommended
pip install -r requirements.txt

# Configure local environment
Copy-Item .env.example .env
# Fill in GEMINI_API_KEY, GROQ_API_KEY, and EVAL_MODE in .env

# Run the FastAPI server
uvicorn services.gateway.app.main:app --host 0.0.0.0 --port 8080 --reload
```

### Quick Verification

```powershell
# Health check
curl.exe https://tomato-ai-gateway-3szof4ofua-el.a.run.app/health

# Create a team (store api_key securely; avoid logging it)
curl.exe -X POST https://tomato-ai-gateway-3szof4ofua-el.a.run.app/api/teams `
  -H "Content-Type: application/json" `
  -d '{"name":"Demo Team","budget":50,"rpm":30}'

# Chat completion
curl.exe -X POST https://tomato-ai-gateway-3szof4ofua-el.a.run.app/v1/chat/completions `
  -H "Authorization: Bearer YOUR_TEAM_API_KEY" `
  -H "Content-Type: application/json" `
  -d '{"model":"auto","messages":[{"role":"user","content":"Hello!"}]}'
```

## Cloud Run Deployment

Provider API keys and the MCP token are stored in **Google Secret Manager** (`GEMINI_API_KEY`, `GROQ_API_KEY`, and `MCP_ACCESS_TOKEN`) and mounted into the container at runtime. Never pass secrets in source files or CLI arguments.

### Redeploy Future Changes

```powershell
gcloud run deploy tomato-ai-gateway `
  --source . `
  --project buildathon-504708 `
  --region asia-south1 `
  --service-account tomato-ai-gateway-sa@buildathon-504708.iam.gserviceaccount.com `
  --memory 1Gi `
  --cpu 1 `
  --timeout 300 `
  --max-instances 1 `
  --allow-unauthenticated `
  --set-env-vars "EVAL_MODE=true,MCP_ALLOWED_HOST=tomato-ai-gateway-3szof4ofua-el.a.run.app" `
  --set-secrets "GEMINI_API_KEY=GEMINI_API_KEY:latest,GROQ_API_KEY=GROQ_API_KEY:latest,MCP_ACCESS_TOKEN=MCP_ACCESS_TOKEN:latest" `
  --quiet
```

### Rotate Secrets

```powershell
# Pipe new secret values via stdin (do not put keys in CLI arguments)
gcloud secrets versions add GEMINI_API_KEY --data-file=- --project=buildathon-504708
gcloud secrets versions add GROQ_API_KEY --data-file=- --project=buildathon-504708

# Roll a new revision to pick up :latest
gcloud run services update tomato-ai-gateway `
  --region=asia-south1 `
  --project=buildathon-504708 `
  --update-env-vars="EVAL_MODE=true"
```

### View Logs

```powershell
gcloud run services logs read tomato-ai-gateway `
  --project=buildathon-504708 `
  --region=asia-south1 `
  --limit=50
```

## MCP Analytics Server

Tomato AI includes an authenticated Model Context Protocol (MCP) analytics server built with FastMCP.

It exposes six tools:
- `get_platform_summary` — Platform-wide request and performance metrics.
- `get_team_spending` — Spending and token usage by team.
- `get_top_spending_team` — Highest-spending team.
- `get_provider_stats` — Provider-level request and cost statistics.
- `get_latency_metrics_tool` — Latency percentiles and error rates.
- `get_cache_metrics` — Semantic cache hit and miss statistics.

The MCP server uses Streamable HTTP transport, bearer-token authentication, and DNS rebinding protection. It is integrated with the FastAPI application under `/mcp`.

## Known Limitations

- **In-memory state:** Teams, spending, token usage, rate limits, traces, prompt registry, circuit breaker state, and semantic cache live in process memory. Cloud Run is pinned to `--max-instances=1` to avoid split-brain state; container restarts or redeploys reset state. Use persistent storage (e.g., Firestore, Redis, or Cloud SQL) before multi-instance scaling.
- **Evaluation mode enabled:** The live deployment runs with `EVAL_MODE=true` for buildathon testing. Set `EVAL_MODE=false` after evaluation to disable `/api/eval/*` and `X-Tomato-Chaos`.
- **Upstream Gemini availability:** Transient `503 UNAVAILABLE` responses from `gemini-3.8-flash` are handled automatically by failing over to Groq.
- **Short reasoning-model streams:** Very short prompts on `openai/gpt-oss-20b` may emit only a stop chunk and `[DONE]` if tokens are consumed internally; standard prompts stream content chunks normally.
