import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

def create_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("Gemini API key missing from .env")

    return genai.Client(
        api_key=api_key,
        http_options={"timeout": 30000}
    )

import time


def generate_response(question, memories=None):
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    client = create_gemini_client()

    memory_context = "\n".join(memories or [])

    prompt = f"""
You are TradeMind PA, an educational simulated-trading journal assistant.

Use retrieved memories as evidence.
Never invent past experiences or statistics.
Separate recorded facts from interpretations.
If evidence is missing, say so.
Do not give real-money trading instructions or guarantee results.

RETRIEVED MEMORIES:
{memory_context or "No relevant memories found."}

USER QUESTION:
{question}
"""

    try:
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=prompt
                )
                return response.text or "No response generated."

            except Exception as error:
                error_message = str(error)

                is_temporary = (
                    "503" in error_message
                    or "UNAVAILABLE" in error_message
                )

                if not is_temporary or attempt == 2:
                    raise

                time.sleep(2 ** (attempt + 1))

    finally:
        client.close()




