from services.gateway.app.prompt_registry import (
    register_prompt,
    get_prompt,
    list_prompts
)

first = register_prompt(
    "customer_support",
    "You are a helpful customer support assistant."
)

second = register_prompt(
    "customer_support",
    "You are a concise and helpful customer support assistant."
)

print("First version:", first)
print("Second version:", second)

print("Latest prompt:", get_prompt("customer_support"))
print("Version 1:", get_prompt("customer_support", 1))

print("All prompts:", list_prompts())