
from services.gateway.app.providers.groq import generate_groq_response
from services.gateway.app.schemas.chat import ChatMessage, ChatTool

tools = [
    ChatTool(
        type="function",
        function={
            "name": "get_order_status",
            "description": "Get the status of a customer order",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "The order ID"
                    }
                },
                "required": ["order_id"]
            }
        }
    )
]

messages = [
    ChatMessage(
        role="user",
        content="Check the status of order ORD1001 using the get_order_status function."
    )
]

response = generate_groq_response(
    messages=messages,
    tools=tools,
    tool_choice="auto"
)

print("Response:", response["content"])
print("Tool calls:", response["tool_calls"])
print("Finish reason:", response["finish_reason"])
print("Model:", response["model"])
