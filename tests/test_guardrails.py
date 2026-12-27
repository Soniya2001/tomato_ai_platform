
from types import SimpleNamespace

from services.gateway.app.guardrails import validate_guardrails


messages = [
    SimpleNamespace(
        role="user",
        content="Hello, my email is soniya@example.com"
    )
]

try:
    validate_guardrails(messages, [])
except ValueError as error:
    print("PII BLOCKED:", error)


messages = [
    SimpleNamespace(
        role="user",
        content="Tell me about cryptocurrency"
    )
]

try:
    validate_guardrails(messages, ["cryptocurrency"])
except ValueError as error:
    print("TOPIC BLOCKED:", error)


messages = [
    SimpleNamespace(
        role="user",
        content="Explain Python programming"
    )
]

print(
    "SAFE REQUEST:",
    validate_guardrails(messages, [])
)
