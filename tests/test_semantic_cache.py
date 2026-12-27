from services.gateway.app.semantic_cache import generate_embedding
import math
import time
import os

from dotenv import load_dotenv
from google import genai

load_dotenv()

prompt = "Explain what an API is"

embedding = generate_embedding(prompt)

print("Embedding generated successfully!")
print("Vector length:", len(embedding))
print("First 5 values:", embedding[:5])
