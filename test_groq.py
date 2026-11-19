
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise RuntimeError("GROQ_API_KEY is missing!")

client = OpenAI(
    api_key=api_key,
    base_url="https://api.groq.com/openai/v1",
    timeout=60.0
)

print("Connecting to Groq...")
print("Model: openai/gpt-oss-20b")

response = client.chat.completions.create(
    model="openai/gpt-oss-20b",
    messages=[
        {
            "role": "user",
            "content": "Hello! Explain what you can do in one sentence."
        }
    ],
    max_tokens=500
)

print("\n========== GROQ DEBUG ==========")

print("Model:", response.model)
print("Finish reason:", response.choices[0].finish_reason)

message = response.choices[0].message

print("Message:", message)
print("Content:", repr(message.content))
print("Reasoning:", repr(getattr(message, "reasoning", None)))

print("================================")

if message.content:
    print("\nGroq connection successful!")
    print("AI Response:", message.content)
else:
    print("\nGroq returned empty content. Check the debug output above.")
