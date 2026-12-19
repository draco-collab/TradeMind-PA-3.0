import os
import re
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

# google-genai HttpOptions.timeout expects milliseconds (120_000 ms = 120 seconds).
DEFAULT_GEMINI_TIMEOUT_MS = 120_000
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
MAX_RETRIES = 2
_RETRY_DELAYS_SECONDS = (2, 4)
_PLACEHOLDER_MODEL_VALUES = frozenset(
    {
        "your_supported_gemini_model",
        "your_gemini_model",
        "your_model",
        "your_model_name",
        "gemini_model",
        "placeholder",
        "changeme",
        "todo",
        "none",
        "null",
    }
)


def _is_placeholder_model_name(name: str) -> bool:
    """Return True if a configured model string looks like an unedited template placeholder."""
    lowered = name.strip().lower()
    if not lowered:
        return False
    if lowered.startswith("models/"):
        lowered = lowered[len("models/"):].strip()
        if not lowered:
            return True
    if lowered in _PLACEHOLDER_MODEL_VALUES:
        return True
    if lowered.startswith("your_") or (lowered.startswith("<") and lowered.endswith(">")):
        return True
    return False


def get_gemini_model(model: str | None = None) -> str:
    """Resolve active Gemini model from override, GEMINI_MODEL env var, or shared default, rejecting placeholders."""
    resolved = model if model is not None else os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    cleaned = str(resolved or "").strip()
    if not cleaned:
        return DEFAULT_GEMINI_MODEL
    if _is_placeholder_model_name(cleaned):
        raise ValueError(
            f"Invalid GEMINI_MODEL configuration ('{cleaned}'): placeholder value rejected. "
            "Set GEMINI_MODEL in .env to a verified Gemini model ID."
        )
    return cleaned


def create_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("Gemini API key missing from .env")

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=DEFAULT_GEMINI_TIMEOUT_MS),
    )


def extract_retry_delay_seconds(error: Exception) -> float | None:
    """
    Extract any retry delay (in seconds) supplied by Gemini RetryInfo or message text.
    Returns None if no delay is present.
    """
    details = getattr(error, "details", None)
    if isinstance(details, dict):
        err_body = details.get("error", details)
        detail_items = err_body.get("details") if isinstance(err_body, dict) else None
        if isinstance(detail_items, list):
            for item in detail_items:
                if not isinstance(item, dict):
                    continue
                if "RetryInfo" in str(item.get("@type", "")) and item.get("retryDelay"):
                    match = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)s\s*$", str(item["retryDelay"]))
                    if match:
                        return float(match.group(1))

    message_text = str(getattr(error, "message", None) or error)
    retry_match = re.search(
        r"retry in\s+(?:(\d+)h)?(?:(\d+)m)?(\d+(?:\.\d+)?)s",
        message_text,
        flags=re.IGNORECASE,
    )
    if retry_match:
        hours = float(retry_match.group(1) or 0)
        minutes = float(retry_match.group(2) or 0)
        seconds = float(retry_match.group(3) or 0)
        return hours * 3600 + minutes * 60 + seconds

    return None


def _is_quota_or_rate_limit_error(error: Exception) -> bool:
    """Return True when Gemini returns HTTP 429, RESOURCE_EXHAUSTED, or quota exhaustion."""
    if getattr(error, "code", None) == 429:
        return True
    status = str(getattr(error, "status", "") or "").upper()
    if status == "RESOURCE_EXHAUSTED":
        return True
    upper_msg = str(error).upper()
    return (
        "RESOURCE_EXHAUSTED" in upper_msg
        or "QUOTA EXCEEDED" in upper_msg
        or ("429" in upper_msg and "RATE" in upper_msg)
    )


def _is_retryable_gemini_error(error: Exception) -> bool:
    """
    Return True for transient network timeouts and temporary 503/unavailable errors.
    Never rapidly retries HTTP 429 RESOURCE_EXHAUSTED quota errors.
    """
    if _is_quota_or_rate_limit_error(error):
        return False

    if isinstance(error, TimeoutError):
        return True

    error_type_name = type(error).__name__.lower()
    if "timeout" in error_type_name:
        return True

    if getattr(error, "code", None) in (503, 504):
        return True

    upper_message = str(error).upper()
    return any(
        marker in upper_message
        for marker in (
            "503",
            "UNAVAILABLE",
            "DEADLINE_EXCEEDED",
            "TIMED OUT",
            "READ TIMEOUT",
        )
    )


def _generate_with_retry(contents):
    """Send text or multimodal contents to Gemini with up to 2 retries on transient errors."""
    model = get_gemini_model()
    client = create_gemini_client()

    try:
        total_attempts = 1 + MAX_RETRIES
        for attempt in range(total_attempts):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                )
                return response.text or "No response generated."

            except Exception as error:
                if not _is_retryable_gemini_error(error) or attempt >= MAX_RETRIES:
                    raise

                supplied_delay = extract_retry_delay_seconds(error)
                default_delay = _RETRY_DELAYS_SECONDS[min(attempt, len(_RETRY_DELAYS_SECONDS) - 1)]
                delay = min(15.0, max(default_delay, supplied_delay)) if supplied_delay else default_delay
                time.sleep(delay)

    finally:
        client.close()


def _build_multimodal_contents(prompt, images):
    """Assemble prompt text and optional in-memory image parts for Gemini."""
    valid_images = [
        img
        for img in (images or [])
        if isinstance(img, dict)
        and isinstance(img.get("data"), (bytes, bytearray))
        and len(img["data"]) > 0
        and img.get("mime_type")
    ]
    if not valid_images:
        return prompt

    contents = [prompt]
    for img in valid_images:
        label = str(img.get("label") or "Chart Image").strip()
        contents.append(f"ATTACHED SCREENSHOT ({label}):")
        contents.append(
            types.Part.from_bytes(
                data=bytes(img["data"]),
                mime_type=str(img["mime_type"]),
            )
        )
    return contents


def generate_response(question, memories=None, images=None):
    """Generate an evidence-grounded response from Gemini using memories and optional images."""
    memory_context = "\n".join(memories or [])

    prompt = f"""
You are TradeMind PA, an educational simulated-trading journal assistant.

Use retrieved memories as evidence.
Never invent past experiences or statistics.
Separate recorded facts from interpretations.
Distinguish the presence of a predefined stop-loss, calculated monetary risk, and verified risk percentage against account equity; never claim a percentage risk limit was satisfied without numerical verification.
Distinguish retrieved fact count from independent source experiences using document_id, using singular wording when only one source document exists.
If evidence is missing, say so.
Do not give real-money trading instructions or guarantee results.

RETRIEVED MEMORIES:
{memory_context or "No relevant memories found."}

USER QUESTION:
{question}
"""

    contents = _build_multimodal_contents(prompt, images)
    return _generate_with_retry(contents)
