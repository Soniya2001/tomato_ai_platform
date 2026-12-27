import os
from dotenv import load_dotenv

load_dotenv()

EVAL_MODE = os.getenv("EVAL_MODE", "false").lower() == "true"


# Provider model names
GEMINI_MODEL = "gemini-3.8-flash"
GROQ_MODEL = "openai/gpt-oss-20b"

# Pricing in USD per 1 million tokens
PRICING = {
    GEMINI_MODEL: {
        "input": 0.75,
        "output": 3.75
    },
    GROQ_MODEL: {
        "input": 0.17,
        "output": 0.36
    }
}

# Approximate USD to INR conversion rate
USD_TO_INR = 92.86
