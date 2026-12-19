import os
import re

import requests
from dotenv import load_dotenv

load_dotenv()

PROVIDER_GEMINI = "Gemini (Primary)"
PROVIDER_OLLAMA = "Ollama (Local Fallback)"
AI_PROVIDERS = (PROVIDER_GEMINI, PROVIDER_OLLAMA)

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5:3b"
DEFAULT_OLLAMA_STATUS_TIMEOUT_SECONDS = 3.0
DEFAULT_OLLAMA_GENERATE_TIMEOUT_SECONDS = 120.0


class OllamaServiceError(RuntimeError):
    """Base error for local Ollama service failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_category: str = "Ollama Service Error",
    ):
        super().__init__(message)
        self.status_code = status_code
        self.error_category = error_category


class OllamaUnavailableError(OllamaServiceError):
    """Raised when the local Ollama server is unreachable or offline."""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(
            message,
            status_code=status_code,
            error_category="Ollama Unavailable",
        )


class OllamaTimeoutError(OllamaServiceError):
    """Raised when a local Ollama API request times out."""

    def __init__(self, message: str):
        super().__init__(
            message,
            status_code=None,
            error_category="Ollama Timeout",
        )


class OllamaModelNotFoundError(OllamaServiceError):
    """Raised when the configured Ollama model is not pulled locally."""

    def __init__(self, message: str, *, status_code: int | None = 404):
        super().__init__(
            message,
            status_code=status_code,
            error_category="Ollama Model Not Found",
        )


def sanitize_error_text(text: str) -> str:
    """Redact any configured credentials from error messages."""
    cleaned = str(text or "")
    for env_key in ("GEMINI_API_KEY", "HINDSIGHT_API_KEY"):
        secret = os.getenv(env_key)
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    cleaned = re.sub(r"AIza[0-9A-Za-z_-]{10,}", "[REDACTED]", cleaned)
    cleaned = re.sub(
        r"(?i)(bearer\s+|x-goog-api-key['\":=\s]+|api[_-]?key['\":=\s]+)[^\s,;\"']+",
        r"\1[REDACTED]",
        cleaned,
    )
    return cleaned.strip()


def _sanitize_text(text: str) -> str:
    """Backwards-compatible alias for sanitize_error_text."""
    return sanitize_error_text(text)


def get_ollama_config(
    base_url: str | None = None,
    model: str | None = None,
) -> tuple[str, str]:
    """Resolve local Ollama endpoint URL and model name without altering Gemini defaults."""
    resolved_url = (
        base_url
        or os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
        or DEFAULT_OLLAMA_BASE_URL
    )
    resolved_url = str(resolved_url).strip().rstrip("/") or DEFAULT_OLLAMA_BASE_URL

    resolved_model = (
        model
        or os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        or DEFAULT_OLLAMA_MODEL
    )
    resolved_model = str(resolved_model).strip() or DEFAULT_OLLAMA_MODEL
    return resolved_url, resolved_model


def _model_matches(target_model: str, installed_names: list[str]) -> str | None:
    """Match an Ollama model tag cleanly, handling implicit :latest when unambiguous."""
    target_clean = str(target_model or "").strip().lower()
    if not target_clean:
        return None
    for name in installed_names:
        if str(name).strip().lower() == target_clean:
            return name
    if ":" not in target_clean:
        with_latest = f"{target_clean}:latest"
        for name in installed_names:
            if str(name).strip().lower() == with_latest:
                return name
    return None


def check_ollama_status(
    base_url: str | None = None,
    model: str | None = None,
    timeout: float = DEFAULT_OLLAMA_STATUS_TIMEOUT_SECONDS,
) -> dict:
    """
    Probe the local Ollama server (/api/tags) and report connection & model readiness.
    Never raises exceptions to UI callers.
    """
    resolved_url, resolved_model = get_ollama_config(base_url=base_url, model=model)
    tags_url = f"{resolved_url}/api/tags"

    try:
        response = requests.get(tags_url, timeout=timeout)
    except requests.exceptions.Timeout:
        return {
            "connected": False,
            "model_available": False,
            "ready": False,
            "base_url": resolved_url,
            "model": resolved_model,
            "available_models": [],
            "model_capabilities": [],
            "is_vision_model": False,
            "status_label": "Ollama Timeout",
            "detail": (
                f"Timed out checking local Ollama at {resolved_url}. "
                "Verify the Ollama service is responsive and not overloaded."
            ),
            "error_category": "Ollama Timeout",
        }
    except requests.exceptions.ConnectionError:
        return {
            "connected": False,
            "model_available": False,
            "ready": False,
            "base_url": resolved_url,
            "model": resolved_model,
            "available_models": [],
            "model_capabilities": [],
            "is_vision_model": False,
            "status_label": "Ollama Offline / Unavailable",
            "detail": (
                f"Cannot connect to local Ollama at {resolved_url}. "
                "Start Ollama (for example via the Ollama app or `ollama serve`) before selecting local fallback."
            ),
            "error_category": "Ollama Unavailable",
        }
    except requests.exceptions.RequestException as exc:
        safe_reason = _sanitize_text(str(exc))
        return {
            "connected": False,
            "model_available": False,
            "ready": False,
            "base_url": resolved_url,
            "model": resolved_model,
            "available_models": [],
            "model_capabilities": [],
            "is_vision_model": False,
            "status_label": "Ollama Connection Error",
            "detail": f"Unable to reach Ollama at {resolved_url}: {safe_reason}",
            "error_category": "Ollama Service Error",
        }

    if response.status_code >= 400:
        return {
            "connected": False,
            "model_available": False,
            "ready": False,
            "base_url": resolved_url,
            "model": resolved_model,
            "available_models": [],
            "model_capabilities": [],
            "is_vision_model": False,
            "status_label": f"Ollama Error (HTTP {response.status_code})",
            "detail": f"Ollama returned HTTP {response.status_code} when checking available models.",
            "error_category": "Ollama Service Error",
        }

    try:
        payload = response.json()
    except ValueError:
        return {
            "connected": False,
            "model_available": False,
            "ready": False,
            "base_url": resolved_url,
            "model": resolved_model,
            "available_models": [],
            "model_capabilities": [],
            "is_vision_model": False,
            "status_label": "Ollama Response Error",
            "detail": f"Received non-JSON response from Ollama at {resolved_url}.",
            "error_category": "Ollama Service Error",
        }

    raw_models = payload.get("models") if isinstance(payload, dict) else []
    model_entries = [m for m in (raw_models or []) if isinstance(m, dict)]
    available_models = [
        str(m.get("name") or m.get("model") or "").strip()
        for m in model_entries
        if str(m.get("name") or m.get("model") or "").strip()
    ]

    matched_name = _model_matches(resolved_model, available_models)
    matched_entry = next(
        (
            m
            for m in model_entries
            if str(m.get("name") or m.get("model") or "").strip() == matched_name
        ),
        None,
    )
    caps = (
        [str(c).strip() for c in (matched_entry.get("capabilities") or []) if str(c).strip()]
        if matched_entry
        else []
    )
    is_vision = any(cap.lower() == "vision" for cap in caps)

    if matched_name:
        cap_note = "vision-capable" if is_vision else "text-only"
        return {
            "connected": True,
            "model_available": True,
            "ready": True,
            "base_url": resolved_url,
            "model": resolved_model,
            "available_models": available_models,
            "model_capabilities": caps,
            "is_vision_model": is_vision,
            "status_label": f"Connected ({resolved_model} Ready)",
            "detail": (
                f"Local Ollama connected at {resolved_url} with model '{matched_name}' ({cap_note})."
            ),
            "error_category": None,
        }

    installed_summary = ", ".join(available_models) if available_models else "none installed"
    return {
        "connected": True,
        "model_available": False,
        "ready": False,
        "base_url": resolved_url,
        "model": resolved_model,
        "available_models": available_models,
        "model_capabilities": [],
        "is_vision_model": False,
        "status_label": f"Model Not Found ({resolved_model})",
        "detail": (
            f"Ollama is running at {resolved_url}, but model '{resolved_model}' was not found "
            f"(available: {installed_summary}). Run `ollama pull {resolved_model}` to enable it."
        ),
        "error_category": "Ollama Model Not Found",
    }


def _build_ollama_messages(question: str, memories: list[str] | None = None) -> list[dict[str, str]]:
    """Construct text-only chat messages grounded in Hindsight retrieved memories."""
    memory_context = "\n".join(str(m) for m in (memories or []) if str(m).strip())

    system_prompt = (
        "You are TradeMind PA, an educational simulated-trading journal assistant running locally.\n"
        "Use the retrieved Hindsight memories as evidence.\n"
        "Never invent past trades, memories, chart values, indicators, pip values, or statistics.\n"
        "Clearly separate recorded facts from AI interpretations.\n"
        "If evidence is missing or unavailable (including chart screenshots when running text-only), "
        "state that plainly.\n"
        "Do not predict market movements, connect to brokers, or give real-money trading advice."
    )

    user_prompt = f"""RETRIEVED HINDSIGHT MEMORIES:
{memory_context or "No relevant memories found."}

USER QUESTION / TASK:
{question}
"""
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def generate_ollama_response(
    question: str,
    memories: list[str] | None = None,
    images: list | None = None,
    *,
    base_url: str | None = None,
    model: str | None = None,
    timeout: float = DEFAULT_OLLAMA_GENERATE_TIMEOUT_SECONDS,
    response_format: str | None = None,
) -> str:
    """
    Generate a strictly text-based response from local Ollama (/api/chat).

    Chart images are intentionally never attached or sent to Qwen 2.5 3B because
    it is a text-only model; visual chart analysis requires a compatible vision model.
    """
    del images  # Intentionally never transmit image bytes to text-only local models.

    resolved_url, resolved_model = get_ollama_config(base_url=base_url, model=model)
    chat_url = f"{resolved_url}/api/chat"
    messages = _build_ollama_messages(question=question, memories=memories)

    payload: dict = {
        "model": resolved_model,
        "messages": messages,
        "stream": False,
    }
    if response_format == "json":
        payload["format"] = "json"

    try:
        response = requests.post(
            chat_url,
            json=payload,
            timeout=(min(5.0, float(timeout)), float(timeout)),
        )
    except requests.exceptions.Timeout as exc:
        raise OllamaTimeoutError(
            f"Local Ollama model '{resolved_model}' timed out after {int(timeout)}s at {resolved_url}."
        ) from exc
    except requests.exceptions.ConnectionError as exc:
        raise OllamaUnavailableError(
            f"Local Ollama service is unavailable at {resolved_url}. "
            "Ensure Ollama is running locally before using the fallback provider."
        ) from exc
    except requests.exceptions.RequestException as exc:
        safe_reason = _sanitize_text(str(exc))
        raise OllamaServiceError(
            f"Error communicating with local Ollama at {resolved_url}: {safe_reason}"
        ) from exc

    if response.status_code >= 400:
        err_detail = ""
        try:
            err_json = response.json()
            if isinstance(err_json, dict):
                err_detail = str(err_json.get("error") or "")
        except ValueError:
            err_detail = response.text or ""

        safe_detail = _sanitize_text(err_detail)
        lower_detail = safe_detail.lower()
        if response.status_code == 404 or (
            "model" in lower_detail and "not found" in lower_detail
        ):
            raise OllamaModelNotFoundError(
                f"Local Ollama model '{resolved_model}' was not found at {resolved_url}. "
                f"Run `ollama pull {resolved_model}` to download it.",
                status_code=response.status_code,
            )
        raise OllamaServiceError(
            f"Ollama returned HTTP {response.status_code}: {safe_detail or 'Request failed.'}",
            status_code=response.status_code,
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise OllamaServiceError(
            f"Ollama at {resolved_url} returned an invalid non-JSON payload."
        ) from exc

    if isinstance(data, dict) and data.get("error"):
        safe_err = _sanitize_text(str(data["error"]))
        if "model" in safe_err.lower() and "not found" in safe_err.lower():
            raise OllamaModelNotFoundError(
                f"Local Ollama model '{resolved_model}' was not found: {safe_err}"
            )
        raise OllamaServiceError(f"Ollama returned an error: {safe_err}")

    content = ""
    if isinstance(data, dict):
        msg = data.get("message")
        if isinstance(msg, dict):
            content = str(msg.get("content") or "").strip()
        if not content:
            content = str(data.get("response") or "").strip()

    if not content:
        raise OllamaServiceError(
            f"Local Ollama model '{resolved_model}' returned an empty response."
        )

    return content
