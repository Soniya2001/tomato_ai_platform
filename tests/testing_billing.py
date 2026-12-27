
from services.gateway.app.billing import calculate_cost

# Test Gemini
gemini_cost = calculate_cost(
    model="gemini-3.8-flash",
    prompt_tokens=1000,
    completion_tokens=500,
    thinking_tokens=200
)

print("Gemini cost:", gemini_cost)

# Test Groq
groq_cost = calculate_cost(
    model="openai/gpt-oss-20b",
    prompt_tokens=1000,
    completion_tokens=500
)

print("Groq cost:", groq_cost)
