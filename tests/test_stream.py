
from services.gateway.app.providers.groq import generate_groq_stream
from services.gateway.app.schemas.chat import ChatMessage

messages = [
    ChatMessage(
        role="user",
        content="Explain an LLM gateway in three short sentences."
    )
]

stream = generate_groq_stream(messages)

print("Streaming started:\n")

for chunk in stream:
    if chunk.choices:
        content = chunk.choices[0].delta.content

        if content:
            print(content, end="", flush=True)

print("\n\nStreaming completed!")
