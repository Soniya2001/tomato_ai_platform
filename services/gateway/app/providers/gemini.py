
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY is missing")

# Reuse one client instead of creating it for every request
client = genai.Client(
    api_key=api_key,
    http_options=types.HttpOptions(
        timeout=10000
    )
)


def generate_gemini_response(messages, temperature=0.7):

    system_messages = []
    conversation = []

    for message in messages:

        if message.role == "system":
            if message.content:
                system_messages.append(message.content)

        else:
            role = (
                "model"
                if message.role == "assistant"
                else "user"
            )

            conversation.append(
                types.Content(
                    role=role,
                    parts=[types.Part(text=message.content or "")]
                )
            )

    config = types.GenerateContentConfig(
        temperature=temperature,
        system_instruction="\n".join(system_messages) or None,
        thinking_config=types.ThinkingConfig(
            thinking_level="LOW"
        )
    )

    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=conversation,
        config=config
    )

    return response
