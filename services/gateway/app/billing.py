
from .config import PRICING, USD_TO_INR


def calculate_cost(
    model,
    prompt_tokens,
    completion_tokens,
    thinking_tokens=0
):
    if model not in PRICING:
        raise ValueError(f"Pricing not configured for {model}")

    input_price = PRICING[model]["input"]
    output_price = PRICING[model]["output"]

    # Thinking tokens are billed as output tokens for Gemini.
    billable_output_tokens = completion_tokens + thinking_tokens

    input_cost = (prompt_tokens * input_price) / 1_000_000
    output_cost = (billable_output_tokens * output_price) / 1_000_000

    cost_usd = input_cost + output_cost
    cost_inr = cost_usd * USD_TO_INR

    return {
        "cost_usd": round(cost_usd, 8),
        "cost_inr": round(cost_inr, 6)
    }
