
import math
import time
import os
from google import genai

SIMILARITY_THRESHOLD = 0.90
CACHE_TTL_SECONDS = 300

# Stores cached prompts, embeddings and responses
semantic_cache = []


def cosine_similarity(vector_a, vector_b):
    dot_product = sum(
        a * b for a, b in zip(vector_a, vector_b)
    )

    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)



def generate_embedding(text):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing")

    client = genai.Client(api_key=api_key)

    response = client.models.embed_content(
        model="gemini-embedding-001",
        contents=text
    )

    return response.embeddings[0].values



def get_cached_response(team_id, prompt):
    now = time.time()

    # Remove expired entries
    semantic_cache[:] = [
        entry for entry in semantic_cache
        if now - entry["created_at"] < CACHE_TTL_SECONDS
    ]

    prompt_embedding = generate_embedding(prompt)

    for entry in semantic_cache:
        # Keep each team's cache isolated
        if entry["team_id"] != team_id:
            continue

        similarity = cosine_similarity(
            prompt_embedding,
            entry["embedding"]
        )

        print("Cache similarity:", round(similarity, 4))

        if similarity >= SIMILARITY_THRESHOLD:
            print("Semantic cache HIT!")
            return entry["response"]

    print("Semantic cache MISS!")
    return None


def store_cached_response(team_id, prompt, response):
    embedding = generate_embedding(prompt)

    semantic_cache.append({
        "team_id": team_id,
        "prompt": prompt,
        "embedding": embedding,
        "response": response,
        "created_at": time.time()
    })

    print("Response stored in semantic cache.")
