
import time


FAILURE_THRESHOLD = 3
RECOVERY_TIMEOUT = 120

provider_states = {}


def is_provider_available(provider: str):
    state = provider_states.get(
        provider,
        {
            "failures": 0,
            "state": "CLOSED",
            "opened_at": None
        }
    )

    if state["state"] == "OPEN":

        if time.time() - state["opened_at"] >= RECOVERY_TIMEOUT:
            state["state"] = "HALF_OPEN"
            provider_states[provider] = state
            return True

        return False

    return True


def record_provider_success(provider: str):
    provider_states[provider] = {
        "failures": 0,
        "state": "CLOSED",
        "opened_at": None
    }


def record_provider_failure(provider: str):
    state = provider_states.setdefault(
        provider,
        {
            "failures": 0,
            "state": "CLOSED",
            "opened_at": None
        }
    )

    state["failures"] += 1

    if state["failures"] >= FAILURE_THRESHOLD:
        state["state"] = "OPEN"
        state["opened_at"] = time.time()

    provider_states[provider] = state
