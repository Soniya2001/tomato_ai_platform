import re


# Common PII patterns
PII_PATTERNS = {
    "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    "phone": r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)",
    "aadhaar": r"(?<!\d)(?:\d{4}[\s-]?){2}\d{4}(?!\d)",
    "pan": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    "credit_card": r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"
}


def detect_pii(text: str):
    detected = []

    for pii_type, pattern in PII_PATTERNS.items():
        if re.search(pattern, text, re.IGNORECASE):
            detected.append(pii_type)

    return detected


def redact_pii(text: str):
    for pii_type, pattern in PII_PATTERNS.items():
        text = re.sub(
            pattern,
            f"[REDACTED:{pii_type.upper()}]",
            text,
            flags=re.IGNORECASE
        )

    return text


def check_blocked_topics(messages, blocked_topics):
    blocked_topics = [
        topic.lower().strip()
        for topic in blocked_topics
        if topic.strip()
    ]

    for message in messages:
        content = message.content.lower()

        for topic in blocked_topics:
            if topic in content:
                return topic

    return None


def validate_guardrails(messages, blocked_topics):
    # Redact PII before sending messages to providers
    for message in messages:
        message.content = redact_pii(message.content)

    # Continue checking blocked topics
    blocked_topic = check_blocked_topics(
        messages,
        blocked_topics
    )

    if blocked_topic:
        raise ValueError(
            f"Topic '{blocked_topic}' is blocked for this team"
        )

    return True