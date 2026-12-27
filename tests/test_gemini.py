import os
import time
from dotenv import load_dotenv
from google import genai

load_dotenv()

print("1. Loading API key...", flush=True)

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("Gemini API key missing")

print("2. Creating Gemini client...", flush=True)

client = genai.Client(api_key=api_key)

print("3. Sending request to Gemini 3.8 Flash...", flush=True)

start = time.time()

response = client.models.generate_content(
    model="gemini-3.8-flash",
    contents="Say hello in one sentence."
)

print("4. Response received!", flush=True)
print("Time taken:", round(time.time() - start, 2), "seconds")
print(response.text)