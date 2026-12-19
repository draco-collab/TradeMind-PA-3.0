from datetime import date, datetime
import hashlib
import json
import math
import os
import re

from dotenv import load_dotenv
from hindsight_client import Hindsight

from services.ollama_service import sanitize_error_text

load_dotenv()

BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "trademind-pa")
DEFAULT_HINDSIGHT_TIMEOUT_SECONDS = 60.0
_DEFAULT_PRIMARY_BANK_ID = "trademind-pa"
_PLACEHOLDER_BANK_VALUES = frozenset(
    {
        "your_qa_bank_id",
        "your_hindsight_qa_bank_id",
        "your_bank_id",
        "placeholder",
        "changeme",
        "todo",
        "none",
        "null",
    }
)

TRADEMIND_RETAIN_MISSION = (
    "Extract accurate simulated-trading facts including instrument symbols, trade direction, "
    "entry/exit/stop/target prices, quantities, simulated profit/loss, trading strategies, "
    "emotional mindset labels, risk rules, risk-rule adherence states, mistakes, and lessons learned. "
    "Preserve exact numeric values and never infer unrecorded statistics."
)

TRADEMIND_REFLECT_MISSION = (
    "You are TradeMind PA's educational simulated-trading memory coach. Base all insights strictly "
    "on recorded simulated trades, lessons, and observations stored in this bank. Distinguish "
    "recorded evidence from AI interpretations, surface recurring mistakes and risk-rule behaviour, "
    "note missing evidence honestly, and never predict market prices or provide financial advice."
)

TRADEMIND_OBSERVATIONS_MISSION = (
    "Consolidate recurring patterns across simulated trades including emotional triggers (such as FOMO "
    "or revenge trading), disciplined setups, strategy consistency, risk-rule adherence, and lessons learned."
)


class HindsightServiceError(RuntimeError):
    """Base error for Hindsight Cloud memory failures."""

    def __init__(
        self,
        message: str,
        *,
        error_category: str = "Hindsight Service Error",
        status_code: int | None = None,
    ):
        super().__init__(message)
        self.error_category = error_category
        self.status_code = status_code


class HindsightConfigError(HindsightServiceError):
    """Raised when required Hindsight credentials or endpoint URL are missing."""

    def __init__(self, message: str):
        super().__init__(message, error_category="Hindsight Configuration Error")


class HindsightTimeoutError(HindsightServiceError):
    """Raised when a Hindsight API request times out."""

    def __init__(self, message: str):
        super().__init__(message, error_category="Hindsight Timeout")


class HindsightConnectionError(HindsightServiceError):
    """Raised when Hindsight Cloud cannot be reached."""

    def __init__(self, message: str):
        super().__init__(message, error_category="Hindsight Connection Error")


def _wrap_hindsight_error(action: str, error: Exception) -> HindsightServiceError:
    """Convert raw SDK/network exceptions into sanitized typed HindsightServiceError."""
    if isinstance(error, HindsightServiceError):
        return error

    safe_msg = sanitize_error_text(str(error)) or type(error).__name__
    err_name = type(error).__name__.lower()
    upper_msg = safe_msg.upper()
    raw_code = getattr(error, "status", None) or getattr(error, "code", None)
    status_code = raw_code if isinstance(raw_code, int) else None

    if isinstance(error, TimeoutError) or "timeout" in err_name or "timed out" in upper_msg:
        return HindsightTimeoutError(
            f"Hindsight {action} timed out ({type(error).__name__})."
        )
    if (
        "connection" in err_name
        or "connect" in upper_msg
        or "unreachable" in upper_msg
        or "name resolution" in upper_msg
    ):
        return HindsightConnectionError(
            f"Unable to connect to Hindsight during {action}: {safe_msg}"
        )
    return HindsightServiceError(
        f"Hindsight {action} failed ({type(error).__name__}): {safe_msg}",
        status_code=status_code,
    )


def get_primary_bank_id() -> str:
    """Return the configured primary production Hindsight bank ID without QA redirection."""
    configured = str(os.getenv("HINDSIGHT_BANK_ID", "") or "").strip()
    return configured or BANK_ID or _DEFAULT_PRIMARY_BANK_ID


def get_qa_bank_id(*, required: bool = True) -> str | None:
    """
    Resolve an explicitly isolated HINDSIGHT_QA_BANK_ID and block any collision
    with the primary bank so QA operations can never target production memory.
    """
    raw_qa = str(os.getenv("HINDSIGHT_QA_BANK_ID", "") or "").strip()
    if not raw_qa:
        if required:
            raise HindsightConfigError(
                "HINDSIGHT_QA_BANK_ID is not configured. Define an isolated QA bank ID "
                "(distinct from the primary bank) before running QA Hindsight operations."
            )
        return None

    lowered = raw_qa.lower()
    if (
        lowered in _PLACEHOLDER_BANK_VALUES
        or lowered.startswith("your_")
        or (lowered.startswith("<") and lowered.endswith(">"))
    ):
        raise HindsightConfigError(
            f"Invalid HINDSIGHT_QA_BANK_ID placeholder ('{raw_qa}'). "
            "Configure a dedicated isolated QA bank ID before running QA operations."
        )

    primary_candidates = {
        get_primary_bank_id().lower(),
        str(BANK_ID or "").strip().lower(),
        _DEFAULT_PRIMARY_BANK_ID.lower(),
    }
    if lowered in primary_candidates:
        raise HindsightConfigError(
            f"QA bank isolation violation: HINDSIGHT_QA_BANK_ID ('{raw_qa}') cannot match "
            "the primary bank. Choose a separate disposable QA bank ID."
        )
    return raw_qa


def resolve_bank_id(bank_id: str | None = None, *, qa_mode: bool = False) -> str:
    """
    Resolve target Hindsight bank explicitly.
    - qa_mode=False (default): targets primary BANK_ID (or explicit non-QA override).
    - qa_mode=True: requires HINDSIGHT_QA_BANK_ID and blocks writes/operations against the primary bank.
    """
    if qa_mode:
        qa_bank = get_qa_bank_id(required=True)
        requested = str(bank_id).strip() if bank_id is not None else qa_bank
        if not requested:
            raise HindsightConfigError("QA bank ID cannot be empty when qa_mode=True.")
        primary_candidates = {
            get_primary_bank_id().lower(),
            str(BANK_ID or "").strip().lower(),
            _DEFAULT_PRIMARY_BANK_ID.lower(),
        }
        if requested.lower() in primary_candidates:
            raise HindsightConfigError(
                f"QA bank isolation violation: target bank ('{requested}') is the primary bank."
            )
        if requested != qa_bank:
            raise HindsightConfigError(
                f"QA bank mismatch: requested '{requested}' does not match configured HINDSIGHT_QA_BANK_ID ('{qa_bank}')."
            )
        return requested

    explicit = str(bank_id).strip() if bank_id is not None else ""
    return explicit or BANK_ID


def create_client():
    """Create an authenticated Hindsight Cloud client."""
    api_key = os.getenv("HINDSIGHT_API_KEY")
    base_url = os.getenv("HINDSIGHT_BASE_URL")

    if not api_key or not base_url:
        raise HindsightConfigError("Hindsight credentials are missing from .env")

    return Hindsight(
        base_url=base_url,
        api_key=api_key,
        timeout=DEFAULT_HINDSIGHT_TIMEOUT_SECONDS,
    )


def _slugify_tag_part(value: str, max_len: int = 40) -> str:
    """Normalize a label into a safe lowercase tag component."""
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", str(value or "").strip().lower()).strip("-_")
    return cleaned[:max_len].strip("-_")


def normalize_memory_metadata(raw_metadata: dict | None) -> dict[str, str]:
    """Coerce metadata keys and values into clean string pairs compatible with Hindsight."""
    if not isinstance(raw_metadata, dict):
        return {}
    normalized: dict[str, str] = {}
    for key, val in raw_metadata.items():
        clean_key = str(key or "").strip()
        if not clean_key or val is None:
            continue
        clean_val = " ".join(str(val).split())[:200]
        if clean_val:
            normalized[clean_key] = clean_val
    return normalized


def normalize_memory_tags(raw_tags: list | tuple | None) -> list[str]:
    """Normalize and deduplicate Hindsight tags while preserving insertion order."""
    if not raw_tags:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for tag in raw_tags:
        norm = str(tag or "").strip().lower()
        if norm and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return cleaned


def _parse_iso_timestamp(raw_timestamp) -> str | None:
    """Convert supported date/datetime values into ISO-8601 strings without inventing dates."""
    if raw_timestamp is None:
        return None
    if isinstance(raw_timestamp, datetime):
        return raw_timestamp.isoformat()
    if isinstance(raw_timestamp, date):
        return raw_timestamp.isoformat()
    text = str(raw_timestamp).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.isoformat() if fmt == "%Y-%m-%d %H:%M:%S" else parsed.date().isoformat()
        except ValueError:
            continue
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
        return text
    except ValueError:
        return None


def _parse_mindsets_list(raw_mindsets) -> list[str]:
    """Normalize mindset selections from list or comma-delimited string."""
    if isinstance(raw_mindsets, (list, tuple, set)):
        items = [str(m).strip() for m in raw_mindsets if str(m).strip()]
    elif isinstance(raw_mindsets, str) and raw_mindsets.strip():
        items = [part.strip() for part in raw_mindsets.split(",") if part.strip()]
    else:
        items = []

    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _resolve_outcome_label(record: dict, record_type: str) -> str:
    """Determine outcome label strictly from provided profit_loss or explicit outcome."""
    explicit = str(record.get("outcome") or "").strip().lower()
    if explicit in {"win", "loss", "breakeven", "pending", "unspecified"}:
        return explicit

    raw_pnl = record.get("profit_loss")
    if raw_pnl not in (None, "") and not isinstance(raw_pnl, bool):
        try:
            pnl = float(raw_pnl)
            if math.isfinite(pnl):
                if pnl > 0:
                    return "win"
                if pnl < 0:
                    return "loss"
                return "breakeven"
        except (TypeError, ValueError):
            pass

    if record_type == "pre_trade_decision" or record.get("exit_price") in (None, ""):
        return "pending"
    return "unspecified"


def _resolve_risk_adherence(record: dict) -> str:
    """Determine risk-rule adherence strictly when explicitly supplied."""
    explicit = str(record.get("risk_adherence") or "").strip().lower()
    if explicit in {"followed", "violated", "partial", "not_evaluated"}:
        return explicit
    return "not_evaluated"


def build_trade_document_id(
    record: dict,
    *,
    source_workflow: str = "trading_journal",
) -> str:
    """Create a deterministic Hindsight document ID for idempotent retries and provenance linking."""
    workflow_slug = _slugify_tag_part(source_workflow, max_len=24) or "journal"
    prefix_token = "journal" if workflow_slug == "trading_journal" else workflow_slug

    mindsets = _parse_mindsets_list(record.get("mindsets") or record.get("mindset"))
    payload = json.dumps(
        {
            "workflow": workflow_slug,
            "record_type": str(record.get("record_type") or "").strip().lower(),
            "date": str(record.get("date") or record.get("trade_date") or "").strip(),
            "symbol": str(record.get("symbol") or "").strip().upper(),
            "direction": str(record.get("direction") or record.get("trade_type") or "").strip().lower(),
            "entry_price": record.get("entry_price"),
            "exit_price": record.get("exit_price"),
            "stop_loss": record.get("stop_loss"),
            "take_profit": record.get("take_profit"),
            "quantity": record.get("quantity"),
            "profit_loss": record.get("profit_loss"),
            "strategy": str(record.get("strategy") or "").strip(),
            "risk_rule": str(record.get("risk_rule") or "").strip(),
            "notes": str(record.get("notes") or "").strip(),
            "reason": str(record.get("reason") or "").strip(),
            "mindsets": mindsets,
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
    return f"trademind-{prefix_token}-{digest}"


def build_memory_tags(
    record: dict,
    *,
    source_workflow: str = "trading_journal",
    record_type: str = "completed_trade",
) -> list[str]:
    """Build normalized Hindsight filter tags for trade decisions, strategies, mindsets, and outcomes."""
    tags = [
        f"workflow:{_slugify_tag_part(source_workflow) or 'trading-journal'}",
        f"record:{_slugify_tag_part(record_type) or 'completed-trade'}",
    ]

    symbol_slug = _slugify_tag_part(record.get("symbol") or "")
    if symbol_slug:
        tags.append(f"symbol:{symbol_slug}")

    side_slug = _slugify_tag_part(record.get("direction") or record.get("trade_type") or "")
    if side_slug in {"buy", "sell"}:
        tags.append(f"side:{side_slug}")

    strategy_slug = _slugify_tag_part(record.get("strategy") or "")
    if strategy_slug:
        tags.append(f"strategy:{strategy_slug}")

    outcome = _resolve_outcome_label(record, record_type)
    if outcome != "unspecified":
        tags.append(f"outcome:{outcome}")

    adherence = _resolve_risk_adherence(record)
    tags.append(f"risk:{adherence}")

    for mindset in _parse_mindsets_list(record.get("mindsets") or record.get("mindset")):
        m_slug = _slugify_tag_part(mindset)
        if m_slug:
            tags.append(f"mindset:{m_slug}")

    extra_tags = record.get("tags")
    if isinstance(extra_tags, (list, tuple)):
        tags.extend(extra_tags)

    return normalize_memory_tags(tags)


def build_memory_metadata(
    record: dict,
    *,
    source_workflow: str = "trading_journal",
    record_type: str = "completed_trade",
) -> dict[str, str]:
    """Build bounded string metadata covering decisions, psychology, risk adherence, and outcomes."""
    mindsets = _parse_mindsets_list(record.get("mindsets") or record.get("mindset"))
    outcome = _resolve_outcome_label(record, record_type)
    adherence = _resolve_risk_adherence(record)

    raw_date = str(record.get("date") or record.get("trade_date") or "").strip()
    trade_date_only = raw_date[:10] if len(raw_date) >= 10 else raw_date
    raw_pnl = record.get("profit_loss")
    pnl_str = str(raw_pnl) if raw_pnl not in (None, "") else "n/a"

    direction = str(record.get("direction") or record.get("trade_type") or "").strip().upper() or "UNSPECIFIED"
    session = str(record.get("trading_session") or record.get("session") or "").strip() or "unspecified"

    meta = {
        "record_type": record_type,
        "source_workflow": source_workflow,
        "symbol": str(record.get("symbol") or "").strip().upper() or "UNSPECIFIED",
        "direction": direction,
        "strategy": str(record.get("strategy") or "").strip() or "unspecified",
        "mindset": ", ".join(mindsets) if mindsets else "unspecified",
        "risk_rule": str(record.get("risk_rule") or "").strip() or "unspecified",
        "risk_adherence": adherence,
        "outcome": outcome,
        "profit_loss": pnl_str,
        "session": session,
        "trade_date": trade_date_only or "unspecified",
    }
    if record.get("quantity") not in (None, ""):
        meta["quantity"] = str(record["quantity"])

    extra_meta = record.get("metadata")
    if isinstance(extra_meta, dict):
        meta.update(normalize_memory_metadata(extra_meta))

    return normalize_memory_metadata(meta)


def build_structured_trade_memory(
    record: dict,
    *,
    source_workflow: str = "trading_journal",
    record_type: str | None = None,
    context: str | None = None,
) -> dict:
    """
    Build a structured, factual Hindsight retain payload covering:
    trade decisions, trading strategies, emotional mindset, risk-rule adherence,
    mistakes/lessons, and outcomes without fabricating unrecorded values.
    """
    review_mode = str(record.get("review_mode") or "").strip()
    if record_type:
        resolved_type = str(record_type).strip().lower()
    elif review_mode == "Pre-Trade Review" or record.get("exit_price") in (None, ""):
        resolved_type = "pre_trade_decision"
    else:
        resolved_type = "completed_trade"

    date_val = str(record.get("date") or record.get("trade_date") or "").strip() or "Not recorded"
    session_val = str(record.get("trading_session") or record.get("session") or "").strip() or "Not specified"
    symbol_val = str(record.get("symbol") or "").strip().upper() or "Not specified"
    direction_raw = str(record.get("direction") or record.get("trade_type") or "").strip()
    direction_lower = direction_raw.lower() if direction_raw else "not specified"
    entry_val = record.get("entry_price")
    exit_val = record.get("exit_price")
    stop_val = record.get("stop_loss")
    tp_val = record.get("take_profit")
    qty_val = record.get("quantity")
    pnl_val = record.get("profit_loss")
    rr_val = record.get("risk_reward_ratio")

    strategy_val = str(record.get("strategy") or "").strip() or "Not specified"
    reason_val = str(record.get("reason") or "").strip() or "Not provided"
    mindsets = _parse_mindsets_list(record.get("mindsets") or record.get("mindset"))
    mindset_val = ", ".join(mindsets) if mindsets else "Not recorded"
    risk_rule_val = str(record.get("risk_rule") or "").strip() or "Not specified"
    adherence_val = _resolve_risk_adherence(record)
    mistakes_val = str(record.get("mistakes") or "").strip() or "None explicitly noted"
    notes_val = str(record.get("notes") or record.get("lesson_learned") or "").strip()
    outcome_val = _resolve_outcome_label(record, resolved_type)

    lines = [
        f"Simulated trading journal entry ({resolved_type}).",
        (
            f"Date: {date_val}. Session: {session_val}. Symbol: {symbol_val}. "
            f"Trade type: {direction_lower}. Entry price: {entry_val}. "
            f"Exit price: {exit_val if exit_val not in (None, '') else 'Not closed'}. "
            f"Stop loss: {stop_val if stop_val not in (None, '') else 'Not set'}. "
            f"Take profit: {tp_val if tp_val not in (None, '') else 'Not set'}. "
            f"Quantity: {qty_val if qty_val not in (None, '') else 'Not set'}."
            + (f" Risk-Reward: 1:{float(rr_val):.2f}." if rr_val not in (None, "") else "")
        ),
        f"Trading Strategy: {strategy_val}. Rationale: {reason_val}.",
        f"Emotional Mindset: {mindset_val}.",
        f"Risk-Rule Adherence: Rule: {risk_rule_val}. Adherence Status: {adherence_val}.",
        f"Mistakes & Lessons: Mistakes: {mistakes_val}. Notes: {notes_val}.",
        (
            f"Outcome: Profit or loss: {pnl_val if pnl_val not in (None, '') else 'Not realized'}. "
            f"Outcome classification: {outcome_val}."
        ),
    ]

    resolved_context = context or (
        "TradeMind simulated trading journal"
        if source_workflow == "trading_journal"
        else f"TradeMind {source_workflow.replace('_', ' ')}"
    )

    return {
        "content": "\n".join(lines),
        "context": resolved_context,
        "document_id": build_trade_document_id(record, source_workflow=source_workflow),
        "metadata": build_memory_metadata(
            record,
            source_workflow=source_workflow,
            record_type=resolved_type,
        ),
        "tags": build_memory_tags(
            record,
            source_workflow=source_workflow,
            record_type=resolved_type,
        ),
        "timestamp": _parse_iso_timestamp(record.get("timestamp") or record.get("date") or record.get("trade_date")),
    }


def _extract_fact_record(item, chunks_map: dict | None = None) -> dict:
    """Convert a Hindsight RecallResult or ReflectFact into a provenance-preserving dictionary."""
    raw_id = getattr(item, "id", None)
    raw_doc_id = getattr(item, "document_id", None)
    raw_chunk_id = getattr(item, "chunk_id", None)
    raw_meta = getattr(item, "metadata", None)
    raw_tags = getattr(item, "tags", None)
    occurred = getattr(item, "occurred_start", None)
    mentioned = getattr(item, "mentioned_at", None)

    chunk_text = None
    if raw_chunk_id and isinstance(chunks_map, dict):
        chunk_obj = chunks_map.get(raw_chunk_id)
        if chunk_obj is not None:
            chunk_text = getattr(chunk_obj, "text", None)

    return {
        "id": str(raw_id) if raw_id is not None else None,
        "text": str(getattr(item, "text", "") or ""),
        "type": str(getattr(item, "type", None) or "unknown"),
        "context": getattr(item, "context", None),
        "document_id": str(raw_doc_id) if raw_doc_id is not None else None,
        "chunk_id": str(raw_chunk_id) if raw_chunk_id is not None else None,
        "tags": [str(t) for t in raw_tags] if raw_tags else [],
        "metadata": dict(raw_meta) if isinstance(raw_meta, dict) else {},
        "occurred_start": str(occurred) if occurred is not None else None,
        "mentioned_at": str(mentioned) if mentioned is not None else None,
        "source_experience_text": str(chunk_text) if chunk_text is not None else None,
    }


def retain_experience(
    experience,
    context="Simulated trading journal",
    *,
    document_id: str | None = None,
    metadata: dict[str, str] | None = None,
    tags: list[str] | None = None,
    timestamp: str | None = None,
    update_mode: str = "replace",
    bank_id: str | None = None,
    qa_mode: bool = False,
):
    """Store a simulated trading experience in persistent memory with explicit bank/QA isolation."""
    target_bank = resolve_bank_id(bank_id=bank_id, qa_mode=qa_mode)
    client = create_client()

    try:
        retain_kwargs: dict = {
            "bank_id": target_bank,
            "content": experience,
            "context": context,
        }
        if document_id:
            retain_kwargs["document_id"] = str(document_id)
            retain_kwargs["update_mode"] = str(update_mode or "replace")

        clean_meta = normalize_memory_metadata(metadata)
        if clean_meta:
            retain_kwargs["metadata"] = clean_meta

        clean_tags = normalize_memory_tags(tags)
        if clean_tags:
            retain_kwargs["tags"] = clean_tags

        iso_ts = _parse_iso_timestamp(timestamp)
        if iso_ts:
            retain_kwargs["timestamp"] = iso_ts

        result = client.retain(**retain_kwargs)
        if result is not None and getattr(result, "success", True) is False:
            raise HindsightServiceError("Hindsight rejected memory retention.")

        return {
            "success": True,
            "message": "Experience stored successfully.",
            "bank_id": target_bank,
            "document_id": retain_kwargs.get("document_id"),
            "tags": clean_tags,
            "metadata": clean_meta,
        }
    except Exception as error:
        raise _wrap_hindsight_error("retain", error) from error
    finally:
        client.close()


def recall_experiences(
    question,
    *,
    types: list[str] | None = None,
    tags: list[str] | None = None,
    tags_match: str = "any",
    budget: str = "mid",
    include_source_facts: bool = True,
    include_chunks: bool = True,
    bank_id: str | None = None,
    qa_mode: bool = False,
):
    """Retrieve relevant previous experiences linked to source facts and original recordings."""
    target_bank = resolve_bank_id(bank_id=bank_id, qa_mode=qa_mode)
    client = create_client()

    try:
        recall_kwargs: dict = {
            "bank_id": target_bank,
            "query": question,
            "budget": budget,
            "include_source_facts": include_source_facts,
            "include_chunks": include_chunks,
        }
        if types:
            recall_kwargs["types"] = list(types)
        clean_tags = normalize_memory_tags(tags)
        if clean_tags:
            recall_kwargs["tags"] = clean_tags
            recall_kwargs["tags_match"] = tags_match

        result = client.recall(**recall_kwargs)
        source_facts_map = getattr(result, "source_facts", None)
        if not isinstance(source_facts_map, dict):
            source_facts_map = {}
        chunks_map = getattr(result, "chunks", None)
        if not isinstance(chunks_map, dict):
            chunks_map = {}

        enriched: list[dict] = []
        for memory in getattr(result, "results", None) or []:
            entry = _extract_fact_record(memory, chunks_map=chunks_map)

            linked_facts: list[dict] = []
            source_fact_ids = getattr(memory, "source_fact_ids", None) or []
            for sf_id in source_fact_ids:
                sf_obj = source_facts_map.get(sf_id)
                if sf_obj is not None:
                    linked_facts.append(_extract_fact_record(sf_obj, chunks_map=chunks_map))

            source_doc_ids: list[str] = []
            if entry["document_id"]:
                source_doc_ids.append(entry["document_id"])
            for lf in linked_facts:
                if lf.get("document_id") and lf["document_id"] not in source_doc_ids:
                    source_doc_ids.append(lf["document_id"])
                if not entry["source_experience_text"] and lf.get("source_experience_text"):
                    entry["source_experience_text"] = lf["source_experience_text"]
                if not entry["document_id"] and lf.get("document_id"):
                    entry["document_id"] = lf["document_id"]

            entry["source_document_ids"] = source_doc_ids
            entry["linked_facts"] = linked_facts
            enriched.append(entry)

        return enriched
    except Exception as error:
        raise _wrap_hindsight_error("recall", error) from error
    finally:
        client.close()


def reflect_with_evidence(
    question,
    *,
    budget: str = "low",
    context: str | None = None,
    tags: list[str] | None = None,
    tags_match: str = "any",
    fact_types: list[str] | None = None,
    bank_id: str | None = None,
    qa_mode: bool = False,
) -> dict:
    """
    Generate a behavioural reflection with include_facts=True so cited memories,
    mental models, and directives are returned directly from Hindsight.
    """
    target_bank = resolve_bank_id(bank_id=bank_id, qa_mode=qa_mode)
    client = create_client()

    try:
        reflect_kwargs: dict = {
            "bank_id": target_bank,
            "query": question,
            "budget": budget,
            "include_facts": True,
        }
        if context:
            reflect_kwargs["context"] = context
        clean_tags = normalize_memory_tags(tags)
        if clean_tags:
            reflect_kwargs["tags"] = clean_tags
            reflect_kwargs["tags_match"] = tags_match
        if fact_types:
            reflect_kwargs["fact_types"] = list(fact_types)

        result = client.reflect(**reflect_kwargs)
        based_on = getattr(result, "based_on", None)

        cited_facts = [
            _extract_fact_record(fact)
            for fact in (getattr(based_on, "memories", None) or [])
        ]
        mental_models = [
            {
                "id": str(getattr(mm, "id", "") or ""),
                "text": str(getattr(mm, "text", "") or ""),
                "context": getattr(mm, "context", None),
            }
            for mm in (getattr(based_on, "mental_models", None) or [])
        ]
        directives = [
            {
                "id": str(getattr(d, "id", "") or ""),
                "name": str(getattr(d, "name", "") or ""),
                "content": str(getattr(d, "content", "") or ""),
            }
            for d in (getattr(based_on, "directives", None) or [])
        ]

        return {
            "text": str(getattr(result, "text", "") or ""),
            "facts": cited_facts,
            "mental_models": mental_models,
            "directives": directives,
        }
    except Exception as error:
        raise _wrap_hindsight_error("reflect", error) from error
    finally:
        client.close()


def reflect_on_experiences(question, *, bank_id: str | None = None, qa_mode: bool = False):
    """Generate a synthesis using Hindsight's memory (backward-compatible string return)."""
    target_bank = resolve_bank_id(bank_id=bank_id, qa_mode=qa_mode)
    client = create_client()

    try:
        result = client.reflect(
            bank_id=target_bank,
            query=question
        )

        return str(getattr(result, "text", "") or "")
    except Exception as error:
        raise _wrap_hindsight_error("reflect", error) from error
    finally:
        client.close()


def get_bank_status(*, bank_id: str | None = None, qa_mode: bool = False) -> dict:
    """Read-only inspection of Hindsight bank mission and observation configuration."""
    target_bank = resolve_bank_id(bank_id=bank_id, qa_mode=qa_mode)
    client = create_client()

    try:
        raw = client.get_bank_config(bank_id=target_bank)
        cfg = raw.get("config", raw) if isinstance(raw, dict) else {}
        return {
            "bank_id": raw.get("bank_id", target_bank) if isinstance(raw, dict) else target_bank,
            "reflect_mission": cfg.get("reflect_mission"),
            "retain_mission": cfg.get("retain_mission"),
            "observations_mission": cfg.get("observations_mission"),
            "enable_observations": cfg.get("enable_observations"),
            "store_document_text": cfg.get("store_document_text"),
            "overrides": raw.get("overrides", {}) if isinstance(raw, dict) else {},
        }
    except Exception as error:
        raise _wrap_hindsight_error("get_bank_config", error) from error
    finally:
        client.close()


def configure_bank_mission(
    *,
    reflect_mission: str = TRADEMIND_REFLECT_MISSION,
    retain_mission: str = TRADEMIND_RETAIN_MISSION,
    observations_mission: str = TRADEMIND_OBSERVATIONS_MISSION,
    bank_id: str | None = None,
    qa_mode: bool = False,
) -> dict:
    """
    Configure Hindsight bank missions using the active update_bank_config API
    (with compatibility fallback to deprecated set_mission if unavailable).
    """
    target_bank = resolve_bank_id(bank_id=bank_id, qa_mode=qa_mode)
    client = create_client()

    try:
        if hasattr(client, "update_bank_config"):
            result = client.update_bank_config(
                bank_id=target_bank,
                reflect_mission=reflect_mission,
                retain_mission=retain_mission,
                observations_mission=observations_mission,
            )
            return result if isinstance(result, dict) else {"success": True, "bank_id": target_bank}

        result = client.set_mission(bank_id=target_bank, mission=reflect_mission)
        return result if isinstance(result, dict) else {"success": True, "bank_id": target_bank}
    except Exception as error:
        raise _wrap_hindsight_error("update_bank_config", error) from error
    finally:
        client.close()
