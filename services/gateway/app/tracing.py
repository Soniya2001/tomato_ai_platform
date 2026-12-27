
from datetime import datetime, timezone
import statistics

traces = []


def record_trace(
    team_id: str,
    request_id: str,
    provider: str,
    model: str,
    duration_ms: float,
    cost_inr: float,
    total_tokens: int,
    cache_hit: bool,
    status: str
):
    trace = {
        "team_id": team_id,
        "request_id": request_id,
        "provider": provider,
        "model": model,
        "duration_ms": round(duration_ms, 2),
        "cost_inr": cost_inr,
        "total_tokens": total_tokens,
        "cache_hit": cache_hit,
        "status": status,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    traces.append(trace)
    return trace


def get_all_traces():
    return traces


def get_team_traces(team_id: str):
    return [
        trace for trace in traces
        if trace["team_id"] == team_id
    ]


def get_latency_metrics(team_traces=None):
    selected = traces if team_traces is None else team_traces

    latencies = sorted(
        trace["duration_ms"] for trace in selected
    )

    if not latencies:
        return {
            "p50_latency_ms": 0,
            "p95_latency_ms": 0
        }

    return {
        "p50_latency_ms": round(statistics.median(latencies), 2),
        "p95_latency_ms": round(
            latencies[min(
                len(latencies) - 1,
                int(len(latencies) * 0.95)
            )],
            2
        )
    }


def get_error_rate(team_traces=None):
    selected = traces if team_traces is None else team_traces

    if not selected:
        return 0

    failures = sum(
        1 for trace in selected
        if trace["status"] != "success"
    )

    return round(failures / len(selected) * 100, 2)
