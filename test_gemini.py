
import os
import time
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env")

client = genai.Client(api_key=api_key)

for attempt in range(1, 4):
    try:
        print(f"Connecting to Gemini... Attempt {attempt}")

        response = client.models.generate_content(
            model=model,
            contents="Hello! Introduce yourself as the AI assistant of MelodyMind."
        )

        print("\nGemini Response:")
        print(response.text)
        print("\nGemini connection successful!")
        break

    except Exception as e:
        print(f"Attempt {attempt} failed: {e}")

        if attempt < 3:
            print("Retrying in 10 seconds...")
            time.sleep(10)
        else:
            print("Gemini is still unavailable. Try again later.")
