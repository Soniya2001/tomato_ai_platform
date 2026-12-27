from fastapi import (
    FastAPI, Depends, HTTPException, Header,
    BackgroundTasks, Request
)
from contextlib import asynccontextmanager

from .mcp_server.server import mcp
from .mcp_server.auth import MCPBearerAuthMiddleware
from fastapi.responses import StreamingResponse
import json
from .billing import calculate_cost
from services.gateway.app.providers.groq import (
    generate_groq_response,
    generate_groq_stream
)
from services.gateway.app.providers.gemini import generate_gemini_response
from .config import EVAL_MODE
from .guardrails import validate_guardrails
from services.gateway.app.schemas.team import(
    TeamCreate,
    TeamResponse,
    EvalTeamRequest
)
from services.gateway.app.schemas.chat import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage
)
from .circuit_breaker import (
    is_provider_available,
    record_provider_success,
    record_provider_failure
)
from .semantic_cache import (
    get_cached_response,
    store_cached_response
)
from .evaluation import evaluate_prompt_outputs
from .tracing import (
    record_trace,
    get_all_traces,
    get_team_traces,
    get_latency_metrics,
    get_error_rate
)

from .refund_agent import (
    process_refund,
    RefundRequest,
    get_order_status_tool,
    check_refund_tool
)
from .prompt_registry import (
    register_prompt,
    get_prompt,
    list_prompts,
    promote_prompt,
    compare_prompts
)
import secrets
import uuid
import time

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Tomato AI Platform",
    description="Multi Team API Gateway",
    version="1.0.0",
    lifespan=lifespan
)

mcp_http_app = mcp.streamable_http_app()
protected_mcp_app = MCPBearerAuthMiddleware(mcp_http_app)


REFUND_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order_status",
            "description": "Retrieve the details and status of an order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"}
                },
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_refund",
            "description": "Check whether an order qualifies for a refund.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"}
                },
                "required": ["order_id"]
            }
        }
    }
]



def execute_refund_tool(tool_name: str, arguments: dict):
    order_id = arguments.get("order_id")

    if not isinstance(order_id, str) or not order_id.strip():
        raise ValueError("A valid order_id is required")

    if tool_name == "get_order_status":
        return get_order_status_tool(order_id)

    if tool_name == "check_refund":
        return check_refund_tool(order_id)

    raise ValueError(f"Unsupported tool: {tool_name}")



teams={}
team_spending = {}
team_token_usage = {}
request_timestamps = {}

@app.get("/")
def home():
    return{
        "message":"Welcome to Tomato AI Platform"
    }

@app.get("/health")
def health_check():
    return{
        "status":"healthy",
        "service":"Tomato AI Gateway"
    }

@app.post(
    "/api/teams",
    response_model=TeamResponse,
    status_code=201
)
def create_team(team: TeamCreate):
    team_id=str(uuid.uuid4())
    api_key="tomato_"+ secrets.token_urlsafe(32)

    team_details={
        "team_id":team_id,
        "name":team.name,
        "budget":team.budget,
        "rpm":team.rpm,
        "token_budget": team.token_budget,
        "preferred_provider": team.preferred_provider,
        "api_key":api_key,
        "blocked_topics": team.blocked_topics
    }

    teams[team_id]=team_details
    team_spending[team_id] = 0.0
    team_token_usage[team_id] = 0
    return team_details

def get_current_team(
    authorization: str | None = Header(
        default=None,
        alias="Authorization"
    ),
    x_api_key: str | None = Header(
        default=None,
        alias="X-API-Key"
    )
):
    api_key = None

    if authorization and authorization.startswith("Bearer "):
        api_key = authorization.split(" ", 1)[1].strip()

    elif x_api_key:
        api_key = x_api_key

    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Missing API key"
        )

    for team in teams.values():
        if team["api_key"] == api_key:
            return team

    raise HTTPException(
        status_code=401,
        detail="Invalid API key"
    )

@app.get("/api/me")
def get_my_team(
    current_team: dict = Depends(get_current_team)
):
    return {
        "message": "Authentication successful",
        "team": {
            "team_id": current_team["team_id"],
            "name": current_team["name"],
            "budget": current_team["budget"],
            "rpm": current_team["rpm"]
        }
    }



@app.get("/api/teams")
def get_all_teams(
    current_team: dict = Depends(get_current_team)
):
    return {
        "total_teams": len(teams),
        "teams": [
            {
                "team_id": team["team_id"],
                "name": team["name"],
                "budget": team["budget"],
                "rpm": team["rpm"],
                "preferred_provider": team["preferred_provider"]
            }
            for team in teams.values()
        ]
    }


def check_budget(current_team: dict):

    team_id = current_team["team_id"]
    budget = current_team["budget"]

    spent = team_spending.get(team_id, 0.0)

    remaining = budget - spent

    if remaining <= 0:
        raise HTTPException(
            status_code=402,
            detail="Team budget exhausted"
        )

    return remaining

def deduct_budget(current_team: dict, cost: float):

    team_id = current_team["team_id"]

    team_spending[team_id] = (
        team_spending.get(team_id, 0.0) + cost
    )

    return team_spending[team_id]


def check_token_budget(current_team: dict, requested_tokens: int = 0):
    team_id = current_team["team_id"]
    limit = current_team.get("token_budget", 100000)
    used = team_token_usage.get(team_id, 0)

    if used >= limit:
        raise HTTPException(
            status_code=429,
            detail="Team token budget exhausted"
        )


def deduct_tokens(current_team: dict, tokens: int):
    team_id = current_team["team_id"]
    team_token_usage[team_id] = (
        team_token_usage.get(team_id, 0) + tokens
    )


def ensure_budget_available(current_team: dict, cost: float):

    remaining = check_budget(current_team)

    if cost > remaining:
        raise HTTPException(
            status_code=402,
            detail="Insufficient budget for this request"
        )


def get_provider_order(current_team: dict):
    preferred_provider = current_team.get(
        "preferred_provider", "auto"
    )

    if preferred_provider == "gemini":
        return ["gemini", "groq"]

    # Groq first for auto and groq preferences
    return ["groq", "gemini"]



@app.post(
    "/v1/chat/completions",
    response_model=ChatCompletionResponse
)
def chat_completion(
    request: ChatCompletionRequest,
    background_tasks: BackgroundTasks,
    current_team: dict = Depends(get_current_team),
    x_tomato_chaos: str | None = Header(
        default=None,
        alias="X-Tomato-Chaos"
    )
):
    start_time = time.time()
    enforce_rate_limit(current_team)
    check_token_budget(current_team)

    try:
        # M5: Validate PII and blocked topics before cache lookup
        try:
            validate_guardrails(
                request.messages,
                current_team.get("blocked_topics", [])
            )
        except ValueError as error:
            raise HTTPException(
                status_code=400,
                detail=str(error)
            )
        
        # Build cache key only after PII redaction
        prompt = (
            f"model:{request.model};"
            f"temperature:{request.temperature}\n"
            + "\n".join(
                f"{message.role}: {message.content}"
                for message in request.messages
            )
        )

        # M4: Semantic cache lookup (skip requests containing tools)
        cached_response = None
        if not request.tools:
            cached_response = get_cached_response(
                current_team["team_id"],
                prompt
            )

        if cached_response is not None and not request.stream:

            response_data = {
                "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                "object": "chat.completion",
                "model": cached_response["model"],
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": cached_response["content"]
                    },
                    "finish_reason": "stop"
                }],
                "usage": cached_response["usage"]
            }

            background_tasks.add_task(
                record_trace,
                current_team["team_id"],
                response_data["id"],
                "semantic_cache",
                cached_response["model"],
                (time.time() - start_time) * 1000,
                0.0,
                cached_response["usage"]["total_tokens"],
                True,
                "success"
            )

            return response_data

        # Only check budget when a provider call is needed
        check_budget(current_team)

        # M1: OpenAI-compatible Groq streaming
        if request.stream:
            if not is_provider_available("groq"):
                raise HTTPException(
                    status_code=503,
                    detail="Groq streaming provider is unavailable"
                )

            if EVAL_MODE and x_tomato_chaos == "fail-provider=groq":
                raise HTTPException(
                    status_code=502,
                    detail="Groq streaming provider failure simulated"
                )

            stream = generate_groq_stream(
                messages=request.messages,
                temperature=request.temperature
            )

            stream_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"

            def generate_sse():
                try:
                    for chunk in stream:
                        if not chunk.choices:
                            continue

                        delta = chunk.choices[0].delta
                        content = delta.content

                        if content:
                            data = {
                                "id": stream_id,
                                "object": "chat.completion.chunk",
                                "model": "openai/gpt-oss-20b",
                                "choices": [{
                                    "index": 0,
                                    "delta": {"content": content},
                                    "finish_reason": None
                                }]
                            }

                            yield f"data: {json.dumps(data)}\n\n"

                    final_chunk = {
                        "id": stream_id,
                        "object": "chat.completion.chunk",
                        "model": "openai/gpt-oss-20b",
                        "choices": [{
                            "index": 0,
                            "delta": {},
                            "finish_reason": "stop"
                        }]
                    }

                    yield f"data: {json.dumps(final_chunk)}\n\n"
                    yield "data: [DONE]\n\n"

                except Exception as error:
                    print("Streaming error:", repr(error))
                    error_data = {
                        "error": {
                            "message": "Streaming provider failed",
                            "type": "server_error"
                        }
                    }
                    yield f"data: {json.dumps(error_data)}\n\n"

            return StreamingResponse(
                generate_sse(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no"
                }
            )

        print("Provider order:", get_provider_order(current_team))

        # PRIMARY: Gemini

        provider_order = get_provider_order(current_team)

        assistant_message = ""
        prompt_tokens = 0
        assistant_tool_calls = None
        completion_tokens = 0
        thinking_tokens = 0
        total_tokens = 0
        selected_model = ""

        last_error = None

        for provider in provider_order:
            # Skip providers whose circuit is OPEN
            if not is_provider_available(provider):
                print(f"{provider} circuit is OPEN. Skipping...")
                continue


            try:
                if (
                    EVAL_MODE
                    and x_tomato_chaos == f"fail-provider={provider}"
                ):
                    raise RuntimeError(
                        f"Chaos test: simulated {provider} failure"
                    )
                if provider == "gemini":
                    response = generate_gemini_response(
                        messages=request.messages,
                        temperature=request.temperature
                    )

                    assistant_message = response.text or ""
                    usage = getattr(response, "usage_metadata", None)

                    prompt_tokens = getattr(
                        usage, "prompt_token_count", 0
                    ) or 0

                    completion_tokens = getattr(
                        usage, "candidates_token_count", 0
                    ) or 0

                    thinking_tokens = getattr(
                        usage, "thoughts_token_count", 0
                    ) or 0

                    total_tokens = getattr(
                        usage, "total_token_count", 0
                    ) or 0

                    selected_model = (
                        getattr(response, "model_version", None)
                        or "gemini-3.8-flash"
                    )

                                
                elif provider == "groq":
                    groq_response = generate_groq_response(
                        messages=request.messages,
                        temperature=request.temperature,
                        tools=request.tools,
                        tool_choice=request.tool_choice
                    )

                    assistant_message = groq_response["content"]
                    assistant_tool_calls = groq_response["tool_calls"]

                    print("DEBUG tool_choice:", request.tool_choice)
                    print("DEBUG tools sent:", request.tools)
                    print("DEBUG tool_calls returned:", assistant_tool_calls)

                    prompt_tokens = groq_response["prompt_tokens"]
                    completion_tokens = groq_response["completion_tokens"]
                    thinking_tokens = 0
                    total_tokens = groq_response["total_tokens"]
                    selected_model = groq_response["model"]

                    # Execute requested tools, then ask Groq for a final answer.
                    if assistant_tool_calls:
                        conversation = list(request.messages)

                        conversation.append(
                            ChatMessage(
                                role="assistant",
                                content=assistant_message,
                                tool_calls=assistant_tool_calls
                            )
                        )

                        for tool_call in assistant_tool_calls[:2]:
                            function_name = tool_call["function"]["name"]

                            try:
                                arguments = json.loads(
                                    tool_call["function"]["arguments"]
                                )

                                tool_result = execute_refund_tool(
                                    function_name,
                                    arguments
                                )

                            except (ValueError, TypeError, KeyError) as error:
                                tool_result = {
                                    "error": str(error)
                                }

                            conversation.append(
                                ChatMessage(
                                    role="tool",
                                    tool_call_id=tool_call["id"],
                                    content=json.dumps(tool_result)
                                )
                            )

                        final_response = generate_groq_response(
                            messages=conversation,
                            temperature=request.temperature
                        )

                        assistant_message = final_response["content"]
                        assistant_tool_calls = final_response["tool_calls"]

                        prompt_tokens += final_response["prompt_tokens"]
                        completion_tokens += final_response["completion_tokens"]
                        total_tokens += final_response["total_tokens"]


                record_provider_success(provider)
                selected_provider = provider

                print("Selected provider:", provider)
                break

            except Exception as provider_error:
                print(f"{provider} failed:", repr(provider_error))

                record_provider_failure(provider)
                last_error = provider_error

        else:
            raise HTTPException(
                status_code=502,
                detail="All configured providers are unavailable"
            )
        
        check_token_budget(current_team, total_tokens)
        
        # Calculate actual request cost
        cost = calculate_cost(
            model=selected_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            thinking_tokens=thinking_tokens
        )

        # Check whether the team can afford this request
        ensure_budget_available(
            current_team,
            cost["cost_inr"]
        )

        # Deduct cost from team's budget
        total_spent = deduct_budget(
            current_team,
            cost["cost_inr"]
        )
        deduct_tokens(current_team, total_tokens)

        print("Request cost:", cost)
        print("Total team spending:", total_spent)

        # OPENAI-COMPATIBLE RESPONSE
        response_data = {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "model": selected_model,
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": assistant_message,
                    "tool_calls": assistant_tool_calls
                },
                "finish_reason": (
                    "tool_calls" if assistant_tool_calls else "stop"
                )
            }],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "thinking_tokens": thinking_tokens,
                "total_tokens": total_tokens
            }
        }
        if not request.tools:
            store_cached_response(
                current_team["team_id"],
                prompt,
                {
                    "model": selected_model,
                    "content": assistant_message,
                    "usage": response_data["usage"]
                }
            )
        background_tasks.add_task(
            record_trace,
            current_team["team_id"],
            response_data["id"],
            selected_provider,
            selected_model,
            (time.time() - start_time) * 1000,
            cost["cost_inr"],
            total_tokens,
            False,
            "success"
        )

        return response_data

    except HTTPException:
        raise

    except Exception as e:
        print("Chat completion failed:", repr(e))

        raise HTTPException(
            status_code=502,
            detail="All AI providers are currently unavailable"
        )

def enforce_rate_limit(current_team: dict):

    team_id = current_team["team_id"]
    rpm_limit = current_team["rpm"]

    current_time = time.time()

    # Get this team's previous request timestamps
    timestamps = request_timestamps.get(team_id, [])

    # Keep only requests made within the last 60 seconds
    recent_requests = [
        timestamp
        for timestamp in timestamps
        if current_time - timestamp < 60
    ]

    # Check whether the team exceeded its RPM
    if len(recent_requests) >= rpm_limit:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Try again later."
        )

    # Record this request
    recent_requests.append(current_time)

    request_timestamps[team_id] = recent_requests

@app.get("/api/eval/providers")
def get_eval_providers():
    if not EVAL_MODE:
        raise HTTPException(status_code=404, detail="Not found")

    return {
        "providers": ["gemini", "groq"]
    }


@app.post("/api/eval/team")
def create_eval_team(payload: EvalTeamRequest):
    if not EVAL_MODE:
        raise HTTPException(status_code=404, detail="Not found")

    team_id = str(uuid.uuid4())
    api_key = "tomato_" + secrets.token_urlsafe(32)

    team_details = {
        "team_id": team_id,
        "name": "Evaluation Team",
        "budget": payload.budget_inr or 100.0,
        "rpm": payload.rpm or 60,
        "token_budget": payload.token_budget or 100000,
        "api_key": api_key,
        "blocked_topics": payload.blocked_topics or [],
        "preferred_provider": "auto"
    }

    teams[team_id] = team_details
    team_spending[team_id] = 0.0
    team_token_usage[team_id] = 0

    return {
        "api_key": api_key
    }


@app.post("/api/prompts")
def create_prompt(
    name: str,
    content: str
):
    try:
        return register_prompt(name, content)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@app.get("/api/prompts")
def get_all_prompts():
    return list_prompts()


@app.get("/api/prompts/{name}")
def retrieve_prompt(
    name: str,
    version: int | None = None
):
    prompt = get_prompt(name, version)

    if prompt is None:
        raise HTTPException(
            status_code=404,
            detail="Prompt not found"
        )

    return prompt

@app.post("/api/prompts/{name}/evaluate")
def evaluate_registered_prompt(
    name: str,
    test_cases: list[dict]
):
    try:
        return evaluate_prompt_outputs(name, test_cases)

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

@app.get("/api/traces")
def get_traces(
    current_team: dict = Depends(get_current_team)
):
    return get_team_traces(current_team["team_id"])


@app.get("/api/traces/all")
def get_all_request_traces(
    current_team: dict = Depends(get_current_team)
):
    return get_team_traces(current_team["team_id"])


@app.get("/api/dashboard/summary")
def dashboard_summary(
    current_team: dict = Depends(get_current_team)
):
    team_traces = get_team_traces(
        current_team["team_id"]
    )

    total_requests = len(team_traces)

    cache_hits = sum(
        1 for trace in team_traces
        if trace["cache_hit"]
    )

    total_cost = sum(
        trace["cost_inr"]
        for trace in team_traces
    )

    total_tokens = sum(
        trace["total_tokens"]
        for trace in team_traces
    )

    successful_requests = sum(
        1 for trace in team_traces
        if trace["status"] == "success"
    )

    latency_metrics = get_latency_metrics(team_traces)
    error_rate = get_error_rate(team_traces)

    return {
        "total_requests": total_requests,
        "successful_requests": successful_requests,
        "failed_requests": total_requests - successful_requests,
        "error_rate_percent": error_rate,
        "p50_latency_ms": latency_metrics["p50_latency_ms"],
        "p95_latency_ms": latency_metrics["p95_latency_ms"],
        "cache_hits": cache_hits,
        "cache_hit_rate": round(
            cache_hits / total_requests * 100, 2
        ) if total_requests else 0,
        "total_cost_inr": round(total_cost, 6),
        "total_tokens": total_tokens
    }

@app.post("/api/refunds/check")
def check_refund(request: RefundRequest):
    return process_refund(request.order_id)



@app.post("/api/prompts/{name}/promote")
def promote_registered_prompt(
    name: str,
    version: int
):
    result = promote_prompt(name, version)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Prompt version not found"
        )

    return result


@app.get("/api/prompts/{name}/compare")
def compare_registered_prompts(
    name: str,
    version_a: int,
    version_b: int
):
    result = compare_prompts(name, version_a, version_b)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="One or both prompt versions not found"
        )

    return result

# Mount authenticated MCP server.
# Its internal endpoint is /mcp.
app.mount("/", protected_mcp_app)
