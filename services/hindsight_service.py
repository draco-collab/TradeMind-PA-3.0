import os
from dotenv import load_dotenv
from hindsight_client import Hindsight

load_dotenv()

BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "trademind-pa")


def create_client():
    """Create an authenticated Hindsight Cloud client."""
    api_key = os.getenv("HINDSIGHT_API_KEY")
    base_url = os.getenv("HINDSIGHT_BASE_URL")

    if not api_key or not base_url:
        raise ValueError("Hindsight credentials are missing from .env")

    return Hindsight(
        base_url=base_url,
        api_key=api_key
    )


def retain_experience(experience, context="Simulated trading journal"):
    """Store a simulated trading experience in persistent memory."""
    client = create_client()

    try:
        client.retain(
            bank_id=BANK_ID,
            content=experience,
            context=context
        )
        return {
            "success": True,
            "message": "Experience stored successfully."
        }
    finally:
        client.close()


def recall_experiences(question):
    """Retrieve relevant previous experiences."""
    client = create_client()

    try:
        result = client.recall(
            bank_id=BANK_ID,
            query=question
        )

        return [
            {
                "text": memory.text,
                "type": getattr(memory, "type", "unknown")
            }
            for memory in result.results
        ]
    finally:
        client.close()


def reflect_on_experiences(question):
    """Generate a synthesis using Hindsight's memory."""
    client = create_client()

    try:
        result = client.reflect(
            bank_id=BANK_ID,
            query=question
        )

        return result.text
    finally:
        client.close()
