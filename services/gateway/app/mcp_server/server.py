
import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from ..tracing import (
    get_all_traces,
    get_latency_metrics,
    get_error_rate,
)

# Keep local development hosts and explicitly allow the deployed host.
allowed_hosts = [
    "localhost:*",
    "127.0.0.1:*",
    "[::1]:*",
]

allowed_origins = [
    "http://localhost:*",
    "http://127.0.0.1:*",
    "http://[::1]:*",
]

cloud_run_host = os.getenv("MCP_ALLOWED_HOST", "").strip()

if cloud_run_host:
    allowed_hosts.extend([
        cloud_run_host,
        f"{cloud_run_host}:*",
    ])
    allowed_origins.append(f"https://{cloud_run_host}")

mcp = FastMCP(
    "Tomato AI Platform",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    ),
)


@mcp.tool()
def get_platform_summary() -> dict:
    """Return overall Tomato AI platform usage and performance metrics."""
    traces = get_all_traces()

    total = len(traces)
    successful = sum(1 for t in traces if t.get("status") == "success")
    failed = total - successful
    cache_hits = sum(1 for t in traces if t.get("cache_hit"))

    total_tokens = sum(t.get("total_tokens", 0) for t in traces)
    total_cost = sum(t.get("cost_inr", 0) for t in traces)

    return {
        "total_requests": total,
        "successful_requests": successful,
        "failed_requests": failed,
        "error_rate_percent": get_error_rate(traces),
        "total_tokens": total_tokens,
        "total_cost_inr": round(total_cost, 6),
        "cache_hits": cache_hits,
        "cache_hit_rate_percent": round(
            cache_hits / total * 100, 2
        ) if total else 0,
        **get_latency_metrics(traces),
    }


@mcp.tool()
def get_team_spending() -> list:
    """Return spending, token usage and request counts grouped by team."""
    traces = get_all_traces()
    teams = {}

    for trace in traces:
        team_id = trace.get("team_id", "unknown")

        if team_id not in teams:
            teams[team_id] = {
                "team_id": team_id,
                "requests": 0,
                "total_tokens": 0,
                "total_cost_inr": 0,
            }

        teams[team_id]["requests"] += 1
        teams[team_id]["total_tokens"] += trace.get("total_tokens", 0)
        teams[team_id]["total_cost_inr"] += trace.get("cost_inr", 0)

    results = list(teams.values())

    for team in results:
        team["total_cost_inr"] = round(team["total_cost_inr"], 6)

    return sorted(
        results,
        key=lambda x: x["total_cost_inr"],
        reverse=True,
    )


@mcp.tool()
def get_top_spending_team() -> dict:
    """Return the team with the highest recorded spending."""
    teams = get_team_spending()

    if not teams:
        return {
            "message": "No recorded team spending is available yet."
        }

    return teams[0]


@mcp.tool()
def get_provider_stats() -> list:
    """Return request, token, cost and failure statistics by provider."""
    traces = get_all_traces()
    providers = {}

    for trace in traces:
        provider = trace.get("provider", "unknown")

        if provider not in providers:
            providers[provider] = {
                "provider": provider,
                "requests": 0,
                "total_tokens": 0,
                "total_cost_inr": 0,
                "failures": 0,
            }

        stats = providers[provider]
        stats["requests"] += 1
        stats["total_tokens"] += trace.get("total_tokens", 0)
        stats["total_cost_inr"] += trace.get("cost_inr", 0)

        if trace.get("status") != "success":
            stats["failures"] += 1

    results = list(providers.values())

    for provider in results:
        provider["total_cost_inr"] = round(
            provider["total_cost_inr"], 6
        )

    return results


@mcp.tool()
def get_latency_metrics_tool() -> dict:
    """Return platform latency percentiles and error rate."""
    traces = get_all_traces()

    return {
        **get_latency_metrics(traces),
        "error_rate_percent": get_error_rate(traces),
        "sample_count": len(traces),
    }


@mcp.tool()
def get_cache_metrics() -> dict:
    """Return semantic cache hit and miss statistics."""
    traces = get_all_traces()

    total = len(traces)
    hits = sum(1 for t in traces if t.get("cache_hit"))
    misses = total - hits

    return {
        "total_requests": total,
        "cache_hits": hits,
        "cache_misses": misses,
        "cache_hit_rate_percent": round(
            hits / total * 100, 2
        ) if total else 0,
    }


if __name__ == "__main__":
    mcp.run()
