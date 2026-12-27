from services.gateway.app.circuit_breaker import (
    is_provider_available,
    record_provider_failure,
    provider_states
)

provider = "gemini"

print("Initially:", is_provider_available(provider))

for i in range(3):
    record_provider_failure(provider)
    print(f"After failure {i + 1}:", provider_states[provider]["state"])

print("Available after 3 failures:", is_provider_available(provider))