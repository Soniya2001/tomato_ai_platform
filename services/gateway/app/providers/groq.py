
import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()



def generate_groq_response(
    messages,
    temperature=0.7,
    tools=None,
    tool_choice=None
):
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise ValueError("GROQ_API_KEY is missing")

    client = Groq(api_key=api_key)

    formatted_messages = []

    for message in messages:
        item = {
            "role": message.role,
            "content": message.content
        }

        if message.tool_calls:
            item["tool_calls"] = message.tool_calls

        if message.tool_call_id:
            item["tool_call_id"] = message.tool_call_id

        formatted_messages.append(item)

    request_args = {
        "model": "openai/gpt-oss-20b",
        "messages": formatted_messages,
        "temperature": temperature
    }

    if tools:
        request_args["tools"] = [
            tool.model_dump(exclude_none=True)
            if hasattr(tool, "model_dump")
            else tool
            for tool in tools
        ]

    if tool_choice:
        request_args["tool_choice"] = tool_choice

    response = client.chat.completions.create(**request_args)

    usage = response.usage
    assistant = response.choices[0].message

    tool_calls = None

    if assistant.tool_calls:
        tool_calls = [
            tool_call.model_dump()
            for tool_call in assistant.tool_calls
        ]

    return {
        "content": assistant.content or "",
        "tool_calls": tool_calls,
        "finish_reason": response.choices[0].finish_reason,
        "model": response.model,
        "prompt_tokens": usage.prompt_tokens if usage else 0,
        "completion_tokens": usage.completion_tokens if usage else 0,
        "total_tokens": usage.total_tokens if usage else 0
    }


def generate_groq_stream(messages, temperature=0.7):

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise ValueError("GROQ_API_KEY is missing")

    client = Groq(api_key=api_key)

    formatted_messages = [
        {
            "role": message.role,
            "content": message.content or ""
        }
        for message in messages
    ]

    stream = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=formatted_messages,
        temperature=temperature,
        stream=True
    )

    return stream
