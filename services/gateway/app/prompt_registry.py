
from datetime import datetime


prompt_registry = {}
active_prompts = {}


def register_prompt(name: str, content: str):
    if not name.strip() or not content.strip():
        raise ValueError("Prompt name and content cannot be empty")

    if name not in prompt_registry:
        prompt_registry[name] = []

    version = len(prompt_registry[name]) + 1

    prompt = {
        "name": name,
        "version": version,
        "content": content,
        "created_at": datetime.utcnow().isoformat()
    }

    prompt_registry[name].append(prompt)

    if name not in active_prompts:
        active_prompts[name] = version

    return prompt


def get_prompt(name: str, version: int = None):
    versions = prompt_registry.get(name)

    if not versions:
        return None

    if version is None:
        version = active_prompts.get(name, versions[-1]["version"])

    for prompt in versions:
        if prompt["version"] == version:
            return prompt

    return None


def list_prompts():
    return {
        name: len(versions)
        for name, versions in prompt_registry.items()
    }


def promote_prompt(name: str, version: int):
    prompt = get_prompt(name, version)

    if prompt is None:
        return None

    active_prompts[name] = version

    return {
        "name": name,
        "active_version": version,
        "status": "promoted"
    }


def compare_prompts(name: str, version_a: int, version_b: int):
    prompt_a = get_prompt(name, version_a)
    prompt_b = get_prompt(name, version_b)

    if prompt_a is None or prompt_b is None:
        return None

    return {
        "name": name,
        "version_a": prompt_a,
        "version_b": prompt_b,
        "identical": prompt_a["content"] == prompt_b["content"]
    }
