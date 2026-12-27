from services.gateway.app.prompt_registry import register_prompt
from services.gateway.app.evaluation import evaluate_prompt_outputs

register_prompt(
    "support_eval",
    "You are a helpful customer support assistant."
)

test_cases = [
    {
        "actual_output": "Your order has been shipped.",
        "expected_keyword": "shipped"
    },
    {
        "actual_output": "Your refund has been processed.",
        "expected_keyword": "refund"
    },
    {
        "actual_output": "Thank you for contacting us.",
        "expected_keyword": "cancelled"
    }
]

result = evaluate_prompt_outputs("support_eval", test_cases)

print(result)