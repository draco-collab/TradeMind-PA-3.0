import html
import time

import streamlit as st

from components.theme import (
    apply_royal_heritage_theme,
    build_status_badge_html,
    get_gold_icon_svg,
    render_disclaimer_footer,
    render_gold_divider,
    render_ollama_status_strip,
    render_section_header,
)
from services.assistant_logic import (
    _safe_journal_row_count,
    ask_trademind,
    get_memory_cache_version,
)
from services.gemini_service import get_gemini_model
from services.ollama_service import (
    AI_PROVIDERS,
    PROVIDER_GEMINI,
    PROVIDER_OLLAMA,
    check_ollama_status,
    get_ollama_config,
    sanitize_error_text,
)

_STARTER_PROMPTS = [
    "What patterns appear in my recent winning trades?",
    "Which risk rules did I follow in past trades?",
    "How has my breakout strategy performed so far?",
]

_EDU_STARTER_PROMPTS = [
    "What is the difference between expectancy and win rate in a trading journal?",
    "Why is a predefined stop-loss important in simulated trading?",
    "How does revenge trading affect risk-reward discipline?",
]

_QUERY_MODES = ["Personal-Memory Query", "Educational Question"]


def _format_cooldown_seconds(seconds: float) -> str:
    total = max(1, int(round(seconds)))
    mins, secs = divmod(total, 60)
    return f"{mins}m {secs}s" if mins else f"{secs}s"


def _safe_get_gemini_model() -> tuple[str | None, str | None]:
    """Resolve the configured Gemini model safely without raising an uncaught UI exception."""
    try:
        return get_gemini_model(), None
    except ValueError as error:
        safe_detail = sanitize_error_text(str(error)) or "Invalid GEMINI_MODEL configuration."
        return None, safe_detail


def _build_memory_reference_card_html(index: int, memory: dict) -> str:
    """Build Ivory Royal HTML for a retrieved Hindsight memory card preserving real provenance."""
    icon_svg = get_gold_icon_svg("memory", size=14)
    safe_text = html.escape(str(memory.get("text", ""))).replace("\n", "<br/>")
    safe_type = html.escape(str(memory.get("type") or "memory").replace("_", " "))

    doc_ids = list(memory.get("source_document_ids") or [])
    if memory.get("document_id") and memory["document_id"] not in doc_ids:
        doc_ids.insert(0, memory["document_id"])

    tags = [str(t).strip() for t in (memory.get("tags") or []) if str(t).strip()]
    timestamp = memory.get("occurred_start") or memory.get("mentioned_at")
    meta = memory.get("metadata") or {}
    symbol_val = str(meta.get("symbol") or "").strip().upper() if isinstance(meta, dict) else ""

    chips: list[str] = []
    if doc_ids:
        doc_disp = ", ".join(doc_ids[:2]) + (f" (+{len(doc_ids) - 2})" if len(doc_ids) > 2 else "")
        chips.append(
            f'<span class="tm-mono" style="display:inline-flex;align-items:center;font-size:0.68rem;font-weight:600;'
            f'color:#315B91;background:rgba(49,91,145,0.09);border:1px solid rgba(49,91,145,0.24);'
            f'border-radius:999px;padding:0.08rem 0.48rem;">Doc ID: {html.escape(doc_disp)}</span>'
        )
    if timestamp:
        chips.append(
            f'<span class="tm-mono" style="display:inline-flex;align-items:center;font-size:0.68rem;font-weight:500;'
            f'color:rgba(37,48,68,0.78);background:#FAF8F3;border:1px solid #DCD7CA;'
            f'border-radius:999px;padding:0.08rem 0.48rem;">Recorded: {html.escape(str(timestamp)[:19])}</span>'
        )
    if symbol_val:
        chips.append(
            f'<span style="display:inline-flex;align-items:center;font-size:0.66rem;font-weight:700;'
            f'color:#145A42;background:rgba(20,90,66,0.09);border:1px solid rgba(20,90,66,0.24);'
            f'border-radius:999px;padding:0.06rem 0.45rem;">{html.escape(symbol_val)}</span>'
        )
    if meta.get("outcome") and meta.get("outcome") != "unspecified":
        chips.append(
            f'<span style="display:inline-flex;align-items:center;font-size:0.66rem;font-weight:600;'
            f'color:#145A42;background:rgba(20,90,66,0.08);border:1px solid rgba(20,90,66,0.22);'
            f'border-radius:999px;padding:0.06rem 0.45rem;">Outcome: {html.escape(str(meta["outcome"]))}</span>'
        )
    if meta.get("risk_adherence") and meta.get("risk_adherence") != "not_evaluated":
        chips.append(
            f'<span style="display:inline-flex;align-items:center;font-size:0.66rem;font-weight:600;'
            f'color:#253044;background:#E9ECEF;border:1px solid #D6DCE2;'
            f'border-radius:999px;padding:0.06rem 0.45rem;">Risk: {html.escape(str(meta["risk_adherence"]))}</span>'
        )
    for tag in tags[:5]:
        chips.append(
            f'<span style="display:inline-flex;align-items:center;font-size:0.66rem;font-weight:600;'
            f'color:#82621A;background:rgba(229,211,161,0.34);border:1px solid #C6A04A;'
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
    if source_exp and " ".join(str(source_exp).split()).lower() != " ".join(str(memory.get("text", "")).split()).lower():
        safe_src = html.escape(str(source_exp)).replace("\n", "<br/>")
        source_block = (
            '<div style="margin-top:0.5rem;padding:0.48rem 0.72rem;background:#FAF8F3;'
            'border:1px solid #E6E2D8;border-left:3px solid #145A42;border-radius:6px;'
            'font-size:0.80rem;line-height:1.45;color:#253044;">'
            '<div style="font-size:0.66rem;font-weight:700;text-transform:uppercase;'
            'letter-spacing:0.07em;color:#145A42;margin-bottom:0.18rem;">'
            'Original Retained Experience</div>'
            f'{safe_src}</div>'
        )

    linked_facts = memory.get("linked_facts") or []
    linked_block = ""
    if linked_facts and not source_block:
        linked_lines = []
        for lf in linked_facts[:2]:
            if isinstance(lf, dict) and lf.get("text"):
                lf_doc = f" [Doc: {html.escape(str(lf['document_id']))}]" if lf.get("document_id") else ""
                linked_lines.append(f"&bull; {html.escape(str(lf['text']))}{lf_doc}")
        if linked_lines:
            linked_block = (
                '<div style="margin-top:0.45rem;padding:0.45rem 0.70rem;background:#FAF8F3;'
                'border-left:3px solid #C6A04A;border-radius:6px;font-size:0.79rem;color:#253044;">'
                '<div style="font-size:0.66rem;font-weight:700;text-transform:uppercase;'
                'letter-spacing:0.07em;color:#82621A;margin-bottom:0.16rem;">'
                'Underlying Recorded Facts</div>'
                + "<br/>".join(linked_lines)
                + "</div>"
            )

    return (
        f'<div class="tm-memory-insight-card">'
        f'<div class="tm-memory-insight-meta">'
        f'<span class="tm-memory-insight-label">{icon_svg}<span>Recorded Memory #{index}</span></span>'
        f'<span class="tm-memory-type-pill">{safe_type}</span>'
        f'</div>'
        f'{chip_row}'
        f'<div class="tm-memory-insight-text">{safe_text}</div>'
        f'{source_block}{linked_block}'
        f'</div>'
    )


def _render_retrieved_memories(
    memories: list,
    expanded: bool = False,
    *,
    question_scope: str | None = None,
    evidence_summary: dict | None = None,
) -> None:
    """Render retrieved Hindsight memories and provenance cleanly inside a collapsible panel."""
    with st.expander(f"View Hindsight Memory Evidence & Provenance ({len(memories)})", expanded=expanded):
        if memories:
            badge_icon = get_gold_icon_svg("memory", size=14)
            st.markdown(
                f'<div class="tm-memory-highlight-banner">{badge_icon}'
                "<span>Recorded Hindsight Evidence (Distinct from AI Interpretation Above)</span></div>",
                unsafe_allow_html=True,
            )
            if isinstance(evidence_summary, dict) and evidence_summary.get("caution_note"):
                st.caption(f"Evidence note: {evidence_summary['caution_note']}")
            cards_html = [
                _build_memory_reference_card_html(idx, memory)
                for idx, memory in enumerate(memories, start=1)
                if isinstance(memory, dict) and memory.get("text")
            ]
            if cards_html:
                st.markdown("".join(cards_html), unsafe_allow_html=True)
        else:
            if question_scope == "general":
                st.info(
                    "No personal Hindsight memories matched or were used for this general educational answer."
                )
            else:
                st.write("No relevant previous Hindsight memories were retrieved for this question.")


def _render_assistant_turn(message: dict, *, expanded_evidence: bool = False) -> None:
    """Render an assistant chat response clearly separating AI analysis from recorded Hindsight facts."""
    memories = message.get("memories") or []
    evidence_summary = message.get("evidence_summary") or {}
    question_scope = message.get("question_scope") or "personal"
    fact_highlights = message.get("recorded_facts_highlights") or []

    tier = evidence_summary.get("evidence_tier") or (
        "consistent_multi" if len(memories) >= 3 else ("single_source" if len(memories) == 1 else "none")
    )
    if not memories:
        if question_scope == "general":
            ev_badge_cls = "tm-role-badge-missing"
            ev_badge_text = "Educational Concept &bull; No Personal Hindsight Evidence Used"
        elif question_scope == "mixed":
            ev_badge_cls = "tm-role-badge-missing"
            ev_badge_text = "Mixed Query &bull; 0 Personal Records Found"
        else:
            ev_badge_cls = "tm-role-badge-missing"
            ev_badge_text = "0 Hindsight Memories Retrieved"
    else:
        conf_label = html.escape(str(evidence_summary.get("confidence_label") or f"{len(memories)} Record(s)"))
        ev_badge_cls = (
            "tm-role-badge-evidence"
            if evidence_summary.get("pattern_analysis_supported")
            else ("tm-role-badge-missing" if tier in {"conflicting", "weak_relevance"} else "tm-role-badge-evidence")
        )
        ev_badge_text = f"{conf_label} ({len(memories)} record(s))"

    st.markdown(
        f'<div style="display:flex;flex-wrap:wrap;gap:0.45rem;align-items:center;margin-bottom:0.45rem;">'
        f'<span class="tm-role-badge-ai">AI Analysis &amp; Interpretation</span>'
        f'<span class="{ev_badge_cls}">{ev_badge_text}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if memories and fact_highlights:
        top_refs = "<br/>".join(f"&bull; {html.escape(line)}" for line in fact_highlights[:2])
        more_note = (
            f'<div style="margin-top:0.25rem;font-size:0.75rem;color:rgba(37,48,68,0.72);">'
            f'+ {len(memories) - 2} additional record(s) in Memory Evidence below.</div>'
            if len(memories) > 2
            else ""
        )
        st.markdown(
            f'<div class="tm-recorded-facts-box" style="margin-bottom:0.55rem;">'
            f'<strong>Referenced Hindsight Records (Facts):</strong><br/>{top_refs}{more_note}'
            f'</div>',
            unsafe_allow_html=True,
        )

    if evidence_summary.get("has_contradictions") and evidence_summary.get("contradiction_notes"):
        st.caption(f"Evidence caution: {evidence_summary['contradiction_notes'][0]}")
    elif memories and evidence_summary.get("caution_note"):
        st.caption(f"Evidence caution: {evidence_summary['caution_note']}")

    st.markdown(message["content"])

    meta_parts = []
    if message.get("provider"):
        model_note = f" ({message['model']})" if message.get("model") else ""
        meta_parts.append(f"AI Provider: {message['provider']}{model_note}")
    if message.get("from_cache"):
        meta_parts.append("Session Cache")
    if meta_parts:
        st.caption(" • ".join(meta_parts))

    if "memories" in message:
        _render_retrieved_memories(
            memories,
            expanded=expanded_evidence,
            question_scope=question_scope,
            evidence_summary=evidence_summary,
        )


def _init_assistant_state() -> None:
    """Initialize chat history, caches, provider selection, and fallback state for AI Assistant."""
    if "trademind_chat" not in st.session_state:
        st.session_state.trademind_chat = []
    if "assistant_ai_provider" not in st.session_state:
        st.session_state.assistant_ai_provider = PROVIDER_GEMINI
    if "assistant_ollama_status" not in st.session_state:
        st.session_state.assistant_ollama_status = None
    if "assistant_provider_switch_notice" not in st.session_state:
        st.session_state.assistant_provider_switch_notice = None
    if "assistant_last_quota_context" not in st.session_state:
        st.session_state.assistant_last_quota_context = None
    if "assistant_trigger_ollama_retry" not in st.session_state:
        st.session_state.assistant_trigger_ollama_retry = False
    if "assistant_recall_cache" not in st.session_state:
        st.session_state.assistant_recall_cache = {}
    if "assistant_response_cache" not in st.session_state:
        st.session_state.assistant_response_cache = {}
    if "assistant_cache_version" not in st.session_state:
        st.session_state.assistant_cache_version = None
    if "assistant_gemini_cooldown" not in st.session_state:
        st.session_state.assistant_gemini_cooldown = None


def _sync_assistant_cache_version() -> None:
    """Invalidate Assistant recall/response session caches whenever new Journal or Decision Review memories are saved."""
    decision_save = st.session_state.get("decision_hindsight_save_state")
    decision_doc_id = (
        decision_save.get("document_id")
        if isinstance(decision_save, dict) and decision_save.get("memory_saved")
        else None
    )
    current_version = (
        get_memory_cache_version(),
        _safe_journal_row_count(),
        decision_doc_id,
    )
    if st.session_state.get("assistant_cache_version") != current_version:
        recall_cache = st.session_state.get("assistant_recall_cache")
        if isinstance(recall_cache, dict):
            recall_cache.clear()
        resp_cache = st.session_state.get("assistant_response_cache")
        if isinstance(resp_cache, dict):
            resp_cache.clear()
        st.session_state.assistant_last_quota_context = None
        st.session_state.assistant_cache_version = current_version


def _on_assistant_provider_change() -> None:
    """Refresh Ollama readiness when switching providers and clear old notices."""
    selected = st.session_state.get("assistant_ai_provider") or PROVIDER_GEMINI
    st.session_state.assistant_provider_switch_notice = None
    if selected == PROVIDER_OLLAMA:
        st.session_state.assistant_ollama_status = check_ollama_status()


def _activate_assistant_ollama_fallback() -> None:
    """Explicitly switch AI Assistant to local Ollama to answer the last blocked Gemini question."""
    _, ollama_model = get_ollama_config()
    st.session_state.assistant_ai_provider = PROVIDER_OLLAMA
    st.session_state.assistant_ollama_status = check_ollama_status()
    st.session_state.assistant_provider_switch_notice = (
        f"AI provider switched from {PROVIDER_GEMINI} to {PROVIDER_OLLAMA} "
        f"(model: {ollama_model}) for text-based response generation using your retrieved Hindsight memories."
    )
    st.session_state.assistant_trigger_ollama_retry = True


def _render_state_reference_panel(
    *,
    selected_provider: str,
    active_gemini_model: str | None,
    gemini_config_error: str | None,
    ollama_status: dict,
    cooldown: dict | None,
) -> None:
    """Render genuine live system-state telemetry in the right-side Assistant State Reference panel."""
    with st.container(border=True, key="assistant_state_ref_panel"):
        render_section_header(
            "Assistant State Reference",
            icon_name="shield",
            subtitle="Live runtime state & safeguards",
        )
        recall_cache = st.session_state.get("assistant_recall_cache") or {}
        cache_count = len(recall_cache) if isinstance(recall_cache, dict) else 0
        now_mono = time.monotonic()
        in_cooldown = (
            isinstance(cooldown, dict)
            and cooldown.get("model") == active_gemini_model
            and now_mono < float(cooldown.get("until", 0.0))
        )

        # 1. Loading / Recall State
        load_badge = build_status_badge_html("Ready", "synced")
        load_desc = (
            f"Queries retrieve Hindsight records once per prompt ({cache_count} cached query key(s) in session)."
        )

        # 2. Provider Error / Fallback State
        if gemini_config_error:
            prov_badge = build_status_badge_html("Config Issue", "error")
            prov_desc = f"Gemini config warning active ({gemini_config_error}). Ollama fallback available."
        elif in_cooldown:
            rem = _format_cooldown_seconds(float(cooldown["until"]) - now_mono)
            prov_badge = build_status_badge_html(f"Cooldown ({rem})", "error")
            prov_desc = "Gemini HTTP 429 rate-limit cooldown active. Switch explicitly to Ollama for text mode."
        elif selected_provider == PROVIDER_OLLAMA:
            prov_badge = build_status_badge_html("Fallback Active", "pending")
            prov_desc = "Using local Ollama text model with retrieved Hindsight records."
        else:
            ollama_lbl = "Ready" if ollama_status.get("ready") else "Offline"
            prov_badge = build_status_badge_html("Standby • Gemini", "synced")
            prov_desc = f"Gemini primary active ({active_gemini_model or 'Configured'}); Ollama fallback is {ollama_lbl}."

        # 3. Empty-Memory State
        chat_hist = st.session_state.get("trademind_chat") or []
        last_assistant = next((m for m in reversed(chat_hist) if m.get("role") == "assistant"), None)
        last_empty_personal = (
            isinstance(last_assistant, dict)
            and last_assistant.get("question_scope") == "personal"
            and len(last_assistant.get("memories") or []) == 0
        )
        empty_badge = (
            build_status_badge_html("Triggered", "pending")
            if last_empty_personal
            else build_status_badge_html("Safeguard On", "info")
        )
        empty_desc = (
            "If 0 personal Hindsight records match a personal query, TradeMind refuses to invent trades; "
            "educational questions run with a zero-personal-evidence badge."
        )

        st.markdown(
            f"""
            <div class="tm-sync-card">
                <div class="tm-sync-head">
                    <span class="tm-sync-title">Loading &amp; Recall State</span>
                    {load_badge}
                </div>
                <div class="tm-sync-meta">{html.escape(load_desc)}</div>
            </div>
            <div class="tm-sync-card">
                <div class="tm-sync-head">
                    <span class="tm-sync-title">Provider Error / Fallback</span>
                    {prov_badge}
                </div>
                <div class="tm-sync-meta">{html.escape(prov_desc)}</div>
            </div>
            <div class="tm-sync-card" style="margin-bottom:0;">
                <div class="tm-sync-head">
                    <span class="tm-sync-title">Empty-Memory State</span>
                    {empty_badge}
                </div>
                <div class="tm-sync-meta">{html.escape(empty_desc)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_assistant():
    apply_royal_heritage_theme()
    _init_assistant_state()
    _sync_assistant_cache_version()

    if st.session_state.get("assistant_ollama_status") is None:
        st.session_state.assistant_ollama_status = check_ollama_status()

    ollama_status = st.session_state.assistant_ollama_status or {}
    active_gemini_model, gemini_config_error = _safe_get_gemini_model()

    gemini_pill = (
        build_status_badge_html(f"Gemini: Config Error", "error")
        if gemini_config_error
        else build_status_badge_html(f"Gemini: {active_gemini_model} (Primary)", "synced")
    )
    ollama_pill = (
        build_status_badge_html("Ollama (Fallback Ready)", "ai")
        if ollama_status.get("ready")
        else build_status_badge_html(f"Ollama ({ollama_status.get('status_label', 'Offline')})", "pending")
    )

    with st.container(border=True, key="chart_assistant_header_card"):
        h_left, h_right = st.columns([1.85, 1.15], vertical_alignment="center")
        with h_left:
            st.markdown(
                """
                <h1 class="tm-hero-title">AI Behavioural Assistant</h1>
                <div class="tm-hero-subtitle">
                    Historical Hindsight evidence is strictly separated from AI-generated interpretation.
                </div>
                """,
                unsafe_allow_html=True,
            )
        with h_right:
            st.markdown(
                f'<div style="display:flex;flex-wrap:wrap;gap:0.45rem;justify-content:flex-end;">'
                f"{gemini_pill}{ollama_pill}</div>",
                unsafe_allow_html=True,
            )

    render_gold_divider()

    chat_col, ref_col = st.columns([1.95, 1.0], gap="medium")

    with chat_col:
        with st.container(border=True, key="assistant_ai_provider_card"):
            query_mode = (
                st.segmented_control(
                    "Query Focus",
                    options=_QUERY_MODES,
                    default=_QUERY_MODES[0],
                    selection_mode="single",
                    required=True,
                    key="assistant_query_mode",
                    help="Personal queries ground answers in Hindsight records; educational questions run without requiring stored history.",
                )
                or _QUERY_MODES[0]
            )
            selected_provider = (
                st.segmented_control(
                    "AI Provider",
                    options=list(AI_PROVIDERS),
                    selection_mode="single",
                    required=True,
                    key="assistant_ai_provider",
                    on_change=_on_assistant_provider_change,
                    help="Gemini (Primary) is default. Switch to Ollama (Local Fallback) for local text-based analysis.",
                )
                or PROVIDER_GEMINI
            )

            c_col1, c_col2 = st.columns([2.4, 1.1], vertical_alignment="center")
            with c_col1:
                bypass_cache = st.checkbox(
                    "Refresh from Hindsight & AI (bypass session cache)",
                    value=False,
                    key="assistant_bypass_cache_checkbox",
                )
            with c_col2:
                if st.button(
                    "Refresh Ollama Status",
                    key="assistant_ollama_refresh_btn",
                    type="secondary",
                    width="stretch",
                ):
                    st.session_state.assistant_ollama_status = check_ollama_status()
                    ollama_status = st.session_state.assistant_ollama_status

            render_ollama_status_strip(ollama_status)

            if selected_provider == PROVIDER_OLLAMA:
                _, configured_ollama_model = get_ollama_config()
                st.caption(
                    f"Local fallback active ({configured_ollama_model}, text-only). "
                    "Hindsight memories will be retrieved and passed to your local model."
                )

        switch_notice = st.session_state.get("assistant_provider_switch_notice")
        if switch_notice:
            st.info(switch_notice)

        selected_starter = None
        if not st.session_state.trademind_chat:
            active_starters = (
                _STARTER_PROMPTS
                if query_mode == _QUERY_MODES[0]
                else _EDU_STARTER_PROMPTS
            )
            cols = st.columns(len(active_starters))
            for idx, (col, prompt_text) in enumerate(zip(cols, active_starters)):
                with col:
                    if st.button(
                        prompt_text,
                        key=f"assistant_starter_{idx}",
                        type="secondary",
                        width="stretch",
                    ):
                        selected_starter = prompt_text

        for message in st.session_state.trademind_chat:
            with st.chat_message(message["role"]):
                if message["role"] == "assistant":
                    _render_assistant_turn(message, expanded_evidence=False)
                else:
                    st.markdown(message["content"])

        chat_placeholder = (
            "Ask TradeMind about your recorded simulated trades..."
            if query_mode == _QUERY_MODES[0]
            else "Ask an educational trading discipline or risk-management question..."
        )
        typed_question = st.chat_input(chat_placeholder)
        user_submitted_question = typed_question or selected_starter
        fallback_retry_ctx = (
            st.session_state.assistant_last_quota_context
            if st.session_state.pop("assistant_trigger_ollama_retry", False)
            else None
        )

        if user_submitted_question:
            st.session_state.assistant_last_quota_context = None
            st.session_state.assistant_provider_switch_notice = None
            st.session_state.trademind_chat.append(
                {
                    "role": "user",
                    "content": user_submitted_question,
                }
            )

            with st.chat_message("user"):
                st.markdown(user_submitted_question)

            with st.chat_message("assistant"):
                runtime_gemini_model: str | None = None
                runtime_gemini_err: str | None = None
                if selected_provider == PROVIDER_GEMINI:
                    runtime_gemini_model, runtime_gemini_err = _safe_get_gemini_model()

                cooldown = st.session_state.get("assistant_gemini_cooldown")
                now_mono = time.monotonic()

                if selected_provider == PROVIDER_GEMINI and runtime_gemini_err:
                    st.warning(
                        "Gemini model configuration is invalid. "
                        f"{runtime_gemini_err} Set GEMINI_MODEL to a supported model (for example, gemini-3.5-flash-lite) in .env, "
                        "or switch to Ollama (Local Fallback) to continue without losing your question."
                    )
                    st.caption("Stage failed: Gemini Model Configuration • Invalid Configuration")
                elif (
                    selected_provider == PROVIDER_GEMINI
                    and isinstance(cooldown, dict)
                    and cooldown.get("model") == runtime_gemini_model
                    and now_mono < float(cooldown.get("until", 0.0))
                ):
                    remaining = float(cooldown["until"]) - now_mono
                    st.error(
                        "Gemini API quota or rate limit reached (HTTP 429). "
                        "Please check your API usage limits or switch to Ollama (Local Fallback). "
                        f"(Cooldown active for ~{_format_cooldown_seconds(remaining)}.)"
                    )
                    st.session_state.assistant_last_quota_context = {
                        "question": user_submitted_question,
                        "memories": None,
                    }
                else:
                    spinner_label = (
                        f"Recalling Hindsight memories and analysing via {selected_provider}..."
                    )
                    with st.spinner(spinner_label):
                        result = ask_trademind(
                            user_submitted_question,
                            provider=selected_provider,
                            memory_cache=st.session_state.assistant_recall_cache,
                            response_cache=st.session_state.assistant_response_cache,
                            bypass_cache=bool(bypass_cache),
                        )

                    if result["success"]:
                        if selected_provider == PROVIDER_GEMINI:
                            st.session_state.assistant_gemini_cooldown = None
                        assistant_entry = {
                            "role": "assistant",
                            "content": result["answer"],
                            "memories": result.get("memories", []),
                            "provider": result.get("provider", selected_provider),
                            "model": result.get("model"),
                            "question_scope": result.get("question_scope", "personal"),
                            "evidence_summary": result.get("evidence_summary") or {},
                            "recorded_facts_highlights": result.get("recorded_facts_highlights") or [],
                            "from_cache": bool(result.get("from_cache")),
                        }
                        _render_assistant_turn(
                            assistant_entry,
                            expanded_evidence=bool(assistant_entry["memories"]),
                        )
                        st.session_state.trademind_chat.append(assistant_entry)
                    else:
                        st.error(result["answer"])
                        err_meta = []
                        if result.get("stage"):
                            err_meta.append(f"Stage failed: {result['stage']}")
                        if result.get("error_category"):
                            err_meta.append(result["error_category"])
                        if err_meta:
                            st.caption(" • ".join(err_meta))

                        if result.get("is_quota_error"):
                            retry_after = result.get("retry_after_seconds")
                            if retry_after:
                                st.session_state.assistant_gemini_cooldown = {
                                    "model": runtime_gemini_model,
                                    "until": time.monotonic() + float(retry_after),
                                }
                            st.session_state.assistant_last_quota_context = {
                                "question": user_submitted_question,
                                "memories": result.get("memories") or [],
                            }
                            if result.get("memories"):
                                _render_retrieved_memories(
                                    result["memories"],
                                    expanded=False,
                                    question_scope=result.get("question_scope"),
                                    evidence_summary=result.get("evidence_summary"),
                                )
                        elif result.get("memories"):
                            _render_retrieved_memories(
                                result["memories"],
                                expanded=False,
                                question_scope=result.get("question_scope"),
                                evidence_summary=result.get("evidence_summary"),
                            )

        elif fallback_retry_ctx and selected_provider == PROVIDER_OLLAMA:
            retry_question = fallback_retry_ctx["question"]
            reused_memories = fallback_retry_ctx.get("memories")
            with st.chat_message("assistant"):
                with st.spinner("Reusing Hindsight memories with local Ollama fallback..."):
                    result = ask_trademind(
                        retry_question,
                        provider=PROVIDER_OLLAMA,
                        pre_retrieved_memories=(
                            reused_memories if isinstance(reused_memories, list) else None
                        ),
                        memory_cache=st.session_state.assistant_recall_cache,
                        response_cache=st.session_state.assistant_response_cache,
                    )

                if result["success"]:
                    st.session_state.assistant_last_quota_context = None
                    assistant_entry = {
                        "role": "assistant",
                        "content": result["answer"],
                        "memories": result.get("memories", []),
                        "provider": result.get("provider", PROVIDER_OLLAMA),
                        "model": result.get("model"),
                        "question_scope": result.get("question_scope", "personal"),
                        "evidence_summary": result.get("evidence_summary") or {},
                        "recorded_facts_highlights": result.get("recorded_facts_highlights") or [],
                        "from_cache": bool(result.get("from_cache")),
                    }
                    _render_assistant_turn(
                        assistant_entry,
                        expanded_evidence=bool(assistant_entry["memories"]),
                    )
                    st.session_state.trademind_chat.append(assistant_entry)
                else:
                    st.error(result["answer"])

        quota_ctx = st.session_state.get("assistant_last_quota_context")
        if quota_ctx and selected_provider == PROVIDER_GEMINI:
            _, fallback_ollama_model = get_ollama_config()
            with st.container(border=True, key="assistant_429_fallback_box"):
                st.warning(
                    f"Gemini returned HTTP 429 quota exhaustion. TradeMind did not switch providers silently. "
                    f"You can explicitly switch to Ollama ({fallback_ollama_model}) to answer your last question "
                    "using the already-retrieved Hindsight memories."
                )
                st.button(
                    f"Switch to {PROVIDER_OLLAMA} ({fallback_ollama_model}) for Last Question",
                    key="assistant_switch_ollama_btn",
                    type="primary",
                    on_click=_activate_assistant_ollama_fallback,
                    width="stretch",
                )

    with ref_col:
        _render_state_reference_panel(
            selected_provider=selected_provider,
            active_gemini_model=active_gemini_model,
            gemini_config_error=gemini_config_error,
            ollama_status=ollama_status,
            cooldown=st.session_state.get("assistant_gemini_cooldown"),
        )

    render_gold_divider()

    render_disclaimer_footer(
        "TradeMind provides educational analysis of simulated trading experiences. "
        "It does not provide real-money trading instructions or financial advice."
    )
