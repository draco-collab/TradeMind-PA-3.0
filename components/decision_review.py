from datetime import date
import hashlib
import html
import json
import re
import time

import streamlit as st

from components.theme import (
    PALETTE,
    apply_royal_heritage_theme,
    build_status_badge_html,
    get_gold_icon_svg,
    render_disclaimer_footer,
    render_gold_divider,
    render_ollama_status_strip,
    render_page_header,
    render_section_header,
)
from services.assistant_logic import (
    get_memory_cache_version,
    remember_structured_experience,
    summarize_memory_sources,
)
from services.data_service import load_trades
from services.gemini_service import (
    _is_quota_or_rate_limit_error,
    extract_retry_delay_seconds,
    generate_response,
    get_gemini_model,
)
from services.hindsight_service import (
    build_trade_document_id,
    get_primary_bank_id,
    recall_experiences,
)
from services.ollama_service import (
    AI_PROVIDERS,
    PROVIDER_GEMINI,
    PROVIDER_OLLAMA,
    OllamaModelNotFoundError,
    OllamaServiceError,
    OllamaTimeoutError,
    OllamaUnavailableError,
    check_ollama_status,
    generate_ollama_response,
    get_ollama_config,
    sanitize_error_text,
)

_MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB per chart screenshot

_EXTENSION_TO_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}

_ALLOWED_MIME_TYPES = {
    "image/png": "image/png",
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
}

_DEFAULT_MINDSETS = [
    "Calm",
    "Confident",
    "Disciplined",
    "FOMO",
    "Revenge",
    "Hesitant",
    "Greedy",
    "Fearful",
    "Bored",
]

_TRADING_SESSIONS = ["Asian", "London", "New York"]
_REVIEW_MODES = ["Pre-Trade Review", "Completed-Trade Review"]

_RISK_ADHERENCE_LABELS = {
    "Not Evaluated": "not_evaluated",
    "Followed": "followed",
    "Partial": "partial",
    "Violated": "violated",
}

_RISK_ADHERENCE_DISPLAY = {
    "not_evaluated": "Not Evaluated",
    "followed": "Followed",
    "partial": "Partial",
    "violated": "Violated",
}

_REVIEW_SECTION_KEYS = (
    "overall_review",
    "before_trade_chart_observations",
    "after_trade_chart_observations",
    "visual_comparison",
    "historical_memory_evidence",
    "behavioural_pattern_analysis",
    "risk_rule_consistency",
    "lessons_and_reflection",
)


def _format_price(value: float | None) -> str:
    """Format equity or FX prices cleanly without inventing extra precision."""
    if value is None:
        return "Not set"
    text = f"{float(value):.4f}"
    integer_part, dec_part = text.split(".")
    dec_trimmed = dec_part[:2] + dec_part[2:].rstrip("0")
    return f"{integer_part}.{dec_trimmed}"


def _format_signed(value: float | None) -> str:
    """Format raw simulated P/L with explicit sign."""
    if value is None:
        return "N/A"
    if value == 0:
        return "0.00"
    formatted = _format_price(abs(value))
    return f"+{formatted}" if value > 0 else f"-{formatted}"


def _init_decision_review_state() -> None:
    """Initialize persistent workspace state for psychology chips, memory cache, and review results."""
    if "decision_mindset_options" not in st.session_state:
        st.session_state.decision_mindset_options = list(_DEFAULT_MINDSETS)
    if "decision_mindset_pills" not in st.session_state:
        st.session_state.decision_mindset_pills = []
    if "decision_custom_mindset_input" not in st.session_state:
        st.session_state.decision_custom_mindset_input = ""
    if "decision_custom_mindset_feedback" not in st.session_state:
        st.session_state.decision_custom_mindset_feedback = None
    if "decision_review_result" not in st.session_state:
        st.session_state.decision_review_result = None
    if "decision_hindsight_cache" not in st.session_state:
        st.session_state.decision_hindsight_cache = {}
    if "decision_review_cache" not in st.session_state:
        st.session_state.decision_review_cache = {}
    if "decision_gemini_cooldown" not in st.session_state:
        st.session_state.decision_gemini_cooldown = None
    if "decision_ai_provider" not in st.session_state:
        st.session_state.decision_ai_provider = PROVIDER_GEMINI
    if "decision_ollama_status" not in st.session_state:
        st.session_state.decision_ollama_status = None
    if "decision_provider_switch_notice" not in st.session_state:
        st.session_state.decision_provider_switch_notice = None
    if "decision_ollama_trigger_after_429" not in st.session_state:
        st.session_state.decision_ollama_trigger_after_429 = False
    if "decision_last_quota_failed" not in st.session_state:
        st.session_state.decision_last_quota_failed = False
    if "decision_hindsight_save_state" not in st.session_state:
        st.session_state.decision_hindsight_save_state = None
    if "decision_save_seed_signature" not in st.session_state:
        st.session_state.decision_save_seed_signature = None
    if "decision_save_adherence_select" not in st.session_state:
        st.session_state.decision_save_adherence_select = "Not Evaluated"
    if "decision_save_mistakes_input" not in st.session_state:
        st.session_state.decision_save_mistakes_input = ""
    if "decision_save_lessons_input" not in st.session_state:
        st.session_state.decision_save_lessons_input = ""


def _activate_ollama_fallback_for_review() -> None:
    """Explicitly switch Decision Review to local Ollama after user clicks fallback action."""
    _, ollama_model = get_ollama_config()
    st.session_state.decision_ai_provider = PROVIDER_OLLAMA
    st.session_state.decision_ollama_status = check_ollama_status()
    st.session_state.decision_provider_switch_notice = (
        f"AI provider switched from {PROVIDER_GEMINI} to {PROVIDER_OLLAMA} "
        f"(model: {ollama_model}) for text-based review. Chart screenshots are not sent "
        f"to {ollama_model} because it is a text-only model; your trade inputs and retrieved "
        "Hindsight memories will be reused."
    )
    st.session_state.decision_ollama_trigger_after_429 = True
    st.session_state.decision_last_quota_failed = False


def _on_decision_provider_change() -> None:
    """Clear stale 429 fallback notices and refresh Ollama status when provider changes."""
    selected = st.session_state.get("decision_ai_provider") or PROVIDER_GEMINI
    st.session_state.decision_provider_switch_notice = None
    st.session_state.decision_last_quota_failed = False
    if selected == PROVIDER_OLLAMA:
        st.session_state.decision_ollama_status = check_ollama_status()


def _handle_add_custom_mindset() -> None:
    """Add a custom trader mindset chip and select it immediately before widget render."""
    raw = str(st.session_state.get("decision_custom_mindset_input", "") or "").strip()
    if not raw:
        st.session_state.decision_custom_mindset_feedback = (
            "error",
            "Enter a custom mindset label before clicking Add.",
        )
        return

    if len(raw) > 40:
        st.session_state.decision_custom_mindset_feedback = (
            "error",
            "Keep custom mindset labels concise (40 characters or fewer).",
        )
        return

    options = list(st.session_state.get("decision_mindset_options") or _DEFAULT_MINDSETS)
    existing_match = next(
        (opt for opt in options if opt.lower() == raw.lower()),
        None,
    )
    chosen = existing_match if existing_match is not None else raw
    if existing_match is None:
        options.append(chosen)
        st.session_state.decision_mindset_options = options

    selected = list(st.session_state.get("decision_mindset_pills") or [])
    if chosen not in selected:
        selected.append(chosen)
        st.session_state.decision_mindset_pills = selected

    st.session_state.decision_custom_mindset_input = ""
    st.session_state.decision_custom_mindset_feedback = (
        "success",
        f'Added "{chosen}" to your mindset selection.',
    )


def extract_uploaded_image(uploaded_file, label: str) -> tuple[dict | None, str | None]:
    """
    Validate and extract an uploaded chart screenshot in memory without saving to disk.

    Returns (image_payload, error_message).
    """
    if uploaded_file is None:
        return None, None

    file_name = str(getattr(uploaded_file, "name", "chart_image") or "chart_image")
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    raw_mime = str(getattr(uploaded_file, "type", "") or "").strip().lower()

    mime_type = _ALLOWED_MIME_TYPES.get(raw_mime) or _EXTENSION_TO_MIME.get(ext)
    if not mime_type:
        return (
            None,
            f"{label}: unsupported image format ({file_name}). Please upload a PNG, JPG, or JPEG screenshot.",
        )

    try:
        raw_bytes = uploaded_file.getvalue()
    except Exception:
        return None, f"{label}: unable to read uploaded image bytes."

    if not raw_bytes:
        return None, f"{label}: uploaded image file is empty."

    if len(raw_bytes) > _MAX_IMAGE_BYTES:
        size_mb = len(raw_bytes) / (1024 * 1024)
        return (
            None,
            f"{label}: image size ({size_mb:.1f} MB) exceeds the 10 MB limit for lightweight analysis.",
        )

    return (
        {
            "label": label,
            "name": file_name,
            "mime_type": mime_type,
            "data": bytes(raw_bytes),
            "size_kb": round(len(raw_bytes) / 1024, 1),
        },
        None,
    )


def compute_trade_calculations(
    direction: str,
    entry_price: float | None,
    exit_price: float | None = None,
    stop_loss: float | None = None,
    take_profit: float | None = None,
    quantity: float | None = None,
) -> dict:
    """
    Calculate raw price-unit distances, risk-reward ratio, and simulated P/L
    strictly from provided inputs without assuming pip values or conversions.
    """
    clean_dir = str(direction or "BUY").strip().upper()
    entry = float(entry_price) if (entry_price is not None and entry_price > 0) else None
    exit_p = float(exit_price) if (exit_price is not None and exit_price > 0) else None
    sl = float(stop_loss) if (stop_loss is not None and stop_loss > 0) else None
    tp = float(take_profit) if (take_profit is not None and take_profit > 0) else None
    qty = float(quantity) if (quantity is not None and quantity > 0) else None

    sl_valid_side = False
    sl_side_error = None
    if entry is not None and sl is not None:
        if clean_dir == "BUY" and sl >= entry:
            sl_side_error = "For a BUY trade, Stop Loss must be below Entry Price."
        elif clean_dir == "SELL" and sl <= entry:
            sl_side_error = "For a SELL trade, Stop Loss must be above Entry Price."
        else:
            sl_valid_side = True

    tp_valid_side = False
    tp_side_error = None
    if entry is not None and tp is not None:
        if clean_dir == "BUY" and tp <= entry:
            tp_side_error = "For a BUY trade, Take Profit must be above Entry Price."
        elif clean_dir == "SELL" and tp >= entry:
            tp_side_error = "For a SELL trade, Take Profit must be below Entry Price."
        else:
            tp_valid_side = True

    sl_distance = (
        round(abs(entry - sl), 5) if (entry is not None and sl is not None and sl_valid_side) else None
    )
    tp_distance = (
        round(abs(tp - entry), 5) if (entry is not None and tp is not None and tp_valid_side) else None
    )

    risk_reward = (
        round(tp_distance / sl_distance, 2)
        if (sl_distance is not None and sl_distance > 0 and tp_distance is not None and tp_distance > 0)
        else None
    )

    raw_risk_exposure = (
        round(sl_distance * qty, 4) if (sl_distance is not None and qty is not None) else None
    )
    raw_reward_exposure = (
        round(tp_distance * qty, 4) if (tp_distance is not None and qty is not None) else None
    )

    simulated_pnl = None
    if entry is not None and exit_p is not None and qty is not None:
        if clean_dir == "BUY":
            simulated_pnl = round((exit_p - entry) * qty, 4)
        else:
            simulated_pnl = round((entry - exit_p) * qty, 4)

    return {
        "sl_distance": sl_distance,
        "tp_distance": tp_distance,
        "risk_reward_ratio": risk_reward,
        "raw_risk_exposure": raw_risk_exposure,
        "raw_reward_exposure": raw_reward_exposure,
        "simulated_pnl": simulated_pnl,
        "sl_side_error": sl_side_error,
        "tp_side_error": tp_side_error,
        "assumptions": (
            "Calculation Assumptions: Distances equal raw price differences "
            "(|Entry - Stop Loss| and |Take Profit - Entry|). Simulated P/L equals "
            "raw price move x Lot Size / Quantity. No pip multipliers, contract sizes, "
            "commissions, slippage, or currency conversions are assumed."
        ),
    }


def validate_decision_inputs(
    symbol: str,
    direction: str,
    trade_date: date | str,
    trading_session: str,
    entry_price: float | None,
    exit_price: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    quantity: float | None,
    strategy: str,
    mindsets: list[str] | None,
    reason: str,
    notes: str,
    risk_rule: str,
    review_mode: str = "Pre-Trade Review",
) -> tuple[bool, str | None, dict]:
    """Validate complete trade workspace inputs and return normalized payload."""
    clean_symbol = str(symbol or "").strip().upper()
    clean_direction = str(direction or "").strip().upper()
    clean_session = str(trading_session or "").strip()
    clean_mode = str(review_mode or "Pre-Trade Review").strip()
    clean_strategy = str(strategy or "").strip()
    clean_reason = str(reason or "").strip()
    clean_notes = str(notes or "").strip()
    clean_risk_rule = str(risk_rule or "").strip()
    clean_mindsets = [str(m).strip() for m in (mindsets or []) if str(m).strip()]

    if not clean_symbol:
        return False, "Please enter a Pair / Symbol (for example: EURUSD, GBPUSD, or AAPL).", {}

    if clean_direction not in ("BUY", "SELL"):
        return False, "Direction must be BUY or SELL.", {}

    if clean_session not in _TRADING_SESSIONS:
        return False, "Trading Session must be Asian, London, or New York.", {}

    if entry_price is None:
        return False, "Please enter an Entry Price.", {}

    try:
        entry_val = float(entry_price)
        exit_val = float(exit_price) if (exit_price is not None and float(exit_price) > 0) else None
        stop_val = float(stop_loss) if (stop_loss is not None and float(stop_loss) > 0) else None
        tp_val = float(take_profit) if (take_profit is not None and float(take_profit) > 0) else None
        qty_val = float(quantity) if (quantity is not None and float(quantity) > 0) else None
    except (TypeError, ValueError):
        return False, "Price and Lot Size / Quantity inputs must be valid numbers.", {}

    if entry_val <= 0:
        return False, "Entry Price must be greater than zero.", {}

    for numeric_val, field_name in (
        (exit_price, "Exit Price"),
        (stop_loss, "Stop Loss"),
        (take_profit, "Take Profit"),
        (quantity, "Lot Size / Quantity"),
    ):
        if numeric_val is not None and float(numeric_val) < 0:
            return False, f"{field_name} cannot be negative.", {}

    if clean_mode == "Completed-Trade Review" and exit_val is None:
        return (
            False,
            "Exit Price is required when running a Completed-Trade Review. "
            "Switch to Pre-Trade Review if the trade is not yet closed.",
            {},
        )

    calcs = compute_trade_calculations(
        direction=clean_direction,
        entry_price=entry_val,
        exit_price=exit_val,
        stop_loss=stop_val,
        take_profit=tp_val,
        quantity=qty_val,
    )
    if calcs["sl_side_error"]:
        return False, calcs["sl_side_error"], {}
    if calcs["tp_side_error"]:
        return False, calcs["tp_side_error"], {}

    date_str = (
        trade_date.isoformat()
        if hasattr(trade_date, "isoformat")
        else str(trade_date or date.today().isoformat()).strip()
    )

    plan = {
        "review_mode": clean_mode,
        "symbol": clean_symbol,
        "direction": clean_direction,
        "trade_date": date_str,
        "trading_session": clean_session,
        "entry_price": round(entry_val, 5),
        "exit_price": round(exit_val, 5) if exit_val is not None else None,
        "stop_loss": round(stop_val, 5) if stop_val is not None else None,
        "take_profit": round(tp_val, 5) if tp_val is not None else None,
        "quantity": round(qty_val, 4) if qty_val is not None else None,
        "strategy": clean_strategy or None,
        "mindsets": clean_mindsets,
        "reason": clean_reason or None,
        "notes": clean_notes or None,
        "risk_rule": clean_risk_rule or None,
    }
    return True, None, plan


def _positive_float(value) -> float | None:
    """Convert optional numeric inputs into a positive float when valid."""
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def assess_risk_evidence_status(plan: dict, calcs: dict) -> dict:
    """
    Deterministically distinguish:
    1. Presence of a predefined stop-loss,
    2. Calculated monetary risk in account currency,
    3. Verified risk percentage against account equity.
    Never treats raw price distance x quantity or SL presence alone as verified % risk compliance.
    """
    stop_loss_val = plan.get("stop_loss")
    has_predefined_stop_loss = stop_loss_val is not None and not calcs.get("sl_side_error")
    qty_present = plan.get("quantity") is not None

    account_balance = _positive_float(plan.get("account_balance"))
    if account_balance is None:
        account_balance = _positive_float(plan.get("account_equity"))
    monetary_risk = _positive_float(plan.get("monetary_risk"))
    account_balance_provided = account_balance is not None
    monetary_risk_verified = monetary_risk is not None

    risk_rule_text = str(plan.get("risk_rule") or "")
    has_percentage_threshold = bool(
        re.search(r"(?:\d+(?:\.\d+)?\s*%|\bpercent(?:age)?\b)", risk_rule_text, flags=re.IGNORECASE)
    )
    has_monetary_threshold = bool(
        re.search(r"(?:\$|\busd\b|\beur\b|\bgbp\b|\binr\b|\bcurrency\b|\bdollar)", risk_rule_text, flags=re.IGNORECASE)
    )

    if has_predefined_stop_loss:
        sl_dist = _format_price(calcs.get("sl_distance")) if calcs.get("sl_distance") is not None else "N/A"
        stop_loss_status = (
            f"Present (predefined Stop Loss at {_format_price(stop_loss_val)}; "
            f"raw distance: {sl_dist} price units)."
        )
    elif calcs.get("sl_side_error"):
        stop_loss_status = f"Invalid configuration ({calcs['sl_side_error']})."
    else:
        stop_loss_status = "Missing (no predefined Stop Loss price supplied)."

    if monetary_risk_verified:
        monetary_risk_status = f"Verified from supplied monetary risk: {monetary_risk:.2f}."
    elif has_predefined_stop_loss and qty_present and calcs.get("raw_risk_exposure") is not None:
        monetary_risk_status = (
            f"Missing / uncalculated in account currency (only raw price exposure "
            f"{calcs['raw_risk_exposure']} is known without contract/pip size, currency conversion, or fee data)."
        )
    else:
        monetary_risk_status = (
            "Missing / unavailable (requires Stop Loss, Lot Size / Quantity, and contract/pip value in account currency)."
        )

    risk_percentage_against_equity = None
    if monetary_risk_verified and account_balance_provided:
        risk_percentage_against_equity = round((monetary_risk / account_balance) * 100.0, 2)
        risk_percentage_verified = True
        risk_percentage_status = (
            f"Verified against account equity: {risk_percentage_against_equity:.2f}% "
            f"({monetary_risk:.2f} / {account_balance:.2f})."
        )
    else:
        risk_percentage_verified = False
        missing_parts = []
        if not monetary_risk_verified:
            missing_parts.append("calculated monetary risk in account currency")
        if not account_balance_provided:
            missing_parts.append("account equity / account balance")
        risk_percentage_status = (
            f"Not verified (cannot verify risk percentage against account equity because "
            f"{' and '.join(missing_parts)} missing)."
        )

    missing_risk_inputs: list[str] = []
    if not account_balance_provided and (risk_rule_text.strip() or has_predefined_stop_loss):
        missing_risk_inputs.append(
            "Account equity / account balance was not supplied (percentage risk limits such as 1% risk cannot be verified)."
        )
    if not monetary_risk_verified and has_predefined_stop_loss:
        missing_risk_inputs.append(
            "Monetary risk in account currency was not supplied or calculable "
            "(raw price distance x lot size alone lacks contract/pip size and currency conversion)."
        )

    if risk_percentage_verified:
        overall_verification_note = (
            "Predefined stop-loss presence, monetary risk, and risk percentage against account equity "
            "are all available for verification."
        )
    elif has_predefined_stop_loss:
        overall_verification_note = (
            "Only the presence of a predefined stop-loss is confirmed. Calculated monetary risk and "
            "percentage compliance against account equity (including any 1% risk rule) CANNOT be verified "
            "from the supplied workspace inputs."
        )
    else:
        overall_verification_note = (
            "Predefined stop-loss presence, monetary risk, and percentage compliance against account equity "
            "cannot be verified due to missing risk parameters."
        )

    return {
        "has_predefined_stop_loss": has_predefined_stop_loss,
        "account_balance_provided": account_balance_provided,
        "account_balance": account_balance,
        "monetary_risk_verified": monetary_risk_verified,
        "monetary_risk": monetary_risk,
        "risk_percentage_verified": risk_percentage_verified,
        "risk_percentage_against_equity": risk_percentage_against_equity,
        "has_percentage_threshold_in_rule": has_percentage_threshold,
        "has_monetary_threshold_in_rule": has_monetary_threshold,
        "stop_loss_status": stop_loss_status,
        "monetary_risk_status": monetary_risk_status,
        "risk_percentage_status": risk_percentage_status,
        "overall_verification_note": overall_verification_note,
        "missing_risk_inputs": missing_risk_inputs,
    }


def analyze_plan_completeness(
    plan: dict,
    has_before_image: bool = False,
    has_after_image: bool = False,
) -> tuple[dict, list[str]]:
    """Compute trade calculations and collect explicit missing-evidence items."""
    calcs = compute_trade_calculations(
        direction=plan["direction"],
        entry_price=plan["entry_price"],
        exit_price=plan.get("exit_price"),
        stop_loss=plan.get("stop_loss"),
        take_profit=plan.get("take_profit"),
        quantity=plan.get("quantity"),
    )
    risk_status = assess_risk_evidence_status(plan, calcs)

    missing: list[str] = []
    if plan.get("stop_loss") is None:
        missing.append("Stop Loss was not provided (stop distance and risk-reward ratio unavailable).")
    if plan.get("take_profit") is None:
        missing.append("Take Profit was not provided (target distance and risk-reward ratio unavailable).")
    if plan.get("quantity") is None:
        missing.append("Lot Size / Quantity was not provided (position sizing and simulated P/L unavailable).")
    if plan.get("exit_price") is None:
        missing.append("Exit Price was not provided (pre-trade mode: realized simulated P/L not computed).")
    if not plan.get("strategy"):
        missing.append("Trading Strategy was not provided.")
    if not plan.get("mindsets"):
        missing.append("No Trader Psychology mindset chips were selected.")
    if not plan.get("reason"):
        missing.append("Reason for entering the trade was not provided.")
    if not plan.get("risk_rule"):
        missing.append("Predefined Risk Rule was not supplied (risk consistency cannot be checked).")
    elif plan.get("stop_loss") is None or plan.get("quantity") is None:
        missing.append(
            "A predefined risk rule was supplied, but missing Stop Loss and/or Lot Size / Quantity limits quantitative checking."
        )
    for risk_gap in risk_status["missing_risk_inputs"]:
        if risk_gap not in missing:
            missing.append(risk_gap)
    if not has_before_image:
        missing.append("Before-Trade Chart screenshot was not uploaded.")
    if not has_after_image:
        missing.append("After-Trade Chart screenshot was not uploaded.")

    return calcs, missing


def get_matching_journal_context(symbol: str, strategy: str | None = None) -> list[dict]:
    """Read-only lookup of matching CSV journal records from data_service without mutating storage."""
    try:
        df = load_trades()
    except Exception:
        return []

    if df.empty:
        return []

    norm_symbol = str(symbol or "").strip().upper()
    norm_strategy = str(strategy or "").strip().lower()

    symbol_mask = df["symbol"].astype(str).str.strip().str.upper() == norm_symbol
    matched = df[symbol_mask]
    if matched.empty and norm_strategy:
        strat_mask = df["strategy"].astype(str).str.strip().str.lower() == norm_strategy
        matched = df[strat_mask]

    if matched.empty:
        return []

    recent = matched.tail(3).iloc[::-1]
    records: list[dict] = []
    for _, row in recent.iterrows():
        records.append(
            {
                "date": str(row.get("date", "")),
                "symbol": str(row.get("symbol", "")),
                "trade_type": str(row.get("trade_type", "")),
                "profit_loss": row.get("profit_loss", ""),
                "strategy": str(row.get("strategy", "") or ""),
                "risk_rule": str(row.get("risk_rule", "") or ""),
                "notes": str(row.get("notes", "") or ""),
            }
        )
    return records


def _get_journal_row_count() -> int:
    """Return current CSV journal row count so cached Hindsight recalls refresh on new saves."""
    try:
        return len(load_trades())
    except Exception:
        return 0


def deduplicate_memories(memories: list | None) -> list[dict]:
    """Deduplicate retrieved Hindsight records while preserving verbatim text and real provenance."""
    seen: set[tuple[str, str]] = set()
    unique: list[dict] = []
    for memory in memories or []:
        if not isinstance(memory, dict):
            continue
        text = memory.get("text")
        if not text or not str(text).strip():
            continue
        doc_id = str(memory.get("document_id") or "").strip() or None
        norm_key = (doc_id or "", " ".join(str(text).split()).lower())
        if norm_key in seen:
            continue
        seen.add(norm_key)

        tags = [str(t).strip() for t in (memory.get("tags") or []) if str(t).strip()]
        source_doc_ids = [
            str(d).strip()
            for d in (memory.get("source_document_ids") or [])
            if str(d).strip()
        ]
        if doc_id and doc_id not in source_doc_ids:
            source_doc_ids.insert(0, doc_id)

        unique.append(
            {
                "id": str(memory["id"]) if memory.get("id") is not None else None,
                "text": str(text),
                "type": memory.get("type") or "unknown",
                "context": memory.get("context"),
                "document_id": doc_id,
                "chunk_id": str(memory["chunk_id"]) if memory.get("chunk_id") is not None else None,
                "tags": tags,
                "occurred_start": str(memory["occurred_start"]) if memory.get("occurred_start") is not None else None,
                "mentioned_at": str(memory["mentioned_at"]) if memory.get("mentioned_at") is not None else None,
                "source_experience_text": (
                    str(memory["source_experience_text"])
                    if memory.get("source_experience_text")
                    else None
                ),
                "source_document_ids": source_doc_ids,
            }
        )
    return unique


def build_decision_recall_query(plan: dict) -> str:
    """Build a focused Hindsight recall query from trade details, mindsets, and rules."""
    parts = [
        f"simulated trading experiences for {plan['symbol']}",
        f"direction {plan['direction'].lower()}",
        f"session {plan['trading_session'].lower()}",
    ]
    if plan.get("strategy"):
        parts.append(f"strategy {plan['strategy']}")
    if plan.get("mindsets"):
        parts.append(f"mindset {', '.join(plan['mindsets'])}")
    if plan.get("risk_rule"):
        parts.append(f"risk rule {plan['risk_rule']}")
    if plan.get("reason"):
        parts.append(plan["reason"])
    return ". ".join(parts)


def build_decision_review_prompt(
    plan: dict,
    calcs: dict,
    missing_items: list[str],
    memories: list[dict],
    journal_records: list[dict],
    has_before_image: bool = False,
    has_after_image: bool = False,
    provider: str = PROVIDER_GEMINI,
    ollama_model: str | None = None,
) -> str:
    """Build a strictly grounded review prompt covering trade, psychology, optional charts, and memory."""
    exit_display = _format_price(plan.get("exit_price"))
    sl_display = _format_price(plan.get("stop_loss"))
    tp_display = _format_price(plan.get("take_profit"))
    qty_display = str(plan["quantity"]) if plan.get("quantity") is not None else "Not provided"
    sl_dist_display = _format_price(calcs.get("sl_distance")) if calcs.get("sl_distance") is not None else "N/A"
    tp_dist_display = _format_price(calcs.get("tp_distance")) if calcs.get("tp_distance") is not None else "N/A"
    rr_display = f"1 : {calcs['risk_reward_ratio']:.2f}" if calcs.get("risk_reward_ratio") is not None else "N/A"
    pnl_display = _format_signed(calcs.get("simulated_pnl"))
    mindset_display = ", ".join(plan.get("mindsets") or []) or "None selected"

    missing_text = "\n".join(f"- {item}" for item in missing_items) or "- None detected in workspace inputs."
    journal_context = (
        "\n".join(
            f"- CSV Entry ({r['date']}): {r['symbol']} {r['trade_type']} | P/L: {r['profit_loss']} | Strategy: {r['strategy']} | Risk Rule: {r['risk_rule']} | Notes: {r['notes']}"
            for r in journal_records
        )
        or "No matching entries found in local CSV journal."
    )

    is_ollama_text = provider == PROVIDER_OLLAMA
    if is_ollama_text:
        model_label = ollama_model or "qwen2.5:3b"
        chart_attachment_line = (
            "3. Chart screenshots: NOT attached to this request. "
            f"Active local model ({model_label}) is text-only and cannot view chart screenshots "
            f"(Before-Trade uploaded in workspace: {'YES' if has_before_image else 'NO'}; "
            f"After-Trade uploaded in workspace: {'YES' if has_after_image else 'NO'}). "
            "Do NOT invent or describe visual chart details; note that chart-image analysis requires a compatible vision model."
        )
    else:
        chart_attachment_line = (
            f"3. Any attached chart screenshots (Before-Trade attached: {'YES' if has_before_image else 'NO'}; "
            f"After-Trade attached: {'YES' if has_after_image else 'NO'})."
        )

    source_info = summarize_memory_sources(memories)
    risk_status = assess_risk_evidence_status(plan, calcs)
    journal_count_phrase = (
        "1 matching entry" if len(journal_records) == 1 else f"{len(journal_records)} matching entries"
    )
    source_count_instruction = (
        "Only 1 independent Hindsight source experience exists (by document_id). Use singular wording "
        "('1 independent source experience' / 'this single recorded experience') and NEVER describe "
        "multiple extracted facts from that document as multiple separate trades or historical experiences."
        if source_info["independent_source_count"] == 1
        else "Distinguish retrieved fact count from independent source experiences by document_id; never conflate multiple facts from one document with multiple separate trades."
    )

    return f"""
Perform an educational simulated-trading review of the workspace entry below using:
1. Hindsight persistent memory evidence above: {source_info['description']} (Fact count: {source_info['fact_count']}; independent source experiences by document_id: {source_info['independent_source_count']}).
2. Matching CSV journal entries below ({journal_count_phrase}).
{chart_attachment_line}

TRADE DETAILS ({plan['review_mode']}):
- Pair / Symbol: {plan['symbol']}
- Direction: {plan['direction']}
- Trade Date: {plan['trade_date']}
- Trading Session: {plan['trading_session']}
- Entry Price: {_format_price(plan['entry_price'])}
- Exit Price: {exit_display}
- Stop Loss: {sl_display}
- Take Profit: {tp_display}
- Lot Size / Quantity: {qty_display}
- Trading Strategy: {plan.get('strategy') or 'Not provided'}

COMPUTED RAW PRICE METRICS:
- Stop-Loss Distance (price units): {sl_dist_display}
- Take-Profit Distance (price units): {tp_dist_display}
- Potential Risk-to-Reward Ratio: {rr_display}
- Simulated Profit/Loss (raw price move x quantity): {pnl_display}
- {calcs['assumptions']}

TRADER PSYCHOLOGY & EXPLANATION:
- Selected Mindset Tags: {mindset_display}
- Reason for Entering the Trade: {plan.get('reason') or 'Not provided'}
- Notes / Lesson Learned: {plan.get('notes') or 'Not provided'}
- Predefined Risk Rule: {plan.get('risk_rule') or 'Not provided'}

MATCHING LOCAL CSV JOURNAL CONTEXT (READ-ONLY):
{journal_context}

DETECTED MISSING INPUTS / EVIDENCE:
{missing_text}

DETERMINISTIC RISK VERIFICATION BREAKDOWN:
1. Presence of Predefined Stop-Loss: {risk_status['stop_loss_status']}
2. Calculated Monetary Risk: {risk_status['monetary_risk_status']}
3. Verified Risk Percentage vs Account Equity: {risk_status['risk_percentage_status']}
- Overall Risk Verification Constraint: {risk_status['overall_verification_note']}

STRICT ACCURACY & SAFETY RULES:
1. Never invent chart values, indicators, past trades, memories, pip values, or performance statistics.
2. Describe only clearly readable elements in uploaded screenshots; state plainly if an image is blurry, cropped, or incomplete.
3. Do not assume Before-Trade and After-Trade screenshots share the same timeframe or scale unless visibly supported.
4. RISK EVIDENCE ACCURACY: Explicitly separate (a) presence of a predefined stop-loss, (b) calculated monetary risk in account currency, and (c) verified risk percentage against account equity. NEVER claim that a percentage risk limit (such as '1% risk' or 'maximum 1% simulated risk') or monetary limit was satisfied, respected, or adhered to unless sufficient account balance/equity and monetary risk figures exist to calculate and verify it. When account equity or monetary risk is missing, use cautious wording stating only that a predefined stop-loss level is present while percentage/monetary compliance cannot be verified. Never claim a risk rule was violated unless supplied thresholds and calculations explicitly prove it.
5. MEMORY SOURCE COUNT ACCURACY: {source_count_instruction}
6. Explicitly distinguish Recorded Facts and Visual Observations from AI Interpretations.
7. Do not predict market movements, recommend real-money actions, or give personalised investment advice.
8. Respond ONLY with a valid JSON object using these exact 8 string keys:
{{
  "overall_review": "Balanced educational synthesis integrating trade parameters, mindset, visual evidence (if attached), and memory evidence (preserving exact independent source count).",
  "before_trade_chart_observations": "Visible structure, candles, indicators, markings, and readability notes from the Before-Trade image (or state none uploaded).",
  "after_trade_chart_observations": "Visible structure, candles, indicators, markings, and readability notes from the After-Trade image (or state none uploaded).",
  "visual_comparison": "Compare Before-Trade vs After-Trade screenshots when both exist (never assuming timeframe match unless readable); otherwise explain why comparison cannot be done.",
  "historical_memory_evidence": "Summary strictly distinguishing retrieved fact count vs independent source experience count by document_id (using singular phrasing when 1 source exists; or state insufficient stored evidence).",
  "behavioural_pattern_analysis": "Analysis of selected Trader Psychology tags, reasoning, and recurring behavioural patterns supported by Hindsight evidence (do not treat 1 source document as a recurring pattern).",
  "risk_rule_consistency": "Assessment explicitly distinguishing (1) presence of a predefined Stop Loss, (2) calculated monetary risk, and (3) verified risk % vs account equity; use cautious language and never claim 1% compliance unless calculated and verified.",
  "lessons_and_reflection": "Educational reflection incorporating user Notes / Lesson Learned and clearly stating missing evidence or unanswered questions."
}}
""".strip()


def _strip_json_fences(text: str) -> str:
    """Strip optional markdown code block fences from JSON responses."""
    cleaned = text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def _coerce_text(value) -> str:
    """Coerce JSON string or list field into readable markdown text."""
    if isinstance(value, list):
        return "\n".join(f"- {str(item)}" for item in value if str(item).strip())
    if value is not None:
        return str(value).strip()
    return ""


_UNVERIFIED_PCT_CLAIM_PATTERN = re.compile(
    r"\b(?:adher(?:es|ed|ing)\s+to|satisf(?:y|ies|ied)|meet(?:s|ing)?|within|compli(?:es|ed|ant)\s+with|respect(?:s|ed|ing))\b"
    r"([^.\n]{0,90}?\b\d+(?:\.\d+)?%\s*(?:simulated\s+)?(?:account\s+)?risk\b[^.\n]{0,60})",
    flags=re.IGNORECASE,
)


def _apply_risk_evidence_guard(text: str, risk_status: dict | None) -> str:
    """
    Ensure unverified percentage risk-limit compliance claims (such as 1% risk satisfied)
    cannot appear without verified monetary risk and account equity, and append explicit
    3-part verification status when numerical verification is incomplete.
    """
    cleaned = str(text or "").strip()
    if not isinstance(risk_status, dict) or risk_status.get("risk_percentage_verified"):
        return cleaned

    if cleaned:
        cleaned = _UNVERIFIED_PCT_CLAIM_PATTERN.sub(
            lambda m: (
                "proposes a predefined Stop Loss relevant to the stated risk rule "
                "(percentage risk limit compliance unverified without monetary risk and account equity)"
            ),
            cleaned,
        )

    breakdown_block = (
        "**Deterministic Risk Evidence Check:**\n"
        f"- **Predefined Stop-Loss Presence:** {risk_status['stop_loss_status']}\n"
        f"- **Calculated Monetary Risk:** {risk_status['monetary_risk_status']}\n"
        f"- **Verified Risk % vs Account Equity:** {risk_status['risk_percentage_status']}"
    )
    if "deterministic risk evidence check:" in cleaned.lower():
        return cleaned
    return f"{cleaned}\n\n{breakdown_block}".strip() if cleaned else breakdown_block


def parse_decision_review(
    raw_response: str,
    deterministic_missing: list[str],
    memories: list[dict],
    has_before_image: bool = False,
    has_after_image: bool = False,
    provider: str = PROVIDER_GEMINI,
    ollama_model: str | None = None,
    risk_status: dict | None = None,
) -> dict[str, str]:
    """Parse AI structured JSON review safely with deterministic visual, text-only, risk, and memory guards."""
    raw_text = str(raw_response or "").strip()
    cleaned = _strip_json_fences(raw_text)
    source_info = summarize_memory_sources(memories)

    parsed_dict: dict | None = None
    try:
        candidate = json.loads(cleaned)
        if isinstance(candidate, dict):
            parsed_dict = candidate
    except json.JSONDecodeError:
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if brace_match:
            try:
                candidate = json.loads(brace_match.group(0))
                if isinstance(candidate, dict):
                    parsed_dict = candidate
            except json.JSONDecodeError:
                parsed_dict = None

    sections: dict[str, str] = {}
    if parsed_dict is not None:
        sections["overall_review"] = _coerce_text(
            parsed_dict.get("overall_review") or parsed_dict.get("overall_evidence_review")
        )
        sections["before_trade_chart_observations"] = _coerce_text(
            parsed_dict.get("before_trade_chart_observations")
        )
        sections["after_trade_chart_observations"] = _coerce_text(
            parsed_dict.get("after_trade_chart_observations")
        )
        sections["visual_comparison"] = _coerce_text(parsed_dict.get("visual_comparison"))
        sections["historical_memory_evidence"] = _coerce_text(
            parsed_dict.get("historical_memory_evidence")
            or parsed_dict.get("hindsight_memory_comparison")
        )
        sections["behavioural_pattern_analysis"] = _coerce_text(
            parsed_dict.get("behavioural_pattern_analysis")
            or parsed_dict.get("possible_behavioural_patterns")
        )
        sections["risk_rule_consistency"] = _coerce_text(parsed_dict.get("risk_rule_consistency"))
        sections["lessons_and_reflection"] = _coerce_text(
            parsed_dict.get("lessons_and_reflection")
            or parsed_dict.get("evidence_based_explanation")
        )
    else:
        sections = {
            "overall_review": raw_text or "No review content was returned by Gemini.",
            "before_trade_chart_observations": "",
            "after_trade_chart_observations": "",
            "visual_comparison": "",
            "historical_memory_evidence": (
                f"{source_info['description']} See verbatim evidence below."
                if memories
                else "No matching previous Hindsight memories were retrieved."
            ),
            "behavioural_pattern_analysis": (
                "Structured section breakdown was not returned; refer to Overall Review above."
            ),
            "risk_rule_consistency": (
                "Structured risk breakdown was not returned; verify your Stop Loss, Take Profit, and Lot Size against your predefined risk rule."
            ),
            "lessons_and_reflection": "",
        }

    # Deterministic visual safeguards
    if provider == PROVIDER_OLLAMA:
        model_label = ollama_model or "qwen2.5:3b"
        vision_note = (
            f"Local model {model_label} is a text-only model; chart screenshots are not sent automatically "
            "because chart-image analysis requires a compatible vision model (such as Gemini Primary or a vision-capable model)."
        )
        if has_before_image:
            sections["before_trade_chart_observations"] = (
                f"Before-Trade Chart Evidence was uploaded in the workspace, but it was NOT sent to {model_label}. "
                + vision_note
            )
        else:
            sections["before_trade_chart_observations"] = (
                f"No before-trade chart image was uploaded. {vision_note}"
            )

        if has_after_image:
            sections["after_trade_chart_observations"] = (
                f"After-Trade Chart Evidence was uploaded in the workspace, but it was NOT sent to {model_label}. "
                + vision_note
            )
        else:
            sections["after_trade_chart_observations"] = (
                f"No after-trade chart image was uploaded. {vision_note}"
            )

        sections["visual_comparison"] = (
            f"Visual chart comparison was skipped under Ollama ({model_label}). " + vision_note
        )
    else:
        if not has_before_image:
            sections["before_trade_chart_observations"] = (
                "No before-trade chart image was uploaded. Upload a PNG, JPG, or JPEG screenshot under "
                "\"Before-Trade Chart Evidence\" to include pre-entry chart observations."
            )
        if not has_after_image:
            sections["after_trade_chart_observations"] = (
                "No after-trade chart image was uploaded. Upload a PNG, JPG, or JPEG screenshot under "
                "\"After-Trade Chart Evidence\" to include post-trade chart observations."
            )
        if not (has_before_image and has_after_image):
            if has_before_image and not has_after_image:
                sections["visual_comparison"] = (
                    "Visual comparison requires both screenshots. Only Before-Trade Chart Evidence was uploaded."
                )
            elif has_after_image and not has_before_image:
                sections["visual_comparison"] = (
                    "Visual comparison requires both screenshots. Only After-Trade Chart Evidence was uploaded."
                )
            else:
                sections["visual_comparison"] = (
                    "Visual comparison was skipped because neither Before-Trade nor After-Trade chart images were uploaded."
                )

    extra_gaps = list(deterministic_missing)
    if not memories:
        extra_gaps.append(
            "No matching Hindsight persistent memory records were retrieved for this setup."
        )

    existing_reflection = sections.get("lessons_and_reflection", "").strip()
    if extra_gaps:
        missing_bullets = [g for g in extra_gaps if g.lower() not in existing_reflection.lower()]
        if missing_bullets:
            gap_block = "**Missing Evidence / Inputs Noted:**\n" + "\n".join(
                f"- {item}" for item in missing_bullets
            )
            sections["lessons_and_reflection"] = (
                f"{existing_reflection}\n\n{gap_block}".strip()
                if existing_reflection
                else gap_block
            )

    for key in _REVIEW_SECTION_KEYS:
        if not sections.get(key):
            sections[key] = "Insufficient information available for this section."

    sections["risk_rule_consistency"] = _apply_risk_evidence_guard(
        sections.get("risk_rule_consistency", ""),
        risk_status,
    )

    return sections


def _sanitize_error_text(text: str) -> str:
    """Redact API keys, tokens, or auth headers from any error text before UI display."""
    return sanitize_error_text(text)


def _format_duration(seconds: float) -> str:
    """Format retry wait seconds into a compact human-readable duration."""
    total_sec = max(1, int(round(seconds)))
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs and not hours:
        parts.append(f"{secs}s")
    return " ".join(parts) if parts else "1s"


def _safe_get_gemini_model() -> tuple[str | None, str | None]:
    """Resolve the configured Gemini model safely without raising an uncaught UI exception."""
    try:
        return get_gemini_model(), None
    except ValueError as error:
        safe_msg = _sanitize_error_text(str(error)) or "Invalid GEMINI_MODEL configuration."
        return None, safe_msg


def _format_stage_error(
    stage: str,
    error: Exception,
    *,
    provider: str = PROVIDER_GEMINI,
    memories: list[dict] | None = None,
) -> dict:
    """
    Build a safe, stage-specific error payload distinguishing HTTP 429 quota limits,
    Ollama local failures (unavailable, timeout, model not found), authentication errors,
    invalid request/model errors, server errors, and timeouts.
    """
    error_type = type(error).__name__
    raw_code = getattr(error, "code", None)
    if not isinstance(raw_code, int):
        raw_code = getattr(error, "status_code", None)
    status_code = raw_code if isinstance(raw_code, int) else None
    api_status = str(getattr(error, "status", "") or "").upper()
    raw_message = str(getattr(error, "message", None) or error)
    safe_msg = _sanitize_error_text(raw_message)
    upper_msg = safe_msg.upper()

    if isinstance(error, (OllamaUnavailableError, OllamaTimeoutError, OllamaModelNotFoundError, OllamaServiceError)):
        src_desc = summarize_memory_sources(memories)["short_label"]
        return {
            "success": False,
            "stage": stage,
            "provider": provider,
            "error": (
                f"{safe_msg} Your entered form values, uploaded screenshots, and "
                f"retrieved Hindsight evidence ({src_desc}) have been preserved."
            ),
            "error_type": error_type,
            "error_category": error.error_category,
            "status_code": status_code,
            "api_status": None,
            "retry_after_seconds": None,
            "is_quota_error": False,
            "memories": list(memories or []),
        }

    retry_after_seconds = extract_retry_delay_seconds(error)

    is_quota = (
        _is_quota_or_rate_limit_error(error)
        or status_code == 429
        or api_status == "RESOURCE_EXHAUSTED"
        or ("429" in upper_msg and "RESOURCE_EXHAUSTED" in upper_msg)
    )
    is_auth = (
        status_code in (401, 403)
        or api_status in ("UNAUTHENTICATED", "PERMISSION_DENIED")
        or "api key" in safe_msg.lower()
        or "credentials are missing" in safe_msg.lower()
    )
    is_config_error = (
        not is_auth
        and (
            isinstance(error, ValueError)
            or "placeholder" in safe_msg.lower()
            or "invalid gemini_model" in safe_msg.lower()
            or (
                (status_code in (400, 404) or api_status in ("INVALID_ARGUMENT", "NOT_FOUND"))
                and "model" in safe_msg.lower()
            )
        )
    )
    is_invalid = (
        status_code in (400, 404)
        or api_status in ("INVALID_ARGUMENT", "NOT_FOUND")
        or isinstance(error, ValueError)
    )
    is_server = (
        (status_code is not None and 500 <= status_code < 600)
        or api_status in ("INTERNAL", "UNAVAILABLE", "DEADLINE_EXCEEDED")
        or error_type == "ServerError"
    )
    is_timeout = (
        isinstance(error, TimeoutError)
        or "timeout" in error_type.lower()
        or "timed out" in upper_msg.lower()
    )

    if is_quota:
        category = "Quota / Rate Limit"
        message = (
            "Gemini API quota or rate limit reached. "
            "Please check your API usage limits and try again later."
        )
        if retry_after_seconds is not None:
            message = f"{message} (Suggested wait: ~{_format_duration(retry_after_seconds)}.)"
    elif is_auth:
        category = "Authentication Error"
        code_hint = f"HTTP {status_code}" if status_code else "Credentials"
        message = (
            f"Authentication or permission check failed during {stage} ({code_hint}). "
            "Please verify that your API key in .env is valid and permitted. "
            "Your entered form values and uploaded images have been preserved."
        )
    elif is_config_error:
        category = "Invalid Configuration"
        code_hint = f"HTTP {status_code}" if status_code else error_type
        short_reason = safe_msg.splitlines()[0][:180] if safe_msg else "Invalid Gemini model configuration."
        message = (
            f"Invalid Gemini model or service configuration during {stage} ({code_hint}). "
            f"{short_reason} Set GEMINI_MODEL to a supported model (for example, gemini-3.5-flash-lite) in .env, "
            "or switch to Ollama (Local Fallback). Your entered form values and uploaded images have been preserved."
        )
    elif is_invalid:
        category = "Invalid Request"
        code_hint = f"HTTP {status_code}" if status_code else error_type
        short_reason = safe_msg.splitlines()[0][:180] if safe_msg else "Invalid request parameters."
        message = (
            f"Invalid request or model configuration during {stage} ({code_hint}). "
            f"{short_reason} Your entered form values and uploaded images have been preserved."
        )
    elif is_timeout:
        category = "Network Timeout"
        message = (
            f"Request timed out during {stage} ({error_type}). "
            "Your entered form values and uploaded images have been preserved. Please try again."
        )
    elif is_server:
        category = "Server Error"
        code_hint = f"HTTP {status_code}" if status_code else error_type
        message = (
            f"Service temporarily unavailable during {stage} ({code_hint}). "
            "Your entered form values and uploaded images have been preserved. Please try again shortly."
        )
    else:
        category = "Service Error"
        message = (
            f"Request failed during {stage} ({error_type}). "
            "Your entered form values and uploaded images have been preserved. Please check your service configuration and try again."
        )

    return {
        "success": False,
        "stage": stage,
        "provider": provider,
        "error": message,
        "error_type": error_type,
        "error_category": category,
        "status_code": status_code,
        "api_status": api_status or None,
        "retry_after_seconds": retry_after_seconds,
        "is_quota_error": is_quota,
        "memories": list(memories or []),
    }


def _build_review_cache_key(
    plan: dict,
    before_image: dict | None,
    after_image: dict | None,
    journal_row_count: int,
    model_name: str,
    provider: str = PROVIDER_GEMINI,
    memory_version: int = 0,
) -> str:
    """Create a deterministic session cache key including memory revision to avoid stale reviews."""
    before_hash = hashlib.sha256(before_image["data"]).hexdigest() if before_image else ""
    after_hash = hashlib.sha256(after_image["data"]).hexdigest() if after_image else ""
    payload = json.dumps(
        {
            "provider": provider,
            "plan": plan,
            "before_hash": before_hash,
            "after_hash": after_hash,
            "journal_rows": journal_row_count,
            "memory_version": memory_version,
            "model": model_name,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_decision_review(
    symbol: str,
    direction: str,
    entry_price: float | None,
    stop_loss: float | None = None,
    quantity: float | None = None,
    strategy: str = "",
    reason: str = "",
    risk_rule: str = "",
    before_image: dict | None = None,
    after_image: dict | None = None,
    *,
    trade_date: date | str | None = None,
    trading_session: str = "New York",
    exit_price: float | None = None,
    take_profit: float | None = None,
    mindsets: list[str] | None = None,
    notes: str = "",
    review_mode: str = "Pre-Trade Review",
    provider: str = PROVIDER_GEMINI,
    ollama_base_url: str | None = None,
    ollama_model: str | None = None,
    memory_cache: dict | None = None,
    review_cache: dict | None = None,
    status_callback=None,
) -> dict:
    """Validate inputs, check session cache, recall Hindsight once, and run one request on the selected AI provider."""
    def _notify(msg: str) -> None:
        if callable(status_callback):
            status_callback(msg)

    active_provider = provider if provider in AI_PROVIDERS else PROVIDER_GEMINI

    is_valid, error_msg, plan = validate_decision_inputs(
        symbol=symbol,
        direction=direction,
        trade_date=trade_date or date.today(),
        trading_session=trading_session,
        entry_price=entry_price,
        exit_price=exit_price,
        stop_loss=stop_loss,
        take_profit=take_profit,
        quantity=quantity,
        strategy=strategy,
        mindsets=mindsets,
        reason=reason,
        notes=notes,
        risk_rule=risk_rule,
        review_mode=review_mode,
    )
    if not is_valid:
        return {
            "success": False,
            "stage": "Input validation",
            "provider": active_provider,
            "error": error_msg,
        }

    journal_row_count = _get_journal_row_count()
    memory_version = get_memory_cache_version()
    if active_provider == PROVIDER_OLLAMA:
        resolved_ollama_url, active_model = get_ollama_config(
            base_url=ollama_base_url,
            model=ollama_model,
        )
    else:
        resolved_ollama_url = None
        try:
            active_model = get_gemini_model()
        except ValueError as error:
            payload = _format_stage_error(
                "Gemini model configuration",
                error,
                provider=active_provider,
                memories=[],
            )
            payload["model"] = None
            return payload

    review_key = _build_review_cache_key(
        plan=plan,
        before_image=before_image,
        after_image=after_image,
        journal_row_count=journal_row_count,
        model_name=active_model,
        provider=active_provider,
        memory_version=memory_version,
    )

    if review_cache is not None and review_key in review_cache:
        _notify("Loaded cached review for this session.")
        cached_result = dict(review_cache[review_key])
        cached_result["from_cache"] = True
        return cached_result

    has_before = before_image is not None
    has_after = after_image is not None

    calcs, missing_items = analyze_plan_completeness(
        plan,
        has_before_image=has_before,
        has_after_image=has_after,
    )
    risk_status = assess_risk_evidence_status(plan, calcs)
    recall_query = build_decision_recall_query(plan)
    # Never attach chart images to local text-only Ollama (qwen2.5:3b)
    image_payloads = (
        [img for img in (before_image, after_image) if img is not None]
        if active_provider == PROVIDER_GEMINI
        else []
    )

    # Stage 1: Hindsight memory retrieval (versioned cache invalidated on Journal/Decision Review updates)
    _notify("Retrieving previous memories...")
    cache_key = (recall_query, journal_row_count, memory_version)
    if isinstance(memory_cache, dict):
        stale_mem_keys = [
            k
            for k in list(memory_cache.keys())
            if not (isinstance(k, tuple) and len(k) == 3 and k[1:] == (journal_row_count, memory_version))
        ]
        for k in stale_mem_keys:
            memory_cache.pop(k, None)
    try:
        if memory_cache is not None and cache_key in memory_cache:
            memories = memory_cache[cache_key]
        else:
            raw_memories = recall_experiences(recall_query)
            memories = deduplicate_memories(raw_memories)
            if memory_cache is not None:
                if len(memory_cache) >= 10:
                    oldest_key = next(iter(memory_cache))
                    memory_cache.pop(oldest_key, None)
                memory_cache[cache_key] = memories
    except Exception as error:
        return _format_stage_error("Hindsight memory retrieval", error, provider=active_provider)

    # Stage 2: Trade details & CSV context assembly
    _notify("Analysing trade details...")
    try:
        memory_texts = []
        for mem in memories:
            entry_text = str(mem["text"])
            source_exp = mem.get("source_experience_text")
            if source_exp and source_exp not in entry_text:
                entry_text = f"{entry_text} (Recorded experience: {source_exp})"
            memory_texts.append(entry_text)
        journal_records = get_matching_journal_context(plan["symbol"], plan.get("strategy"))
        review_prompt = build_decision_review_prompt(
            plan=plan,
            calcs=calcs,
            missing_items=missing_items,
            memories=memories,
            journal_records=journal_records,
            has_before_image=has_before,
            has_after_image=has_after,
            provider=active_provider,
            ollama_model=active_model if active_provider == PROVIDER_OLLAMA else None,
        )
    except Exception as error:
        return _format_stage_error(
            "Trade details analysis",
            error,
            provider=active_provider,
            memories=memories,
        )

    # Stage 3 / 4: Single consolidated request to the explicitly selected provider
    if active_provider == PROVIDER_OLLAMA:
        _notify(f"Preparing text-based review with Ollama ({active_model})...")
        ai_stage = f"Ollama local text review ({active_model})"
        try:
            raw_ai_response = generate_ollama_response(
                question=review_prompt,
                memories=memory_texts,
                images=None,
                base_url=resolved_ollama_url,
                model=active_model,
                response_format="json",
            )
        except Exception as error:
            return _format_stage_error(
                ai_stage,
                error,
                provider=active_provider,
                memories=memories,
            )
    else:
        if image_payloads:
            _notify("Analysing chart images...")
            ai_stage = "Gemini chart image analysis"
        else:
            _notify("Preparing evidence-based review...")
            ai_stage = "Gemini text review generation"

        try:
            raw_ai_response = generate_response(
                question=review_prompt,
                memories=memory_texts,
                images=image_payloads or None,
            )
        except Exception as error:
            return _format_stage_error(
                ai_stage,
                error,
                provider=active_provider,
                memories=memories,
            )

        if image_payloads:
            _notify("Preparing evidence-based review...")

    source_info = summarize_memory_sources(memories)
    try:
        sections = parse_decision_review(
            raw_response=raw_ai_response,
            deterministic_missing=missing_items,
            memories=memories,
            has_before_image=has_before,
            has_after_image=has_after,
            provider=active_provider,
            ollama_model=active_model if active_provider == PROVIDER_OLLAMA else None,
            risk_status=risk_status,
        )
    except Exception as error:
        return _format_stage_error(
            "Evidence-based review formatting",
            error,
            provider=active_provider,
            memories=memories,
        )

    result = {
        "success": True,
        "from_cache": False,
        "cache_key": review_key,
        "provider": active_provider,
        "model": active_model,
        "vision_used": bool(image_payloads) and active_provider == PROVIDER_GEMINI,
        "images_skipped_text_model": (has_before or has_after) and active_provider == PROVIDER_OLLAMA,
        "plan": plan,
        "calcs": calcs,
        "risk_evidence_status": risk_status,
        "memories": memories,
        "memory_source_summary": source_info,
        "journal_records": journal_records,
        "sections": sections,
        "missing_items": missing_items,
        "image_summary": {
            "before_name": before_image["name"] if before_image else None,
            "after_name": after_image["name"] if after_image else None,
        },
    }
    if review_cache is not None:
        if len(review_cache) >= 10:
            oldest_rev = next(iter(review_cache))
            review_cache.pop(oldest_rev, None)
        review_cache[review_key] = dict(result)
    return result


def build_decision_memory_record(
    plan: dict,
    calcs: dict | None = None,
    *,
    risk_adherence: str = "not_evaluated",
    mistakes: str = "",
    lessons: str | None = None,
    ai_provider: str | None = None,
    ai_model: str | None = None,
) -> dict:
    """
    Build a structured, deterministic Hindsight retention record from Decision Review inputs.
    Ensures pending pre-trade decisions stay classified as 'pre_trade_decision' with
    outcome 'pending' rather than completed trades.
    """
    clean_symbol = str(plan.get("symbol") or "").strip().upper()
    clean_direction = str(plan.get("direction") or "").strip().upper()
    clean_mode = str(plan.get("review_mode") or "Pre-Trade Review").strip()
    raw_exit = plan.get("exit_price")

    is_pre_trade = clean_mode == "Pre-Trade Review" or raw_exit in (None, "")
    resolved_record_type = "pre_trade_decision" if is_pre_trade else "completed_trade"

    adherence_key = str(risk_adherence or "not_evaluated").strip().lower()
    if adherence_key not in {"followed", "violated", "partial", "not_evaluated"}:
        adherence_key = _RISK_ADHERENCE_LABELS.get(str(risk_adherence or "").strip(), "not_evaluated")

    resolved_lessons = (
        str(lessons).strip()
        if lessons is not None
        else str(plan.get("notes") or "").strip()
    )
    resolved_mistakes = str(mistakes or "").strip()

    date_val = str(plan.get("trade_date") or plan.get("date") or date.today().isoformat()).strip()
    resolved_exit = None if is_pre_trade else raw_exit
    if isinstance(calcs, dict):
        calcs_dict = calcs
    elif plan.get("entry_price") not in (None, ""):
        calcs_dict = compute_trade_calculations(
            direction=clean_direction,
            entry_price=plan.get("entry_price"),
            exit_price=resolved_exit,
            stop_loss=plan.get("stop_loss"),
            take_profit=plan.get("take_profit"),
            quantity=plan.get("quantity"),
        )
    else:
        calcs_dict = {}

    sim_pnl = None if is_pre_trade else calcs_dict.get("simulated_pnl")
    if is_pre_trade:
        resolved_outcome = "pending"
    elif sim_pnl is not None:
        if float(sim_pnl) > 0:
            resolved_outcome = "win"
        elif float(sim_pnl) < 0:
            resolved_outcome = "loss"
        else:
            resolved_outcome = "breakeven"
    else:
        resolved_outcome = "unspecified"

    extra_meta: dict[str, str] = {}
    if ai_provider:
        extra_meta["reviewed_by_provider"] = str(ai_provider).strip()
    if ai_model:
        extra_meta["reviewed_by_model"] = str(ai_model).strip()

    record = {
        "record_type": resolved_record_type,
        "review_mode": "Pre-Trade Review" if is_pre_trade else "Completed-Trade Review",
        "date": date_val,
        "trade_date": date_val,
        "trading_session": str(plan.get("trading_session") or "New York").strip(),
        "symbol": clean_symbol,
        "direction": clean_direction,
        "entry_price": plan.get("entry_price"),
        "exit_price": resolved_exit,
        "stop_loss": plan.get("stop_loss"),
        "take_profit": plan.get("take_profit"),
        "quantity": plan.get("quantity"),
        "risk_reward_ratio": calcs_dict.get("risk_reward_ratio"),
        "profit_loss": sim_pnl,
        "outcome": resolved_outcome,
        "strategy": str(plan.get("strategy") or "").strip(),
        "reason": str(plan.get("reason") or "").strip(),
        "mindsets": [str(m).strip() for m in (plan.get("mindsets") or []) if str(m).strip()],
        "risk_rule": str(plan.get("risk_rule") or "").strip(),
        "risk_adherence": adherence_key,
        "mistakes": resolved_mistakes,
        "notes": resolved_lessons,
    }
    if extra_meta:
        record["metadata"] = extra_meta
    return record


def _invalidate_decision_caches(
    memory_cache: dict | None = None,
    review_cache: dict | None = None,
) -> None:
    """Clear local Decision Review session caches after new Hindsight retention so follow-up reviews refresh."""
    if isinstance(memory_cache, dict):
        memory_cache.clear()
    if isinstance(review_cache, dict):
        review_cache.clear()


def _execute_decision_retention(
    record: dict,
    *,
    is_retry: bool = False,
    memory_cache: dict | None = None,
    review_cache: dict | None = None,
) -> dict:
    """Invoke remember_structured_experience() with deterministic document ID handling and safe errors."""
    if not isinstance(record, dict) or not str(record.get("symbol") or "").strip():
        return {
            "success": False,
            "memory_saved": False,
            "retried": is_retry,
            "document_id": None,
            "record_type": record.get("record_type") if isinstance(record, dict) else None,
            "record": record if isinstance(record, dict) else {},
            "stage": "Hindsight Memory Retention",
            "message": "Decision record must include a valid symbol before saving to Hindsight.",
            "error": "ValueError",
            "error_category": "Invalid Record",
            "error_detail": "Missing instrument symbol.",
        }

    if not str(record.get("direction") or "").strip():
        return {
            "success": False,
            "memory_saved": False,
            "retried": is_retry,
            "document_id": None,
            "record_type": record.get("record_type"),
            "record": record,
            "stage": "Hindsight Memory Retention",
            "message": "Decision record must include a valid direction (BUY or SELL) before saving to Hindsight.",
            "error": "ValueError",
            "error_category": "Invalid Record",
            "error_detail": "Missing trade direction.",
        }

    resolved_type = (
        "pre_trade_decision"
        if (record.get("review_mode") == "Pre-Trade Review" or record.get("exit_price") in (None, ""))
        else "completed_trade"
    )
    record_to_save = dict(record)
    record_to_save["record_type"] = resolved_type
    if resolved_type == "pre_trade_decision":
        record_to_save["exit_price"] = None
        record_to_save["profit_loss"] = None
        record_to_save["outcome"] = "pending"

    deterministic_doc_id = build_trade_document_id(
        record_to_save,
        source_workflow="decision_review",
    )

    try:
        res = remember_structured_experience(
            record_to_save,
            source_workflow="decision_review",
            record_type=resolved_type,
        )
    except Exception as error:
        safe_detail = _sanitize_error_text(str(error)) or type(error).__name__
        return {
            "success": False,
            "memory_saved": False,
            "retried": is_retry,
            "document_id": deterministic_doc_id,
            "record_type": resolved_type,
            "record": record_to_save,
            "stage": "Hindsight Memory Retention",
            "message": "Unable to retain reviewed decision in Hindsight.",
            "error": type(error).__name__,
            "error_category": getattr(error, "error_category", "Hindsight Service Error"),
            "error_detail": safe_detail,
        }

    if isinstance(res, dict) and res.get("success") and res.get("memory_saved", True):
        _invalidate_decision_caches(memory_cache=memory_cache, review_cache=review_cache)
        returned_doc_id = res.get("document_id") or deterministic_doc_id
        if resolved_type == "pre_trade_decision":
            success_msg = (
                "Pre-trade decision and lessons retained in Hindsight (outcome marked pending)."
            )
        else:
            success_msg = "Completed-trade decision and lessons retained in Hindsight."
        if is_retry:
            success_msg = f"Hindsight retry succeeded: {success_msg}"
        return {
            "success": True,
            "memory_saved": True,
            "retried": is_retry,
            "document_id": returned_doc_id,
            "record_type": resolved_type,
            "record": record_to_save,
            "tags": list(res.get("tags") or []),
            "metadata": dict(res.get("metadata") or {}),
            "message": success_msg,
        }

    res_dict = res if isinstance(res, dict) else {}
    raw_detail = res_dict.get("error_detail") or res_dict.get("message") or "Hindsight retention failed."
    return {
        "success": False,
        "memory_saved": False,
        "retried": is_retry,
        "document_id": deterministic_doc_id,
        "record_type": resolved_type,
        "record": record_to_save,
        "stage": res_dict.get("stage") or "Hindsight Memory Retention",
        "message": res_dict.get("message") or "Unable to retain reviewed decision in Hindsight.",
        "error": res_dict.get("error") or "HindsightServiceError",
        "error_category": res_dict.get("error_category") or "Hindsight Service Error",
        "error_detail": _sanitize_error_text(str(raw_detail)),
    }


def save_decision_review_to_hindsight(
    plan: dict,
    calcs: dict | None = None,
    *,
    risk_adherence: str = "not_evaluated",
    mistakes: str = "",
    lessons: str | None = None,
    ai_provider: str | None = None,
    ai_model: str | None = None,
    memory_cache: dict | None = None,
    review_cache: dict | None = None,
) -> dict:
    """Persist an explicitly reviewed Decision Review workspace entry and lessons to Hindsight."""
    if not isinstance(plan, dict):
        return {
            "success": False,
            "memory_saved": False,
            "retried": False,
            "document_id": None,
            "record_type": None,
            "record": {},
            "stage": "Hindsight Memory Retention",
            "message": "No reviewed decision plan was available to save.",
            "error": "ValueError",
            "error_category": "Invalid Record",
            "error_detail": "Missing reviewed trade plan.",
        }

    record = build_decision_memory_record(
        plan=plan,
        calcs=calcs,
        risk_adherence=risk_adherence,
        mistakes=mistakes,
        lessons=lessons,
        ai_provider=ai_provider,
        ai_model=ai_model,
    )
    return _execute_decision_retention(
        record,
        is_retry=False,
        memory_cache=memory_cache,
        review_cache=review_cache,
    )


def retry_decision_review_save(
    pending_record: dict,
    *,
    memory_cache: dict | None = None,
    review_cache: dict | None = None,
) -> dict:
    """Retry retaining a preserved Decision Review record using its exact deterministic document ID."""
    if not isinstance(pending_record, dict) or not str(pending_record.get("symbol") or "").strip():
        return {
            "success": False,
            "memory_saved": False,
            "retried": True,
            "document_id": None,
            "record_type": None,
            "record": {},
            "stage": "Hindsight Memory Retention",
            "message": "No preserved decision record was found to retry Hindsight retention.",
            "error": "ValueError",
            "error_category": "Invalid Retry Payload",
            "error_detail": "Missing preserved decision payload.",
        }

    return _execute_decision_retention(
        pending_record,
        is_retry=True,
        memory_cache=memory_cache,
        review_cache=review_cache,
    )


def _render_step_banner(step_num: int, title: str, hint: str, icon_name: str) -> None:
    """Render a clean numbered step heading inside a workspace card."""
    icon_svg = get_gold_icon_svg(icon_name, size=17)
    st.markdown(
        f'<div class="tm-step-badge">Step {step_num}</div>'
        f'<div class="tm-step-title-row">'
        f'<h3 class="tm-step-heading">{icon_svg}<span>{html.escape(title)}</span></h3>'
        f'<span class="tm-step-hint">{html.escape(hint)}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )


def _render_live_calculations(calcs: dict) -> None:
    """Render automatic raw price-unit distance, R:R, and simulated P/L chips + assumptions."""
    if calcs["sl_side_error"]:
        st.warning(calcs["sl_side_error"])
    if calcs["tp_side_error"]:
        st.warning(calcs["tp_side_error"])

    sl_dist = _format_price(calcs["sl_distance"]) if calcs["sl_distance"] is not None else "N/A"
    tp_dist = _format_price(calcs["tp_distance"]) if calcs["tp_distance"] is not None else "N/A"
    rr_str = f"1 : {calcs['risk_reward_ratio']:.2f}" if calcs["risk_reward_ratio"] is not None else "N/A"
    pnl_val = calcs["simulated_pnl"]
    pnl_str = _format_signed(pnl_val)
    pnl_color = (
        PALETTE["royal_green"]
        if (pnl_val is not None and pnl_val > 0)
        else (PALETTE["spanish_red"] if (pnl_val is not None and pnl_val < 0) else PALETTE["main_text"])
    )

    st.markdown(
        f'<div class="tm-calc-grid-2x2">'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">Stop-Loss Distance</span>'
        f'<span class="tm-market-stat-val">{sl_dist}</span>'
        f'</div>'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">Take-Profit Distance</span>'
        f'<span class="tm-market-stat-val">{tp_dist}</span>'
        f'</div>'
        f'<div class="tm-calc-card tm-calc-card-gold">'
        f'<span class="tm-market-stat-label">Potential Risk/Reward Ratio</span>'
        f'<span class="tm-market-stat-val">{rr_str}</span>'
        f'</div>'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">Simulated P/L (Raw)</span>'
        f'<span class="tm-market-stat-val" style="color:{pnl_color};">{pnl_str}</span>'
        f'</div>'
        f'</div>'
        f'<div class="tm-calc-assumptions">{html.escape(calcs["assumptions"])}</div>',
        unsafe_allow_html=True,
    )


def _render_evidence_blocks(
    memories: list[dict], journal_records: list[dict], empty_message: str
) -> None:
    """Render verbatim Hindsight memories and matching CSV journal context cleanly."""
    ev_icon = get_gold_icon_svg("memory", size=14)
    source_info = summarize_memory_sources(memories)
    ev_count_badge = source_info["short_label"] if memories else "0 facts"
    st.markdown(
        f'<div class="tm-evidence-header">'
        f'<span class="tm-role-badge-evidence">{ev_icon}<span>Recorded Hindsight Evidence ({html.escape(ev_count_badge)})</span></span>'
        f'<span class="tm-role-caption">Verbatim persistent memory records (distinct from AI interpretation)</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
    if memories:
        blocks = []
        for idx, memory in enumerate(memories, start=1):
            safe_text = html.escape(memory["text"]).replace("\n", "<br/>")
            safe_type = html.escape(str(memory.get("type") or "unknown").replace("_", " "))
            doc_ids = list(memory.get("source_document_ids") or [])
            if memory.get("document_id") and memory["document_id"] not in doc_ids:
                doc_ids.insert(0, memory["document_id"])
            tags = list(memory.get("tags") or [])
            timestamp = memory.get("occurred_start") or memory.get("mentioned_at")

            chips = []
            if doc_ids:
                doc_disp = ", ".join(doc_ids[:2]) + (f" (+{len(doc_ids) - 2})" if len(doc_ids) > 2 else "")
                chips.append(
                    f'<span style="display:inline-flex;align-items:center;font-size:0.68rem;font-weight:600;'
                    f'color:#315B91;background:rgba(49,91,145,0.09);border:1px solid rgba(49,91,145,0.24);'
                    f'border-radius:999px;padding:0.08rem 0.48rem;">Doc ID: {html.escape(doc_disp)}</span>'
                )
            if timestamp:
                chips.append(
                    f'<span style="display:inline-flex;align-items:center;font-size:0.68rem;font-weight:500;'
                    f'color:rgba(37,48,68,0.78);background:#F8F9FA;border:1px solid #D6DCE2;'
                    f'border-radius:999px;padding:0.08rem 0.48rem;">Recorded: {html.escape(str(timestamp)[:19])}</span>'
                )
            for tag in tags[:5]:
                chips.append(
                    f'<span style="display:inline-flex;align-items:center;font-size:0.66rem;font-weight:600;'
                    f'color:#9A7828;background:rgba(229,211,161,0.28);border:1px solid #C6A04A;'
                    f'border-radius:999px;padding:0.06rem 0.45rem;">#{html.escape(tag)}</span>'
                )
            chip_row = (
                '<div style="display:flex;flex-wrap:wrap;gap:0.35rem;margin:0.32rem 0 0.42rem 0;">'
                + "".join(chips)
                + "</div>"
                if chips
                else ""
            )

            source_exp = memory.get("source_experience_text")
            source_block = ""
            if source_exp and " ".join(str(source_exp).split()).lower() != " ".join(memory["text"].split()).lower():
                safe_src = html.escape(str(source_exp)).replace("\n", "<br/>")
                source_block = (
                    '<div style="margin-top:0.5rem;padding:0.48rem 0.72rem;background:#F8F9FA;'
                    'border:1px solid #E9ECEF;border-left:3px solid #145A42;border-radius:6px;'
                    'font-size:0.80rem;line-height:1.45;color:#253044;">'
                    '<div style="font-size:0.66rem;font-weight:700;text-transform:uppercase;'
                    'letter-spacing:0.07em;color:#145A42;margin-bottom:0.18rem;">'
                    'Original Retained Experience</div>'
                    f'{safe_src}</div>'
                )

            blocks.append(
                f'<div class="tm-evidence-item">'
                f'<div class="tm-memory-insight-meta">'
                f'<span class="tm-memory-insight-label">{ev_icon}<span>Hindsight Record #{idx}</span></span>'
                f'<span class="tm-memory-type-pill">{safe_type}</span>'
                f'</div>'
                f'{chip_row}'
                f'<div class="tm-memory-insight-text">{safe_text}</div>'
                f'{source_block}'
                f'</div>'
            )
        st.markdown("".join(blocks), unsafe_allow_html=True)
    else:
        st.markdown(
            f'<div class="tm-evidence-empty">{html.escape(empty_message)}</div>',
            unsafe_allow_html=True,
        )

    if journal_records:
        st.markdown(
            f'<div class="tm-evidence-header" style="margin-top:0.85rem;">'
            f'<span class="tm-role-badge-evidence"><span>Matching CSV Journal Entries ({len(journal_records)})</span></span>'
            f'<span class="tm-role-caption">Read-only records from data/sample_data.csv</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        csv_blocks = []
        for r in journal_records:
            csv_blocks.append(
                f'<div class="tm-recorded-facts-box">'
                f'<strong>{html.escape(r["symbol"])}</strong> ({html.escape(r["trade_type"].upper())}) &bull; '
                f'{html.escape(r["date"])} &bull; P/L: <strong>{html.escape(str(r["profit_loss"]))}</strong><br/>'
                f'Strategy: {html.escape(r["strategy"] or "—")} &bull; '
                f'Risk Rule: {html.escape(r["risk_rule"] or "—")}'
                f'</div>'
            )
        st.markdown("".join(csv_blocks), unsafe_allow_html=True)


def _render_review_sections(result: dict) -> None:
    """Render the 8 separated review sections clearly distinguishing facts from AI interpretations."""
    plan = result["plan"]
    calcs = result["calcs"]
    memories = result["memories"]
    journal_records = result.get("journal_records") or []
    sections = result["sections"]
    image_summary = result.get("image_summary") or {}
    used_provider = result.get("provider") or PROVIDER_GEMINI
    fallback_model = _safe_get_gemini_model()[0] if used_provider == PROVIDER_GEMINI else None
    used_model = result.get("model") or fallback_model or "Not specified"
    source_info = result.get("memory_source_summary") or summarize_memory_sources(memories)
    mode_desc = (
        "Local Text-Only Fallback"
        if used_provider == PROVIDER_OLLAMA
        else ("Multimodal (Text + Charts)" if result.get("vision_used") else "Text Analysis")
    )

    st.markdown(
        f'<div class="tm-recorded-facts-box">'
        f'<strong>AI Provider Used:</strong> {html.escape(used_provider)} &bull; '
        f'<strong>Model:</strong> {html.escape(str(used_model))} &bull; '
        f'<strong>Analysis Mode:</strong> {html.escape(mode_desc)} &bull; '
        f'<strong>Hindsight Evidence:</strong> {html.escape(source_info["short_label"])}'
        f'</div>',
        unsafe_allow_html=True,
    )

    mindset_str = ", ".join(plan.get("mindsets") or []) or "None selected"
    dir_color = PALETTE["royal_green"] if plan["direction"] == "BUY" else PALETTE["spanish_red"]
    rr_str = f"1 : {calcs['risk_reward_ratio']:.2f}" if calcs.get("risk_reward_ratio") is not None else "N/A"
    pnl_str = _format_signed(calcs.get("simulated_pnl"))

    st.markdown(
        f'<div class="tm-decision-summary-grid">'
        f'<div class="tm-calc-card tm-calc-card-gold">'
        f'<span class="tm-market-stat-label">Symbol / Mode</span>'
        f'<span class="tm-market-stat-val">{html.escape(plan["symbol"])} ({html.escape(plan["review_mode"].split()[0])})</span>'
        f'</div>'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">Direction / Session</span>'
        f'<span class="tm-market-stat-val" style="color:{dir_color};">{html.escape(plan["direction"])} &bull; {html.escape(plan["trading_session"])}</span>'
        f'</div>'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">Entry / Exit</span>'
        f'<span class="tm-market-stat-val">{_format_price(plan["entry_price"])} / {_format_price(plan.get("exit_price"))}</span>'
        f'</div>'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">SL / TP / R:R</span>'
        f'<span class="tm-market-stat-val">{_format_price(plan.get("stop_loss"))} / {_format_price(plan.get("take_profit"))} ({rr_str})</span>'
        f'</div>'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">Simulated P/L</span>'
        f'<span class="tm-market-stat-val">{pnl_str}</span>'
        f'</div>'
        f'<div class="tm-calc-card">'
        f'<span class="tm-market-stat-label">Mindset</span>'
        f'<span class="tm-market-stat-val">{html.escape(mindset_str)}</span>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    ai_icon = get_gold_icon_svg("assistant", size=15)
    review_icon = get_gold_icon_svg("review", size=15)
    strategy_icon = get_gold_icon_svg("strategy", size=15)
    memory_icon = get_gold_icon_svg("memory", size=15)
    market_icon = get_gold_icon_svg("market", size=15)
    shield_icon = get_gold_icon_svg("shield", size=15)

    # 1. Overall Review & Setup Strengths / Watchouts Split Row
    top_left, top_right = st.columns(2, gap="medium")
    with top_left:
        with st.container(border=True, key="decision_card_overall_gold"):
            st.markdown(
                f'<div class="tm-decision-section-head">'
                f'<h3 class="tm-decision-section-title">{review_icon}<span>1. Overall Review &amp; Setup Strengths</span></h3>'
                f'<span class="tm-role-badge-ai">AI Interpretation</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.markdown(sections["overall_review"])
    with top_right:
        with st.container(border=True, key="decision_card_patterns"):
            st.markdown(
                f'<div class="tm-decision-section-head">'
                f'<h3 class="tm-decision-section-title">{ai_icon}<span>2. Watchouts &amp; Behavioural Patterns</span></h3>'
                f'<span class="tm-role-badge-ai">Psychology &bull; AI Interpretation</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="tm-recorded-facts-box">'
                f'<strong>Selected Trader Psychology:</strong> {html.escape(mindset_str)}'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.markdown(sections["behavioural_pattern_analysis"])

    # 3 & 4. Before-Trade & After-Trade Chart Observations Side-by-Side
    before_badge = (
        f"Visual Observation &bull; {html.escape(image_summary['before_name'])}"
        if image_summary.get("before_name")
        else "No Image Attached"
    )
    after_badge = (
        f"Visual Observation &bull; {html.escape(image_summary['after_name'])}"
        if image_summary.get("after_name")
        else "No Image Attached"
    )
    ch_col1, ch_col2 = st.columns(2, gap="medium")
    with ch_col1:
        with st.container(border=True, key="decision_card_before_chart"):
            st.markdown(
                f'<div class="tm-decision-section-head">'
                f'<h3 class="tm-decision-section-title">{market_icon}<span>Before-Trade Chart Observations</span></h3>'
                f'<span class="tm-role-badge-evidence">{before_badge}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.markdown(sections["before_trade_chart_observations"])
    with ch_col2:
        with st.container(border=True, key="decision_card_after_chart"):
            st.markdown(
                f'<div class="tm-decision-section-head">'
                f'<h3 class="tm-decision-section-title">{market_icon}<span>After-Trade Chart Observations</span></h3>'
                f'<span class="tm-role-badge-evidence">{after_badge}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.markdown(sections["after_trade_chart_observations"])

    # 4. Visual Comparison
    with st.container(border=True, key="decision_card_visual_comparison"):
        st.markdown(
            f'<div class="tm-decision-section-head">'
            f'<h3 class="tm-decision-section-title">{strategy_icon}<span>4. Visual Comparison</span></h3>'
            f'<span class="tm-role-badge-ai">Before vs After &bull; AI Interpretation</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown(sections["visual_comparison"])

    # 5. Historical Memory Evidence
    with st.container(border=True, key="decision_card_experiences"):
        st.markdown(
            f'<div class="tm-decision-section-head">'
            f'<h3 class="tm-decision-section-title">{memory_icon}<span>5. Historical Memory Evidence</span></h3>'
            f'<span class="tm-role-badge-ai">AI Synthesis + Verbatim Records</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown(sections["historical_memory_evidence"])
        st.markdown('<div class="tm-card-gold-divider"></div>', unsafe_allow_html=True)
        _render_evidence_blocks(
            memories,
            journal_records,
            "No matching Hindsight memories were retrieved for this setup.",
        )

    # (Behavioural Patterns rendered cleanly alongside Setup Strengths above)

    # 7. Risk Rule Consistency
    with st.container(border=True, key="decision_card_risk"):
        st.markdown(
            f'<div class="tm-decision-section-head">'
            f'<h3 class="tm-decision-section-title">{strategy_icon}<span>7. Risk Rule Consistency</span></h3>'
            f'<span class="tm-role-badge-ai">Recorded Inputs + AI Assessment</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        qty_txt = str(plan["quantity"]) if plan.get("quantity") is not None else "Not set"
        sl_dist_txt = _format_price(calcs["sl_distance"]) if calcs.get("sl_distance") is not None else "N/A"
        rule_txt = html.escape(plan.get("risk_rule") or "Not provided")

        st.markdown(
            f'<div class="tm-recorded-facts-box">'
            f'<strong>Recorded Inputs:</strong> Stop Loss: <strong>{_format_price(plan.get("stop_loss"))}</strong> '
            f'(Dist: {sl_dist_txt}) &bull; Take Profit: <strong>{_format_price(plan.get("take_profit"))}</strong> &bull; '
            f'R:R: <strong>{rr_str}</strong> &bull; Lot/Qty: <strong>{qty_txt}</strong><br/>'
            f'<strong>Predefined Risk Rule:</strong> {rule_txt}'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown(sections["risk_rule_consistency"])

    # 8. Lessons and Reflection
    with st.container(border=True, key="decision_card_missing"):
        st.markdown(
            f'<div class="tm-decision-section-head">'
            f'<h3 class="tm-decision-section-title">{shield_icon}<span>8. Lessons and Reflection</span></h3>'
            f'<span class="tm-role-badge-missing">Reflection &amp; Evidence Gaps</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if plan.get("notes"):
            st.markdown(
                f'<div class="tm-recorded-facts-box">'
                f'<strong>Your Recorded Notes / Lesson Learned:</strong> {html.escape(plan["notes"])}'
                f'</div>',
                unsafe_allow_html=True,
            )
        st.markdown(sections["lessons_and_reflection"])


def _seed_save_workspace_for_review(review_result: dict) -> None:
    """Seed the explicit Hindsight save inputs once per unique reviewed decision without clobbering edits."""
    plan = review_result.get("plan") or {}
    seed_sig = review_result.get("cache_key") or hashlib.sha256(
        json.dumps(plan, sort_keys=True).encode("utf-8")
    ).hexdigest()
    if st.session_state.get("decision_save_seed_signature") != seed_sig:
        st.session_state.decision_save_seed_signature = seed_sig
        st.session_state.decision_save_lessons_input = str(plan.get("notes") or "")
        st.session_state.decision_save_mistakes_input = ""
        st.session_state.decision_save_adherence_select = "Not Evaluated"
        st.session_state.decision_hindsight_save_state = None


def _render_hindsight_retention_panel(review_result: dict) -> None:
    """Render the explicit closed-loop Hindsight save and retry section after Decision Review."""
    _seed_save_workspace_for_review(review_result)

    plan = review_result["plan"]
    calcs = review_result["calcs"]
    is_pre_trade = plan.get("review_mode") == "Pre-Trade Review" or plan.get("exit_price") is None
    record_label = (
        "Pre-Trade Decision (Outcome Pending)"
        if is_pre_trade
        else "Completed Trade (Realized Simulated Outcome)"
    )
    outcome_preview = (
        "pending (not a completed trade)"
        if is_pre_trade
        else f"Simulated P/L: {_format_signed(calcs.get('simulated_pnl'))}"
    )
    mindset_str = ", ".join(plan.get("mindsets") or []) or "Not recorded"
    memory_icon = get_gold_icon_svg("memory", size=15)

    with st.container(border=True, key="decision_card_hindsight_save"):
        st.markdown(
            f'<div class="tm-decision-section-head">'
            f'<h3 class="tm-decision-section-title">{memory_icon}<span>Save Reviewed Decision &amp; Lessons to Hindsight</span></h3>'
            f'<span class="tm-role-badge-evidence">Closed-Loop Persistent Memory</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            "Explicitly save this simulated trading decision, emotional mindset, risk-rule adherence, "
            "and mistakes/lessons to Hindsight persistent memory so future reviews learn from this experience."
        )

        st.markdown(
            f'<div class="tm-recorded-facts-box">'
            f'<strong>Memory Classification:</strong> {html.escape(record_label)} &bull; '
            f'<strong>Symbol / Direction:</strong> {html.escape(plan["symbol"])} {html.escape(plan["direction"])}<br/>'
            f'<strong>Strategy:</strong> {html.escape(plan.get("strategy") or "Not specified")} &bull; '
            f'<strong>Mindset:</strong> {html.escape(mindset_str)} &bull; '
            f'<strong>Outcome:</strong> {html.escape(outcome_preview)}<br/>'
            f'<strong>Predefined Risk Rule:</strong> {html.escape(plan.get("risk_rule") or "Not specified")} &bull; '
            f'<strong>Entry Rationale:</strong> {html.escape(plan.get("reason") or "Not provided")}'
            f'</div>',
            unsafe_allow_html=True,
        )

        with st.form("decision_hindsight_save_form"):
            adherence_choice = st.selectbox(
                "Risk-Rule Adherence Self-Assessment",
                options=list(_RISK_ADHERENCE_LABELS.keys()),
                key="decision_save_adherence_select",
                help="Record whether you followed, partially followed, violated, or have not evaluated your predefined risk rule.",
            )
            mistakes_input = st.text_area(
                "Mistakes Identified (Optional)",
                placeholder="Example: Entered slightly late after breakout candle closed, or moved initial stop...",
                key="decision_save_mistakes_input",
            )
            lessons_input = st.text_area(
                "Lessons & Decision Notes for Hindsight",
                placeholder="Summarize key lessons, takeaways, or conditions to watch next time...",
                key="decision_save_lessons_input",
            )
            save_submitted = st.form_submit_button(
                "Save Decision & Lessons to Hindsight",
                type="primary",
                width="stretch",
            )

        if save_submitted:
            adherence_code = _RISK_ADHERENCE_LABELS.get(adherence_choice, "not_evaluated")
            candidate_record = build_decision_memory_record(
                plan=plan,
                calcs=calcs,
                risk_adherence=adherence_code,
                mistakes=mistakes_input,
                lessons=lessons_input,
                ai_provider=review_result.get("provider"),
                ai_model=review_result.get("model"),
            )
            candidate_doc_id = build_trade_document_id(
                candidate_record,
                source_workflow="decision_review",
            )
            prev_state = st.session_state.get("decision_hindsight_save_state")
            is_retry_same_failed = (
                isinstance(prev_state, dict)
                and not prev_state.get("success")
                and prev_state.get("document_id") == candidate_doc_id
                and isinstance(prev_state.get("record"), dict)
            )

            spinner_label = (
                "Retrying Hindsight memory retention (same deterministic Document ID)..."
                if is_retry_same_failed
                else "Retaining structured decision and lessons in Hindsight..."
            )
            with st.spinner(spinner_label):
                if is_retry_same_failed:
                    save_res = retry_decision_review_save(
                        prev_state["record"],
                        memory_cache=st.session_state.decision_hindsight_cache,
                        review_cache=st.session_state.decision_review_cache,
                    )
                else:
                    save_res = save_decision_review_to_hindsight(
                        plan=plan,
                        calcs=calcs,
                        risk_adherence=adherence_code,
                        mistakes=mistakes_input,
                        lessons=lessons_input,
                        ai_provider=review_result.get("provider"),
                        ai_model=review_result.get("model"),
                        memory_cache=st.session_state.decision_hindsight_cache,
                        review_cache=st.session_state.decision_review_cache,
                    )
            st.session_state.decision_hindsight_save_state = save_res

        save_state = st.session_state.get("decision_hindsight_save_state")
        if isinstance(save_state, dict):
            saved_record = save_state.get("record") or {}
            doc_id = save_state.get("document_id") or "N/A"
            rec_type = save_state.get("record_type") or saved_record.get("record_type") or "pre_trade_decision"
            outcome_val = saved_record.get("outcome") or (
                "pending" if rec_type == "pre_trade_decision" else "unspecified"
            )
            adherence_disp = _RISK_ADHERENCE_DISPLAY.get(
                saved_record.get("risk_adherence", "not_evaluated"),
                "Not Evaluated",
            )

            if save_state.get("success") and save_state.get("memory_saved"):
                st.success(save_state.get("message") or "Decision and lessons retained in Hindsight.")
                tags_display = ", ".join(f"#{t}" for t in (save_state.get("tags") or [])[:8]) or "None"
                st.markdown(
                    f'<div class="tm-recorded-facts-box">'
                    f'<strong>Hindsight Retention Status:</strong> Retained &bull; '
                    f'<strong>Document ID:</strong> <code>{html.escape(str(doc_id))}</code><br/>'
                    f'<strong>Classification:</strong> {html.escape(rec_type)} &bull; '
                    f'<strong>Outcome:</strong> {html.escape(str(outcome_val))} &bull; '
                    f'<strong>Risk Adherence:</strong> {html.escape(adherence_disp)}<br/>'
                    f'<strong>Tags:</strong> {html.escape(tags_display)}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.error(save_state.get("message") or "Unable to retain decision in Hindsight.")
                meta_info = []
                if save_state.get("stage"):
                    meta_info.append(f"Stage failed: {save_state['stage']}")
                if save_state.get("error_category"):
                    meta_info.append(save_state["error_category"])
                if save_state.get("error"):
                    meta_info.append(save_state["error"])
                meta_info.append(f"Preserved Doc ID: {doc_id}")
                st.caption(" • ".join(meta_info))
                if save_state.get("error_detail"):
                    st.caption(f"Details: {save_state['error_detail']}")

                r_col1, r_col2 = st.columns([2.4, 1.0])
                with r_col1:
                    if st.button(
                        "Retry Hindsight Memory Save",
                        key="decision_hindsight_retry_btn",
                        type="primary",
                        width="stretch",
                    ):
                        with st.spinner("Retrying Hindsight memory retention..."):
                            retry_res = retry_decision_review_save(
                                saved_record,
                                memory_cache=st.session_state.decision_hindsight_cache,
                                review_cache=st.session_state.decision_review_cache,
                            )
                        st.session_state.decision_hindsight_save_state = retry_res
                        st.rerun()
                with r_col2:
                    if st.button(
                        "Dismiss Notice",
                        key="decision_hindsight_dismiss_btn",
                        type="secondary",
                        width="stretch",
                    ):
                        st.session_state.decision_hindsight_save_state = None
                        st.rerun()


def _render_analysis_standby_panel(
    *,
    symbol: str,
    direction: str,
    trade_date: date,
    trading_session: str,
    entry_price: float | None,
    exit_price: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    quantity: float | None,
    strategy: str,
    reason: str,
    notes: str,
    review_mode: str,
    live_calcs: dict,
    selected_mindsets: list[str],
    risk_rule: str,
    before_image: dict | None,
    after_image: dict | None,
    selected_provider: str,
) -> None:
    """Render deterministic pre-analysis workspace & Stitch-aligned readiness cards on the right column."""
    plan = {
        "symbol": str(symbol or "").strip().upper() or "Not entered",
        "direction": direction,
        "trade_date": str(trade_date),
        "trading_session": trading_session,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "quantity": quantity,
        "strategy": str(strategy or "").strip(),
        "mindsets": list(selected_mindsets or []),
        "reason": str(reason or "").strip(),
        "notes": str(notes or "").strip(),
        "risk_rule": str(risk_rule or "").strip(),
        "review_mode": review_mode,
    }
    _, missing_items = analyze_plan_completeness(
        {**plan, "entry_price": entry_price or 0.0},
        has_before_image=bool(before_image),
        has_after_image=bool(after_image),
    )
    risk_status = assess_risk_evidence_status(plan, live_calcs)

    rr_val = live_calcs.get("risk_reward_ratio")
    rr_disp = f"1 : {rr_val:.2f}" if rr_val is not None else "Pending SL & TP"
    pnl_disp = _format_signed(live_calcs.get("simulated_pnl"))
    sl_disp = _format_price(live_calcs.get("sl_distance"))
    tp_disp = _format_price(live_calcs.get("tp_distance"))
    mindsets_txt = ", ".join(selected_mindsets) if selected_mindsets else "None tagged yet"
    charts_count = int(bool(before_image)) + int(bool(after_image))
    provider_badge = build_status_badge_html(
        f"{selected_provider} • {'Vision Active' if selected_provider == PROVIDER_GEMINI else 'Text Only'}",
        "ai" if selected_provider == PROVIDER_GEMINI else "pending",
    )
    active_bank = get_primary_bank_id()

    strength_bullets: list[str] = []
    if rr_val is not None:
        rr_note = ">= 1:2.0 mathematical ratio" if rr_val >= 2.0 else "below 1:2.0 target reward"
        strength_bullets.append(f"Potential R:R computed at <strong>{html.escape(rr_disp)}</strong> ({rr_note}).")
    else:
        strength_bullets.append("Enter both valid Stop Loss and Take Profit to compute Potential R:R.")
    if live_calcs.get("sl_distance") is not None:
        strength_bullets.append(f"Stop-loss distance set to <strong>{html.escape(sl_disp)}</strong> raw price units.")
    if plan["strategy"]:
        strength_bullets.append(f"Strategy playbook tagged: <strong>{html.escape(plan['strategy'])}</strong>.")
    if selected_mindsets:
        strength_bullets.append(f"Trader psychology tagged: <strong>{html.escape(mindsets_txt)}</strong>.")
    strength_bullets.append(f"Session context: <strong>{html.escape(trading_session)}</strong> ({html.escape(review_mode)}).")

    watchout_bullets: list[str] = []
    if live_calcs.get("sl_side_error"):
        watchout_bullets.append(f"<strong>SL Validation:</strong> {html.escape(live_calcs['sl_side_error'])}")
    if live_calcs.get("tp_side_error"):
        watchout_bullets.append(f"<strong>TP Validation:</strong> {html.escape(live_calcs['tp_side_error'])}")
    if review_mode == "Completed-Trade Review" and exit_price is None:
        watchout_bullets.append("<strong>Completed-Trade Mode:</strong> Exit Price is required before running audit.")
    for item in missing_items[:4]:
        watchout_bullets.append(html.escape(item))
    if not watchout_bullets:
        watchout_bullets.append("Core setup parameters, risk rule, rationale, and both chart snapshots are present.")

    before_label = before_image["name"] if before_image else "None attached"
    after_label = after_image["name"] if after_image else "None attached"
    lesson_preview = plan["notes"] or "Draft setup notes or pre-commitment criteria in Step 3 to preview here."

    with st.container(border=True, key="decision_analysis_panel"):
        render_section_header(
            "AI Decision Analysis",
            icon_name="assistant",
            subtitle=f"{review_mode} • Deterministic pre-check ready for AI evaluation",
        )
        st.markdown(
            f'<div style="display:flex;flex-wrap:wrap;gap:0.45rem;margin-bottom:0.65rem;">'
            f'{provider_badge}'
            f'{build_status_badge_html(f"Hindsight Bank: {active_bank}", "evidence", with_dot=False)}'
            f'{build_status_badge_html(f"Charts: {charts_count}/2", "info", with_dot=False)}'
            f'</div>'
            f'<div class="tm-recorded-facts-box">'
            f'<strong>Instrument:</strong> {html.escape(plan["symbol"])} ({html.escape(direction)}) &bull; '
            f'<strong>Entry:</strong> {html.escape(_format_price(entry_price))} &bull; '
            f'<strong>Quantity:</strong> {html.escape(str(quantity) if quantity is not None else "N/A")} &bull; '
            f'<strong>Sim P/L:</strong> <span class="tm-mono">{html.escape(pnl_disp)}</span> &bull; '
            f'<strong>TP Dist:</strong> {html.escape(tp_disp)}'
            f'</div>',
            unsafe_allow_html=True,
        )

        st_col1, st_col2 = st.columns(2, gap="medium")
        with st_col1:
            st.markdown(
                '<div class="tm-sync-card" style="border-top:2.5px solid #145A42;">'
                '<div class="tm-sync-head">'
                '<span class="tm-sync-title">Setup Strengths (Deterministic)</span>'
                '<span class="tm-badge tm-badge-synced" style="text-transform:none;">Live Math</span>'
                '</div>'
                '<ul style="margin:0.35rem 0 0 1.05rem;padding:0;font-size:0.80rem;line-height:1.48;color:#253044;">'
                + "".join(f'<li style="margin-bottom:0.25rem;">{item}</li>' for item in strength_bullets)
                + '</ul></div>'
                f'<div class="tm-notice-box tm-notice-warning" style="margin-bottom:0;">'
                f'<strong>Risk Adherence Assessment (Pre-Check):</strong> '
                f'{html.escape(risk_status["stop_loss_status"])}<br/>'
                f'<span style="font-size:0.79rem;">{html.escape(risk_status["overall_verification_note"])}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with st_col2:
            st.markdown(
                '<div class="tm-sync-card" style="border-top:2.5px solid #C6A04A;">'
                '<div class="tm-sync-head">'
                '<span class="tm-sync-title">Watchouts &amp; Completeness</span>'
                '<span class="tm-badge tm-badge-pending" style="text-transform:none;">Pre-Flight</span>'
                '</div>'
                '<ul style="margin:0.35rem 0 0 1.05rem;padding:0;font-size:0.80rem;line-height:1.48;color:#253044;">'
                + "".join(f'<li style="margin-bottom:0.25rem;">{item}</li>' for item in watchout_bullets[:5])
                + '</ul></div>'
                f'<div class="tm-sync-card">'
                f'<div class="tm-sync-head">'
                f'<span class="tm-sync-title">Lessons Learned &amp; Pre-Commitment Preview</span>'
                f'</div>'
                f'<div class="tm-sync-meta">{html.escape(lesson_preview)}</div>'
                f'</div>'
                f'<div class="tm-sync-card" style="margin-bottom:0;">'
                f'<div class="tm-sync-head">'
                f'<span class="tm-sync-title">Chart Evidence &amp; Hindsight Recall Readiness</span>'
                f'{build_status_badge_html("Awaiting Review", "info", with_dot=False)}'
                f'</div>'
                f'<div class="tm-sync-meta">'
                f'<strong>Before Chart:</strong> {html.escape(before_label)} &bull; '
                f'<strong>After Chart:</strong> {html.escape(after_label)}<br/>'
                f'Clicking <strong>Review Proposed Decision</strong> retrieves relevant Hindsight experiences, '
                f'analyses optional chart screenshots (Gemini Primary), and unlocks closed-loop Hindsight lesson retention.'
                f'</div></div>',
                unsafe_allow_html=True,
            )


def render_decision_review() -> None:
    """Render the TradeMind AI Decision Review two-column trade analysis workspace."""
    apply_royal_heritage_theme()
    _init_decision_review_state()

    with st.container(border=True, key="decision_card_header_banner"):
        h_col1, h_col2 = st.columns([1.75, 1.0], vertical_alignment="center")
        with h_col1:
            st.markdown(
                """
                <h1 class="tm-hero-title">AI Decision Review</h1>
                <div class="tm-hero-subtitle">
                    Stress-test a simulated setup before entry or audit a completed execution against your Hindsight history.
                </div>
                """,
                unsafe_allow_html=True,
            )
        with h_col2:
            review_mode = (
                st.segmented_control(
                    "Review Scope",
                    options=_REVIEW_MODES,
                    default="Pre-Trade Review",
                    selection_mode="single",
                    required=True,
                    key="decision_input_review_mode",
                    help="Exit Price is optional for Pre-Trade Review and required for Completed-Trade Review.",
                )
                or "Pre-Trade Review"
            )

    render_gold_divider()

    left_col, right_col = st.columns([1.12, 1.0], gap="medium")

    with left_col:
        # STEP 1 — SIMULATED TRADE SETUP
        with st.container(border=True, key="decision_step_card_details"):
            _render_step_banner(
                1,
                "Simulated Trade Setup",
                "Deterministic distance, R:R, and simulated P/L calculation",
                "record",
            )

            col1, col2 = st.columns(2, gap="small")
            with col1:
                symbol = st.text_input(
                    "Pair / Symbol",
                    placeholder="Example: EURUSD, MSFT, AAPL",
                    key="decision_input_symbol",
                    help="Enter the simulated instrument or currency pair.",
                )
            with col2:
                direction = st.selectbox(
                    "Direction",
                    ["BUY", "SELL"],
                    key="decision_input_direction",
                )

            col3, col4 = st.columns(2, gap="small")
            with col3:
                trade_date = st.date_input(
                    "Trade Date",
                    value=date.today(),
                    key="decision_input_date",
                )
            with col4:
                trading_session = st.selectbox(
                    "Trading Session",
                    _TRADING_SESSIONS,
                    index=2,
                    key="decision_input_session",
                    help="Select the active session (Asian, London, or New York).",
                )

            p_col1, p_col2 = st.columns(2, gap="small")
            with p_col1:
                entry_price = st.number_input(
                    "Planned Entry",
                    min_value=0.0001,
                    value=100.0,
                    step=0.01,
                    format="%.4f",
                    key="decision_input_entry",
                )
            with p_col2:
                stop_loss = st.number_input(
                    "Stop Loss",
                    min_value=0.0,
                    value=None,
                    step=0.01,
                    format="%.4f",
                    placeholder="Optional SL",
                    key="decision_input_stop",
                    help="Must be below Entry Price for BUY, or above Entry Price for SELL.",
                )

            p_col3, p_col4 = st.columns(2, gap="small")
            with p_col3:
                take_profit = st.number_input(
                    "Take Profit",
                    min_value=0.0,
                    value=None,
                    step=0.01,
                    format="%.4f",
                    placeholder="Optional TP",
                    key="decision_input_tp",
                    help="Must be above Entry Price for BUY, or below Entry Price for SELL.",
                )
            with p_col4:
                exit_placeholder = (
                    "Required (completed)"
                    if review_mode == "Completed-Trade Review"
                    else "Optional (pre-trade)"
                )
                exit_price = st.number_input(
                    "Exit Price",
                    min_value=0.0,
                    value=None,
                    step=0.01,
                    format="%.4f",
                    placeholder=exit_placeholder,
                    key="decision_input_exit",
                    help="Optional for pre-trade review; required only for completed-trade review.",
                )

            p_col5, p_col6 = st.columns(2, gap="small")
            with p_col5:
                quantity = st.number_input(
                    "Quantity",
                    min_value=0.0,
                    value=1.0,
                    step=0.1,
                    format="%.2f",
                    placeholder="e.g. 0.10",
                    key="decision_input_qty",
                    help="Position size in lots or units.",
                )
            with p_col6:
                strategy = st.text_input(
                    "Trading Strategy",
                    placeholder="e.g. Opening Range Pullback",
                    key="decision_input_strategy",
                )

            live_calcs = compute_trade_calculations(
                direction=direction,
                entry_price=entry_price,
                exit_price=exit_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                quantity=quantity,
            )
            _render_live_calculations(live_calcs)

        # STEP 4 — CHART SCREENSHOT UPLOAD (balanced alongside Setup in Left Column)
        with st.container(border=True, key="decision_step_card_charts"):
            _render_step_banner(
                4,
                "Chart Snapshot Upload",
                "Optional PNG, JPG, or JPEG evidence (analysed in memory only)",
                "market",
            )
            st.markdown(
                '<div class="tm-notice-box tm-notice-warning">'
                '<strong>Vision Provider Required:</strong> Chart-image analysis requires a compatible vision-capable AI provider '
                '(Gemini Primary). Text-only Ollama fallback analyses trade math and memories without processing chart images.'
                '</div>',
                unsafe_allow_html=True,
            )

            up_col1, up_col2 = st.columns(2, gap="small")
            with up_col1:
                with st.container(border=True, key="decision_upload_box_before"):
                    before_file = st.file_uploader(
                        "Before-Trade Chart Evidence",
                        type=["png", "jpg", "jpeg"],
                        key="decision_before_chart_uploader",
                        help="Upload the chart screenshot captured before entering the simulated trade.",
                    )
                    before_image, before_err = extract_uploaded_image(
                        before_file, "Before-Trade Chart Evidence"
                    )
                    if before_err:
                        st.error(before_err)
                    elif before_image:
                        st.image(
                            before_file,
                            caption=f"Uploaded: {before_image['name']} ({before_image['size_kb']} KB)",
                            width="stretch",
                        )

            with up_col2:
                with st.container(border=True, key="decision_upload_box_after"):
                    after_file = st.file_uploader(
                        "After-Trade Chart Evidence",
                        type=["png", "jpg", "jpeg"],
                        key="decision_after_chart_uploader",
                        help="Upload the chart screenshot captured after the simulated trade.",
                    )
                    after_image, after_err = extract_uploaded_image(
                        after_file, "After-Trade Chart Evidence"
                    )
                    if after_err:
                        st.error(after_err)
                    elif after_image:
                        st.image(
                            after_file,
                            caption=f"Uploaded: {after_image['name']} ({after_image['size_kb']} KB)",
                            width="stretch",
                        )

    with right_col:
        # STEP 2 — TRADER PSYCHOLOGY
        with st.container(border=True, key="decision_step_card_psychology"):
            _render_step_banner(
                2,
                "Trader Psychology",
                "Select all mindset states that describe how you approached this setup",
                "assistant",
            )

            selected_mindsets = st.pills(
                "Mindset Chips (Multi-Select)",
                options=st.session_state.decision_mindset_options,
                selection_mode="multi",
                key="decision_mindset_pills",
            ) or []

            cm_col1, cm_col2 = st.columns([3.0, 1.05], vertical_alignment="bottom")
            with cm_col1:
                st.text_input(
                    "Add Custom Mindset",
                    placeholder="Example: Impatient, Overconfident...",
                    key="decision_custom_mindset_input",
                )
            with cm_col2:
                st.button(
                    "Add",
                    key="decision_add_mindset_btn",
                    type="secondary",
                    on_click=_handle_add_custom_mindset,
                    width="stretch",
                )

            feedback = st.session_state.get("decision_custom_mindset_feedback")
            if feedback:
                fb_kind, fb_msg = feedback
                if fb_kind == "error":
                    st.error(fb_msg)
                else:
                    st.caption(fb_msg)
                st.session_state.decision_custom_mindset_feedback = None

        # STEP 3 — TRADE EXPLANATION
        with st.container(border=True, key="decision_step_card_explanation"):
            _render_step_banner(
                3,
                "Trade Explanation & Risk Rules",
                "Document thesis, predefined risk rules, and pre-commitment notes",
                "journal",
            )

            reason = st.text_area(
                "Reason for Entering the Trade",
                placeholder="Why are you evaluating or taking this simulated setup?",
                height=84,
                key="decision_input_reason",
            )
            notes = st.text_area(
                "Notes / Lesson Learned",
                placeholder="Record setup notes, execution observations, or pre-commitment criteria...",
                height=84,
                key="decision_input_notes",
            )
            risk_rule = st.text_input(
                "Predefined Risk Rule",
                placeholder="Example: Max 20.00 loss per simulated trade, minimum 1:2 R:R, fixed SL",
                key="decision_input_risk_rule",
            )

        # STEP 5 — AI PROVIDER & SUBMIT ACTION
        if st.session_state.get("decision_ollama_status") is None:
            st.session_state.decision_ollama_status = check_ollama_status()

        with st.container(border=True, key="decision_ai_provider_card"):
            _render_step_banner(
                5,
                "AI Provider Selection",
                "Gemini (Primary) supports charts; Ollama runs local text analysis",
                "assistant",
            )
            selected_provider = (
                st.segmented_control(
                    "AI Provider",
                    options=list(AI_PROVIDERS),
                    selection_mode="single",
                    required=True,
                    key="decision_ai_provider",
                    on_change=_on_decision_provider_change,
                    help="Gemini (Primary) supports chart screenshot analysis. Ollama (Local Fallback) runs locally using qwen2.5:3b for text analysis.",
                )
                or PROVIDER_GEMINI
            )

            ollama_status = st.session_state.decision_ollama_status
            render_ollama_status_strip(ollama_status)

            prov_col1, prov_col2 = st.columns([1.9, 1.35], vertical_alignment="center")
            with prov_col1:
                st.caption("Local fallback status check for text-only Ollama model:")
            with prov_col2:
                if st.button(
                    "Refresh Ollama Status",
                    key="decision_ollama_refresh_btn",
                    type="secondary",
                    width="stretch",
                ):
                    st.session_state.decision_ollama_status = check_ollama_status()
                    ollama_status = st.session_state.decision_ollama_status

            switch_notice = st.session_state.get("decision_provider_switch_notice")
            if switch_notice:
                st.info(switch_notice)

            if selected_provider == PROVIDER_OLLAMA:
                _, configured_ollama_model = get_ollama_config()
                if before_image or after_image:
                    st.warning(
                        f"Text-Only Local Model ({configured_ollama_model}): Uploaded chart screenshots will NOT "
                        f"be sent automatically to Ollama because {configured_ollama_model} is a text model. "
                        "Chart-image analysis requires a compatible vision model. Your trade parameters, mindset, "
                        "risk rules, CSV records, and Hindsight memories will still be analysed."
                    )
                else:
                    st.info(
                        f"Ollama (Local Fallback — {configured_ollama_model}) selected for local text-based analysis. "
                        "Hindsight-retrieved memories and CSV records remain active."
                    )
                if not ollama_status.get("ready"):
                    st.caption(f"Local Ollama note: {ollama_status.get('detail', 'Service not ready.')}")

            submitted = st.button(
                "Review Proposed Decision",
                key="decision_review_submit_btn",
                type="primary",
                width="stretch",
            )

    fallback_triggered = bool(st.session_state.pop("decision_ollama_trigger_after_429", False))
    should_run_review = submitted or fallback_triggered

    if should_run_review:
        if submitted:
            st.session_state.decision_provider_switch_notice = None
            st.session_state.decision_last_quota_failed = False

        if selected_provider == PROVIDER_GEMINI and (before_err or after_err):
            st.session_state.decision_review_result = None
            st.error("Stage failed: Chart image upload validation — please fix the upload issue above before running the AI review.")
        else:
            config_error_msg = None
            if selected_provider == PROVIDER_OLLAMA:
                current_model = get_ollama_config()[1]
            else:
                current_model, config_error_msg = _safe_get_gemini_model()

            cooldown = st.session_state.get("decision_gemini_cooldown")
            now_mono = time.monotonic()

            if selected_provider == PROVIDER_GEMINI and config_error_msg:
                st.session_state.decision_review_result = None
                st.error(
                    "Stage failed: Gemini model configuration. "
                    f"{config_error_msg} Set GEMINI_MODEL to a supported model (for example, gemini-3.5-flash-lite) in .env, "
                    "or switch to Ollama (Local Fallback). Your entered form values and uploaded images have been preserved."
                )
                st.caption("Provider: Gemini (Primary) • Category: Invalid Configuration • Error type: ValueError")
            elif (
                selected_provider == PROVIDER_GEMINI
                and isinstance(cooldown, dict)
                and cooldown.get("model") == current_model
                and now_mono < float(cooldown.get("until", 0.0))
            ):
                remaining = float(cooldown["until"]) - now_mono
                st.session_state.decision_review_result = None
                st.session_state.decision_last_quota_failed = True
                st.error(
                    "Gemini API quota or rate limit reached. "
                    "Please check your API usage limits and try again later. "
                    f"(Cooldown active for ~{_format_duration(remaining)} to avoid repeated rapid retries.)"
                )
                st.caption("Error category: Quota / Rate Limit • HTTP 429 (RESOURCE_EXHAUSTED)")
            else:
                with st.status("Starting AI Decision Review...", expanded=True) as status_box:
                    def _update_stage_progress(stage_message: str) -> None:
                        status_box.update(label=stage_message, state="running")
                        status_box.write(stage_message)

                    review_result = run_decision_review(
                        symbol=symbol,
                        direction=direction,
                        trade_date=trade_date,
                        trading_session=trading_session,
                        entry_price=entry_price,
                        exit_price=exit_price,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        quantity=quantity,
                        strategy=strategy,
                        mindsets=selected_mindsets,
                        reason=reason,
                        notes=notes,
                        risk_rule=risk_rule,
                        before_image=before_image,
                        after_image=after_image,
                        review_mode=review_mode,
                        provider=selected_provider,
                        memory_cache=st.session_state.decision_hindsight_cache,
                        review_cache=st.session_state.decision_review_cache,
                        status_callback=_update_stage_progress,
                    )

                    if review_result["success"]:
                        if selected_provider == PROVIDER_GEMINI:
                            st.session_state.decision_gemini_cooldown = None
                            st.session_state.decision_last_quota_failed = False
                        status_label = (
                            "Loaded cached AI Decision Review from this session."
                            if review_result.get("from_cache")
                            else f"AI Decision Review completed via {selected_provider}."
                        )
                        status_box.update(
                            label=status_label,
                            state="complete",
                            expanded=False,
                        )
                    else:
                        failed_stage = review_result.get("stage") or "AI Decision Review"
                        status_box.update(
                            label=f"Failed during: {failed_stage}",
                            state="error",
                            expanded=True,
                        )

                if review_result["success"]:
                    st.session_state.decision_review_result = review_result
                    if review_result.get("from_cache"):
                        st.info(
                            "Loaded cached AI Decision Review from this session (0 additional AI or Hindsight requests used)."
                        )
                    else:
                        st.success(
                            f"AI Decision Review completed using {selected_provider} and your Hindsight memories."
                        )
                else:
                    st.session_state.decision_review_result = None
                    retry_after = review_result.get("retry_after_seconds")
                    is_quota_err = (
                        selected_provider == PROVIDER_GEMINI
                        and (
                            review_result.get("is_quota_error")
                            or review_result.get("error_category") == "Quota / Rate Limit"
                            or review_result.get("status_code") == 429
                        )
                    )
                    if is_quota_err:
                        st.session_state.decision_last_quota_failed = True
                        if retry_after:
                            st.session_state.decision_gemini_cooldown = {
                                "model": current_model,
                                "until": time.monotonic() + float(retry_after),
                            }

                    failed_stage = review_result.get("stage") or "AI Decision Review"
                    st.error(f"Stage failed: {failed_stage}. {review_result['error']}")
                    meta_parts = []
                    if review_result.get("provider"):
                        meta_parts.append(f"Provider: {review_result['provider']}")
                    if review_result.get("error_category"):
                        meta_parts.append(f"Category: {review_result['error_category']}")
                    if review_result.get("status_code"):
                        meta_parts.append(f"HTTP {review_result['status_code']}")
                    if review_result.get("api_status"):
                        meta_parts.append(review_result["api_status"])
                    if review_result.get("error_type"):
                        meta_parts.append(f"Error type: {review_result['error_type']}")
                    if meta_parts:
                        st.caption(" • ".join(meta_parts))

    if st.session_state.get("decision_last_quota_failed") and selected_provider == PROVIDER_GEMINI:
        _, fallback_ollama_model = get_ollama_config()
        with st.container(border=True, key="decision_429_fallback_box"):
            st.warning(
                f"Gemini returned an HTTP 429 quota/rate-limit error. TradeMind will never switch AI providers "
                f"without telling you. You can explicitly switch to local Ollama ({fallback_ollama_model}) below "
                "to run a text-based review using your preserved inputs and retrieved Hindsight memories."
            )
            if before_image or after_image:
                st.caption(
                    f"Chart images note: {fallback_ollama_model} is a text model, so uploaded chart screenshots "
                    "will NOT be sent automatically; chart-image analysis requires a compatible vision model."
                )
            st.button(
                f"Switch to {PROVIDER_OLLAMA} ({fallback_ollama_model}) for Text Review",
                key="decision_switch_ollama_btn",
                type="primary",
                on_click=_activate_ollama_fallback_for_review,
                width="stretch",
            )

    render_gold_divider()

    review_result = st.session_state.get("decision_review_result")
    if review_result and review_result.get("success"):
        head_col, clear_col = st.columns([3.4, 0.9], vertical_alignment="center")
        with head_col:
            render_section_header(
                "AI Decision Analysis",
                icon_name="review",
                subtitle="Evidence & deterministic math separated from AI interpretations",
            )
        with clear_col:
            if st.button(
                "Clear Review",
                key="decision_review_clear_btn",
                type="secondary",
                width="stretch",
            ):
                st.session_state.decision_review_result = None
                st.rerun()

        _render_review_sections(review_result)
        render_gold_divider()
        _render_hindsight_retention_panel(review_result)
    else:
        _render_analysis_standby_panel(
            symbol=symbol,
            direction=direction,
            trade_date=trade_date,
            trading_session=trading_session,
            entry_price=entry_price,
            exit_price=exit_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            quantity=quantity,
            strategy=strategy,
            reason=reason,
            notes=notes,
            review_mode=review_mode,
            live_calcs=live_calcs,
            selected_mindsets=selected_mindsets,
            risk_rule=risk_rule,
            before_image=before_image,
            after_image=after_image,
            selected_provider=selected_provider,
        )

    render_gold_divider()

    render_disclaimer_footer(
        "Educational simulated-trading workspace only. "
        "TradeMind does not connect to brokers, execute real-money trades, predict markets, or provide personalised investment advice."
    )
