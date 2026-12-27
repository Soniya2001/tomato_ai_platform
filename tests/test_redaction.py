from services.gateway.app.guardrails import (
    detect_pii,
    redact_pii
)

sample = """
Email: soniya@example.com
Phone: 9876543210
Aadhaar: 1234 5678 9012
PAN: ABCDE1234F
"""

print("Detected:", detect_pii(sample))
print("\nRedacted:")
print(redact_pii(sample))