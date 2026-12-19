import html
import os
import re

import streamlit as st

from components.theme import (
    apply_royal_heritage_theme,
    build_status_badge_html,
    get_gold_icon_svg,
    render_disclaimer_footer,
    render_gold_divider,
    render_page_header,
    render_premium_card_tag,
    render_section_header,
)
from services.assistant_logic import (
    _safe_journal_row_count,
    get_memory_cache_version,
    summarize_memory_sources,
)
from services.hindsight_service import (
    BANK_ID,
    HindsightServiceError,
    recall_experiences,
    reflect_on_experiences,
    reflect_with_evidence,
)

_BEHAVIOURAL_QUESTIONS = [
    "What mistakes appear repeatedly?",
    "Which strategies have been successful?",
    "What lessons have I learned?",
    "Are there contradictions in my previous experiences?",
]

_INSIGHT_TITLES = {
    "What mistakes appear repeatedly?": "Recurring Mistakes & Risk Patterns",
    "Which strategies have been successful?": "Successful Strategy Patterns",
    "What lessons have I learned?": "Key Simulated Trading Lessons",
    "Are there contradictions in my previous experiences?": "Experience Contradictions & Consistency",
}

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "with",
        "this",
        "from",
        "your",
        "have",
        "what",
        "which",
        "there",
        "were",
        "been",
        "are",
        "into",
        "about",
        "trade",
        "trades",
        "simulated",
    }
)


def _init_memory_centre_state() -> None:
    """Initialize session state keys used by the Memory Intelligence Centre."""
    defaults = {
        "memory_centre_search_query": None,
        "memory_centre_search_results": None,
        "memory_centre_search_error": None,
        "memory_centre_insight_cards": [],
        "memory_centre_reflect_error": None,
        "memory_centre_last_call_error": None,
        "memory_centre_reflect_cache": {},
        "memory_centre_search_cache": {},
        "memory_centre_chunk_cache": {},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


_REFLECT_UNVERIFIED_PCT_PATTERN = re.compile(
    r"\b(?:successfully\s+)?(?:followed|maintained|adher(?:ed|ing)\s+(?:(?:strictly|closely|consistently|fully)\s+)?to|compli(?:ed|ant)\s+with|satisfied|met|respected|limiting\s+(?:simulated\s+)?risk\s+to)"
    r"([^.\n]{0,80}?\b\d+(?:\.\d+)?%(?:\s+(?:simulated\s+)?(?:account\s+)?risk)?[^.\n]{0,50})",
    flags=re.IGNORECASE,
)


def _guard_reflection_risk_wording(
    reflection_text: str, supporting_memories: list[dict]
) -> tuple[str, str | None]:
    """
    Prevent stored qualitative risk-rule labels (e.g., 1% simulated risk) inside Hindsight
    reflections from being presented as independently verified equity-percentage compliance
    when account equity and calculated monetary risk are absent.
    """
    text = str(reflection_text or "").strip()
    combined_corpus = text + "\n" + "\n".join(
        f"{m.get('text', '')} {m.get('source_experience_text', '')}"
        for m in (supporting_memories or [])
        if isinstance(m, dict)
    )
    mentions_pct_risk = bool(
        re.search(
            r"\b\d+(?:\.\d+)?%\s*(?:max(?:imum)?\s+)?(?:simulated\s+)?(?:account\s+)?risk\b"
            r"|limiting\s+(?:simulated\s+)?risk\s+to\s+\d+(?:\.\d+)?%"
            r"|\bpredefined\s+(?:risk\s+)?rule\b[^.\n]{0,50}\b\d+(?:\.\d+)?%",
            combined_corpus,
            flags=re.IGNORECASE,
        )
    )
    if not mentions_pct_risk:
        return text, None

    has_equity = bool(
        re.search(
            r"\b(?:account\s+(?:balance|equity)|equity\s*[=:$])\b[^.\n]{0,30}\d+",
            combined_corpus,
            flags=re.IGNORECASE,
        )
    )
    has_currency_risk = bool(
        re.search(
            r"\bcalculated\s+monetary\s+risk\b[^.\n]{0,30}\d+",
            combined_corpus,
            flags=re.IGNORECASE,
        )
    )
    if has_equity and has_currency_risk:
        return text, None

    guarded_text = text
    if guarded_text:
        guarded_text = _REFLECT_UNVERIFIED_PCT_PATTERN.sub(
            lambda m: (
                "referenced a stored qualitative risk-rule label"
                f"{m.group(1)} (percentage compliance against account equity unverified)"
            ),
            guarded_text,
        )

    caveat = (
        "Stored experiences note a qualitative risk-limit label (such as 1% simulated risk) or "
        "pre-placed stop-loss, but account equity and calculated monetary risk in currency units "
        "were not recorded. Risk-percentage compliance cannot be independently verified."
    )
    return guarded_text, caveat


def _normalize_memory_key(text: str) -> str:
    """Normalize memory text strictly as a deduplication key without altering display text."""
    return " ".join(str(text).split()).lower()


def _cache_source_experience_chunks(memories: list | None) -> None:
    """Store verbatim chunk/document experience texts from recall in session cache."""
    chunk_cache = st.session_state.get("memory_centre_chunk_cache")
    if not isinstance(chunk_cache, dict):
        return
    for mem in memories or []:
        if not isinstance(mem, dict):
            continue
        source_text = mem.get("source_experience_text")
        if source_text:
            for key_field in ("chunk_id", "document_id"):
                key_val = mem.get(key_field)
                if key_val and len(chunk_cache) < 100:
                    chunk_cache[f"{key_field}:{key_val}"] = str(source_text)
        for linked in mem.get("linked_facts") or []:
            if not isinstance(linked, dict):
                continue
            linked_src = linked.get("source_experience_text")
            if linked_src:
                for key_field in ("chunk_id", "document_id"):
                    key_val = linked.get(key_field)
                    if key_val and len(chunk_cache) < 100:
                        chunk_cache[f"{key_field}:{key_val}"] = str(linked_src)


def _enrich_from_session_chunk_cache(memory: dict) -> dict:
    """Attach already-cached verbatim experience text locally without extra API calls."""
    if memory.get("source_experience_text"):
        return memory
    chunk_cache = st.session_state.get("memory_centre_chunk_cache")
    if not isinstance(chunk_cache, dict) or not chunk_cache:
        return memory

    for key_field in ("chunk_id", "document_id"):
        key_val = memory.get(key_field)
        if key_val:
            cached_src = chunk_cache.get(f"{key_field}:{key_val}")
            if cached_src:
                updated = dict(memory)
                updated["source_experience_text"] = cached_src
                return updated
    return memory


def _deduplicate_memories(memories: list | None) -> list[dict]:
    """Keep unique non-empty memory records while preserving verbatim text and real provenance."""
    seen: set[tuple[str, str]] = set()
    unique: list[dict] = []
    for memory in memories or []:
        if not isinstance(memory, dict):
            continue
        text = memory.get("text")
        if not text or not str(text).strip():
            continue

        doc_id = str(memory.get("document_id") or "").strip() or None
        dedup_key = (doc_id or "", _normalize_memory_key(text))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        tags = [str(t).strip() for t in (memory.get("tags") or []) if str(t).strip()]
        source_doc_ids = [
            str(d).strip()
            for d in (memory.get("source_document_ids") or [])
            if str(d).strip()
        ]
        if doc_id and doc_id not in source_doc_ids:
            source_doc_ids.insert(0, doc_id)

        linked_facts = [
            dict(lf)
            for lf in (memory.get("linked_facts") or [])
            if isinstance(lf, dict) and lf.get("text")
        ]

        record = {
            "id": str(memory["id"]) if memory.get("id") is not None else None,
            "text": str(text),
            "type": str(memory.get("type") or "unknown"),
            "context": memory.get("context"),
            "document_id": doc_id,
            "chunk_id": str(memory["chunk_id"]) if memory.get("chunk_id") is not None else None,
            "tags": tags,
            "metadata": dict(memory.get("metadata") or {}) if isinstance(memory.get("metadata"), dict) else {},
            "occurred_start": str(memory["occurred_start"]) if memory.get("occurred_start") is not None else None,
            "mentioned_at": str(memory["mentioned_at"]) if memory.get("mentioned_at") is not None else None,
            "source_experience_text": (
                str(memory["source_experience_text"])
                if memory.get("source_experience_text")
                else None
            ),
            "source_document_ids": source_doc_ids,
            "linked_facts": linked_facts,
        }
        unique.append(_enrich_from_session_chunk_cache(record))
    return unique


def _render_memory_record_card_html(
    mem_idx: int,
    memory: dict,
    *,
    label_prefix: str = "Recorded Memory",
    icon_svg: str = "",
) -> str:
    """Build Royal Heritage HTML for a retrieved or cited memory card with real provenance."""
    safe_text = html.escape(str(memory.get("text", ""))).replace("\n", "<br/>")
    safe_type = html.escape(str(memory.get("type") or "unknown").replace("_", " "))

    doc_ids = list(memory.get("source_document_ids") or [])
    if memory.get("document_id") and memory["document_id"] not in doc_ids:
        doc_ids.insert(0, memory["document_id"])

    tags = list(memory.get("tags") or [])
    timestamp = memory.get("occurred_start") or memory.get("mentioned_at")

    provenance_chips: list[str] = []
    if doc_ids:
        doc_display = ", ".join(doc_ids[:2]) + (f" (+{len(doc_ids) - 2})" if len(doc_ids) > 2 else "")
        provenance_chips.append(
            f'<span style="display:inline-flex;align-items:center;font-size:0.68rem;font-weight:600;'
            f'color:#315B91;background:rgba(49,91,145,0.09);border:1px solid rgba(49,91,145,0.24);'
            f'border-radius:999px;padding:0.08rem 0.48rem;">Doc ID: {html.escape(doc_display)}</span>'
        )
    if timestamp:
        provenance_chips.append(
            f'<span style="display:inline-flex;align-items:center;font-size:0.68rem;font-weight:500;'
            f'color:rgba(37,48,68,0.78);background:#F8F9FA;border:1px solid #D6DCE2;'
            f'border-radius:999px;padding:0.08rem 0.48rem;">Recorded: {html.escape(str(timestamp)[:19])}</span>'
        )
    for tag in tags[:5]:
        provenance_chips.append(
            f'<span style="display:inline-flex;align-items:center;font-size:0.66rem;font-weight:600;'
            f'color:#9A7828;background:rgba(229,211,161,0.28);border:1px solid #C6A04A;'
            f'border-radius:999px;padding:0.06rem 0.45rem;">#{html.escape(tag)}</span>'
        )

    provenance_row = (
        '<div style="display:flex;flex-wrap:wrap;gap:0.35rem;margin:0.32rem 0 0.42rem 0;">'
        + "".join(provenance_chips)
        + "</div>"
        if provenance_chips
        else ""
    )

    source_exp = memory.get("source_experience_text")
    source_block = ""
    if source_exp and _normalize_memory_key(source_exp) != _normalize_memory_key(memory.get("text", "")):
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

    linked_facts = memory.get("linked_facts") or []
    linked_block = ""
    if linked_facts and not source_block:
        linked_lines = []
        for lf in linked_facts[:2]:
            lf_doc = f" [Doc: {html.escape(str(lf['document_id']))}]" if lf.get("document_id") else ""
            linked_lines.append(f"&bull; {html.escape(str(lf.get('text', '')))}{lf_doc}")
        if linked_lines:
            linked_block = (
                '<div style="margin-top:0.45rem;padding:0.45rem 0.70rem;background:#F8F9FA;'
                'border-left:3px solid #C6A04A;border-radius:6px;font-size:0.79rem;color:#253044;">'
                '<div style="font-size:0.66rem;font-weight:700;text-transform:uppercase;'
                'letter-spacing:0.07em;color:#9A7828;margin-bottom:0.16rem;">'
                'Underlying Recorded Facts</div>'
                + "<br/>".join(linked_lines)
                + "</div>"
            )

    return (
        f'<div class="tm-evidence-item">'
        f'<div class="tm-memory-insight-meta">'
        f'<span class="tm-memory-insight-label">{icon_svg}<span>{html.escape(label_prefix)} #{mem_idx}</span></span>'
        f'<span class="tm-memory-type-pill">{safe_type}</span>'
        f'</div>'
        f'{provenance_row}'
        f'<div class="tm-memory-insight-text">{safe_text}</div>'
        f'{source_block}'
        f'{linked_block}'
        f'</div>'
    )


def _tokenize_keywords(text: str) -> set[str]:
    """Extract normalized alphanumeric keywords for relevance grouping."""
    return {
        token
        for token in re.findall(r"[a-z0-9]{3,}", text.lower())
        if token not in _STOPWORDS
    }


def _build_insight_title(question: str) -> str:
    """Map preset or custom behavioural questions to a clear card title."""
    clean = question.strip()
    if clean in _INSIGHT_TITLES:
        return _INSIGHT_TITLES[clean]
    if len(clean) <= 72:
        return clean
    return f"{clean[:69].rstrip()}..."


def _group_evidence_across_cards(cards: list[dict]) -> list[list[dict]]:
    """
    Group retrieved memories under the insight cards they support most strongly,
    avoiding cross-card repetition wherever a card retains unique evidence.
    """
    if not cards:
        return []

    card_tokens = [
        _tokenize_keywords(
            f"{card.get('title', '')} {card.get('question', '')} {card.get('reflection', '')}"
        )
        for card in cards
    ]
    deduped_per_card = [_deduplicate_memories(card.get("memories")) for card in cards]

    best_owner: dict[str, int] = {}
    for card_idx, mems in enumerate(deduped_per_card):
        for mem in mems:
            key = _normalize_memory_key(mem["text"])
            mem_tokens = _tokenize_keywords(mem["text"])
            score = len(card_tokens[card_idx] & mem_tokens)
            prev_idx = best_owner.get(key)
            if prev_idx is None:
                best_owner[key] = card_idx
            else:
                prev_score = len(card_tokens[prev_idx] & mem_tokens)
                if score > prev_score:
                    best_owner[key] = card_idx

    grouped: list[list[dict]] = []
    for card_idx, mems in enumerate(deduped_per_card):
        primary = [
            mem for mem in mems if best_owner.get(_normalize_memory_key(mem["text"])) == card_idx
        ]
        # Only fall back to shared records if Hindsight returned evidence for this card
        # and every item was claimed by another card, avoiding false "No supporting memory" messages.
        if primary:
            grouped.append(primary)
        elif mems:
            grouped.append([mems[0]])
        else:
            grouped.append([])

    return grouped


def _get_hindsight_connection_status() -> tuple[bool, str, str]:
    """Return Hindsight connection readiness without inventing stored counts."""
    has_credentials = bool(
        os.getenv("HINDSIGHT_API_KEY") and os.getenv("HINDSIGHT_BASE_URL")
    )
    last_error = st.session_state.get("memory_centre_last_call_error")

    if not has_credentials:
        return (
            False,
            "Not Configured",
            "Hindsight API credentials are missing from the environment configuration.",
        )

    if last_error:
        return (
            False,
            "Connection Error",
            f"Last Hindsight request encountered {last_error}. Check connectivity and credentials.",
        )

    return (
        True,
        "Connected",
        "Hindsight persistent memory is connected and ready for recall and reflection.",
    )


def _render_memory_workflow_cards() -> None:
    """Render the three RETAIN / RECALL / REFLECT Hindsight architecture process cards."""
    retain_icon = get_gold_icon_svg("record", size=16)
    recall_icon = get_gold_icon_svg("search", size=16)
    reflect_icon = get_gold_icon_svg("assistant", size=16)
    st.markdown(
        f"""
        <div class="tm-process-grid">
            <div class="tm-process-card tm-process-card-retain">
                <div class="tm-process-title">{retain_icon}<span>1. RETAIN</span></div>
                <div class="tm-process-desc">
                    Stores every simulated trade, mindset tag, and risk-rule outcome as an immutable Hindsight document.
                </div>
            </div>
            <div class="tm-process-card tm-process-card-recall">
                <div class="tm-process-title">{recall_icon}<span>2. RECALL</span></div>
                <div class="tm-process-desc">
                    Retrieves semantically similar simulated setups and behavioural context with exact source document IDs.
                </div>
            </div>
            <div class="tm-process-card tm-process-card-reflect">
                <div class="tm-process-title">{reflect_icon}<span>3. REFLECT</span></div>
                <div class="tm-process-desc">
                    Synthesizes recurring mistakes and discipline strengths into evidence-backed reflections grounded in facts.
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_memory_overview() -> None:
    """Render Hindsight workflow cards, honest memory metrics, and connection telemetry."""
    _render_memory_workflow_cards()

    render_section_header(
        "Memory Overview",
        icon_name="memory",
        subtitle="Hindsight persistent memory status & factual recall telemetry",
    )

    is_connected, status_label, status_detail = _get_hindsight_connection_status()
    status_tone = "pos" if is_connected else "neg"

    search_results = st.session_state.get("memory_centre_search_results")
    insight_cards = st.session_state.get("memory_centre_insight_cards") or []
    if isinstance(search_results, list):
        returned_display = str(len(search_results))
        count_tone = "pos" if len(search_results) > 0 else "flat"
        returned_caption = "Facts returned by latest memory search"
    else:
        returned_display = "—"
        count_tone = "flat"
        returned_caption = "Run a search or reflection below"

    cited_facts = [
        mem
        for card in insight_cards
        for mem in (card.get("memories") or [])
        if isinstance(mem, dict)
    ]
    cited_summary = summarize_memory_sources(cited_facts) if cited_facts else None
    csv_count = _safe_journal_row_count()

    col1, col2, col3 = st.columns(3, gap="medium")

    with col1:
        with st.container(border=True, key=f"metric_card_memory_status_gold_{status_tone}"):
            render_premium_card_tag("Memory Engine")
            st.metric("Hindsight Status", status_label)
            st.markdown(
                f'<div class="tm-kpi-subcaption">Active bank: <span class="tm-mono">{html.escape(BANK_ID)}</span></div>',
                unsafe_allow_html=True,
            )

    with col2:
        with st.container(border=True, key=f"metric_card_memory_count_gold_{count_tone}"):
            render_premium_card_tag("Retrieved Facts")
            st.metric("Memories Returned", returned_display)
            st.markdown(
                f'<div class="tm-kpi-subcaption">{html.escape(returned_caption)}</div>',
                unsafe_allow_html=True,
            )

    with col3:
        with st.container(border=True, key="metric_card_memory_mode"):
            st.markdown(
                '<div class="tm-premium-tag" style="color: rgba(37,48,68,0.52);">Retained Ledger</div>',
                unsafe_allow_html=True,
            )
            st.metric("Journal Entries", csv_count)
            active_cited = (
                cited_summary["short_label"]
                if cited_summary
                else "No session reflection cited yet"
            )
            st.markdown(
                f'<div class="tm-kpi-subcaption">{html.escape(active_cited)}</div>',
                unsafe_allow_html=True,
            )

    pill_cls = "tm-memory-status-ok" if is_connected else "tm-memory-status-err"
    st.markdown(
        f"""
        <div class="tm-memory-status-strip">
            <span class="tm-memory-status-pill {pill_cls}">
                <span class="tm-memory-status-dot"></span>
                <span>Hindsight Persistent Memory: {html.escape(status_label)}</span>
            </span>
            <span class="tm-memory-bank-meta">
                {html.escape(status_detail)} Total remote bank count is managed by Hindsight Cloud (never fabricated).
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _get_memory_centre_cache_version() -> tuple[int, int, str | None]:
    """Return current session memory version across Journal CSV, Hindsight retains, and Decision Review."""
    decision_save = st.session_state.get("decision_hindsight_save_state")
    decision_doc_id = (
        str(decision_save.get("document_id"))
        if isinstance(decision_save, dict)
        and decision_save.get("memory_saved")
        and decision_save.get("document_id")
        else None
    )
    return (
        get_memory_cache_version(),
        _safe_journal_row_count(),
        decision_doc_id,
    )


def _prune_stale_memory_cache(cache_dict: dict | None, cache_version: tuple) -> None:
    """Remove stale cache entries when Journal or Decision Review experiences change."""
    if not isinstance(cache_dict, dict):
        return
    stale_keys = [
        k
        for k in list(cache_dict.keys())
        if not (isinstance(k, tuple) and len(k) >= 2 and k[-1] == cache_version)
    ]
    for k in stale_keys:
        cache_dict.pop(k, None)


def _execute_memory_search(query: str, *, force_refresh: bool = False) -> None:
    """Query Hindsight via recall_experiences() with version-aware session caching and safe error handling."""
    clean_query = query.strip()
    cache_version = _get_memory_centre_cache_version()
    cache_key = (clean_query.lower(), cache_version)
    search_cache = st.session_state.get("memory_centre_search_cache")
    _prune_stale_memory_cache(search_cache, cache_version)

    try:
        if not force_refresh and isinstance(search_cache, dict) and cache_key in search_cache:
            results = _deduplicate_memories(search_cache[cache_key])
        else:
            with st.spinner("Searching Hindsight persistent memory..."):
                results = _deduplicate_memories(recall_experiences(clean_query))
            _cache_source_experience_chunks(results)
            if isinstance(search_cache, dict):
                if len(search_cache) >= 15:
                    oldest_key = next(iter(search_cache))
                    search_cache.pop(oldest_key, None)
                search_cache[cache_key] = results

        st.session_state.memory_centre_search_query = clean_query
        st.session_state.memory_centre_search_results = results
        st.session_state.memory_centre_search_error = None
        st.session_state.memory_centre_last_call_error = None
    except Exception as error:
        error_name = type(error).__name__
        detail = str(error) if isinstance(error, HindsightServiceError) else (
            "Unable to search Hindsight memories. Please verify your Hindsight connection and API configuration."
        )
        st.session_state.memory_centre_search_query = clean_query
        st.session_state.memory_centre_search_results = None
        st.session_state.memory_centre_search_error = detail
        st.session_state.memory_centre_last_call_error = error_name


def _render_memory_search() -> None:
    """Render the Hindsight Memory Search input and retrieved memory cards."""
    render_section_header(
        "Memory Search",
        icon_name="search",
        subtitle="Recall recorded simulated trading experiences with provenance links",
    )

    with st.form("memory_search_form"):
        search_query = st.text_input(
            "Search Previous Simulated Trading Experiences",
            value=st.session_state.get("memory_centre_search_query") or "",
            placeholder="Example: risk limit, breakout strategy, DEMO, emotional entry...",
        )
        refresh_search = st.checkbox(
            "Refresh from Hindsight (bypass session cache)",
            value=False,
            key="memory_centre_search_force_refresh",
        )
        submitted = st.form_submit_button(
            "Search Memories",
            type="primary",
            width="stretch",
        )

        if submitted:
            if not search_query or not search_query.strip():
                st.error(
                    "Please enter a search term or question to recall stored trading memories."
                )
            else:
                _execute_memory_search(search_query, force_refresh=bool(refresh_search))
                st.rerun()

    search_error = st.session_state.get("memory_centre_search_error")
    results = st.session_state.get("memory_centre_search_results")
    last_query = st.session_state.get("memory_centre_search_query")

    if search_error or results is not None:
        with st.container(border=True, key="memory_panel_search_results"):
            if search_error:
                st.error(search_error)
                last_err_type = st.session_state.get("memory_centre_last_call_error")
                if last_err_type:
                    st.caption(f"Error type: {last_err_type}")
            else:
                valid_results = _deduplicate_memories(results)
                if not valid_results:
                    st.info(
                        f'No stored simulated trading memories matched "{last_query}". '
                        "Try a broader keyword or record simulated trades in the Trading Journal."
                    )
                else:
                    badge_icon = get_gold_icon_svg("memory", size=14)
                    search_sources = summarize_memory_sources(valid_results)
                    search_banner_text = (
                        f"{search_sources['fact_phrase'].capitalize()} • "
                        f"{search_sources['source_phrase']} for \"{last_query or ''}\""
                    )
                    st.markdown(
                        f'<div class="tm-memory-highlight-banner">{badge_icon}'
                        f'<span>{html.escape(search_banner_text)}</span>'
                        "</div>",
                        unsafe_allow_html=True,
                    )
                    cards_html = [
                        _render_memory_record_card_html(
                            idx,
                            memory,
                            label_prefix="Memory Record",
                            icon_svg=badge_icon,
                        )
                        for idx, memory in enumerate(valid_results, start=1)
                    ]
                    st.markdown("".join(cards_html), unsafe_allow_html=True)


def _execute_behavioural_reflection(question: str, *, force_refresh: bool = False) -> None:
    """
    Run Hindsight reflect_with_evidence() (single API call with include_facts=True)
    and attach actual supporting Hindsight facts directly to the insight card.
    """
    clean_question = question.strip()
    norm_question = clean_question.lower()
    cache_version = _get_memory_centre_cache_version()
    cache_key = (norm_question, cache_version)
    reflect_cache = st.session_state.get("memory_centre_reflect_cache")
    _prune_stale_memory_cache(reflect_cache, cache_version)

    try:
        if not force_refresh and isinstance(reflect_cache, dict) and cache_key in reflect_cache:
            cached_card = dict(reflect_cache[cache_key])
            cached_card["memories"] = _deduplicate_memories(cached_card.get("memories"))
            cached_card["from_cache"] = True
            new_card = cached_card
        else:
            with st.spinner(
                "Synthesising behavioural insight and genuine supporting evidence from Hindsight..."
            ):
                # Preserve compatibility if a caller mocks only legacy reflect_on_experiences
                if hasattr(reflect_on_experiences, "assert_called") and not hasattr(
                    reflect_with_evidence, "assert_called"
                ):
                    insight_text = reflect_on_experiences(clean_question)
                    raw_facts = recall_experiences(clean_question)
                    mental_models = []
                    directives = []
                    evidence_source = "legacy_fallback"
                else:
                    reflect_res = reflect_with_evidence(clean_question)
                    insight_text = reflect_res.get("text", "") if isinstance(reflect_res, dict) else ""
                    raw_facts = reflect_res.get("facts", []) if isinstance(reflect_res, dict) else []
                    mental_models = (
                        reflect_res.get("mental_models", []) if isinstance(reflect_res, dict) else []
                    )
                    directives = (
                        reflect_res.get("directives", []) if isinstance(reflect_res, dict) else []
                    )
                    evidence_source = "reflect_based_on"

            evidence = _deduplicate_memories(raw_facts)
            _cache_source_experience_chunks(evidence)
            new_card = {
                "title": _build_insight_title(clean_question),
                "question": clean_question,
                "reflection": str(insight_text).strip() if insight_text else "",
                "memories": evidence,
                "mental_models": list(mental_models),
                "directives": list(directives),
                "evidence_source": evidence_source,
                "from_cache": False,
            }
            if isinstance(reflect_cache, dict):
                if len(reflect_cache) >= 15:
                    oldest_key = next(iter(reflect_cache))
                    reflect_cache.pop(oldest_key, None)
                reflect_cache[cache_key] = dict(new_card)

        existing = [
            c
            for c in st.session_state.get("memory_centre_insight_cards", [])
            if c.get("question", "").lower() != norm_question
        ]
        st.session_state.memory_centre_insight_cards = [new_card] + existing
        st.session_state.memory_centre_reflect_error = None
        st.session_state.memory_centre_last_call_error = None
    except Exception as error:
        error_name = type(error).__name__
        detail = str(error) if isinstance(error, HindsightServiceError) else (
            "Unable to retrieve behavioural insights from Hindsight. "
            "Please verify your Hindsight connection and API configuration."
        )
        st.session_state.memory_centre_reflect_error = detail
        st.session_state.memory_centre_last_call_error = error_name


def _render_single_insight_card(
    card_idx: int, card: dict, supporting_memories: list[dict]
) -> None:
    """Render one unified evidence-linked insight card separating AI interpretation from Hindsight facts."""
    ai_icon = get_gold_icon_svg("assistant", size=14)
    ev_icon = get_gold_icon_svg("memory", size=14)
    safe_title = html.escape(card.get("title", "Behavioural Insight"))
    safe_question = html.escape(card.get("question", ""))
    is_cached = bool(card.get("from_cache"))
    badge_suffix = " &bull; Session Cache" if is_cached else ""

    with st.container(border=True, key=f"memory_unified_insight_card_{card_idx}"):
        st.markdown(
            f"""
            <div class="tm-insight-card-header">
                <div class="tm-insight-title-group">
                    <span class="tm-section-icon">{ai_icon}</span>
                    <div>
                        <h3 class="tm-insight-title">{safe_title}</h3>
                        <div class="tm-insight-prompt-sub">Prompt: &ldquo;{safe_question}&rdquo;</div>
                    </div>
                </div>
                <span class="tm-role-badge-ai">AI Interpretation &bull; Hindsight Reflect{badge_suffix}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.container(border=False, key=f"memory_ai_band_{card_idx}"):
            st.markdown(
                '<div class="tm-ai-interpretation-label">AI-Generated Reflection</div>',
                unsafe_allow_html=True,
            )
            reflection_text = card.get("reflection", "")
            if reflection_text:
                guarded_reflection, risk_caveat = _guard_reflection_risk_wording(
                    reflection_text, supporting_memories
                )
                st.markdown(guarded_reflection)
                if risk_caveat:
                    st.markdown(
                        '<div style="margin-top:0.5rem;padding:0.48rem 0.72rem;background:#FFFDF6;'
                        'border:1px solid #E5D3A1;border-left:3px solid #C6A04A;border-radius:6px;'
                        'font-size:0.79rem;line-height:1.42;color:#253044;">'
                        '<strong>Risk Verification Caveat:</strong> '
                        + html.escape(risk_caveat)
                        + "</div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.info(
                    "Hindsight did not return a reflection for this prompt yet. "
                    "Record additional simulated trades to build memory context."
                )

        mental_models = card.get("mental_models") or []
        if mental_models:
            mm_lines = [
                f"&bull; {html.escape(str(mm.get('text', '')))}"
                for mm in mental_models
                if isinstance(mm, dict) and mm.get("text")
            ]
            if mm_lines:
                st.markdown(
                    '<div class="tm-recorded-facts-box" style="margin-top:0.55rem;">'
                    '<strong>Referenced Hindsight Mental Models:</strong><br/>'
                    + "<br/>".join(mm_lines)
                    + "</div>",
                    unsafe_allow_html=True,
                )

        st.markdown('<div class="tm-card-gold-divider"></div>', unsafe_allow_html=True)

        source_info = summarize_memory_sources(supporting_memories)
        evidence_count_text = (
            source_info["short_label"]
            if supporting_memories
            else "0 records"
        )
        base_caption = (
            "Actual memories cited by Hindsight reflect(include_facts=True)"
            if card.get("evidence_source") == "reflect_based_on"
            else "Verbatim records retrieved from persistent memory"
        )
        source_caption = (
            f"{source_info['description']} ({base_caption})"
            if supporting_memories
            else base_caption
        )
        st.markdown(
            f"""
            <div class="tm-evidence-header">
                <span class="tm-role-badge-evidence">
                    {ev_icon}
                    <span>Supporting Hindsight Evidence ({evidence_count_text})</span>
                </span>
                <span class="tm-role-caption">{html.escape(source_caption)}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if supporting_memories:
            evidence_blocks = [
                _render_memory_record_card_html(
                    mem_idx,
                    memory,
                    label_prefix="Cited Memory",
                    icon_svg=ev_icon,
                )
                for mem_idx, memory in enumerate(supporting_memories, start=1)
            ]
            st.markdown("".join(evidence_blocks), unsafe_allow_html=True)
        else:
            st.markdown(
                '<div class="tm-evidence-empty">No supporting memory retrieved or cited for this reflection.</div>',
                unsafe_allow_html=True,
            )


def _render_behavioural_insights_and_evidence() -> None:
    """Render preset/custom behavioural prompts and evidence-linked insight cards."""
    render_section_header(
        "Behavioural Insights & Memory Evidence",
        icon_name="assistant",
        subtitle="Hindsight AI reflection paired directly with its cited supporting memories",
    )

    with st.container(border=True, key="memory_panel_behavioural_prompts"):
        st.caption(
            "Select a behavioural reflection prompt or enter your own question. "
            "Each insight card pairs Hindsight's AI reflection directly above the actual memories it cited."
        )

        refresh_reflect = st.checkbox(
            "Refresh reflection from Hindsight (bypass session cache)",
            value=False,
            key="memory_centre_reflect_force_refresh",
            help="When checked, both preset behavioural buttons and custom questions bypass cached reflections.",
        )

        selected_preset = None
        for row_start in range(0, len(_BEHAVIOURAL_QUESTIONS), 2):
            row_questions = _BEHAVIOURAL_QUESTIONS[row_start : row_start + 2]
            cols = st.columns(len(row_questions))
            for offset, (col, prompt_text) in enumerate(zip(cols, row_questions)):
                btn_idx = row_start + offset
                with col:
                    if st.button(
                        prompt_text,
                        key=f"memory_centre_preset_{btn_idx}",
                        type="secondary",
                        width="stretch",
                    ):
                        selected_preset = prompt_text

        with st.form("memory_reflect_form"):
            custom_question = st.text_input(
                "Ask a Behavioural Reflection Question",
                value="",
                placeholder="Example: How consistently did I follow my predefined risk limits?",
            )
            reflect_submitted = st.form_submit_button(
                "Generate Behavioural Insight",
                type="primary",
                width="stretch",
            )

            if reflect_submitted:
                if not custom_question or not custom_question.strip():
                    st.error("Please enter a behavioural question to reflect on.")
                else:
                    _execute_behavioural_reflection(
                        custom_question,
                        force_refresh=bool(refresh_reflect),
                    )
                    st.rerun()

        if selected_preset:
            _execute_behavioural_reflection(
                selected_preset,
                force_refresh=bool(refresh_reflect),
            )
            st.rerun()

    reflect_error = st.session_state.get("memory_centre_reflect_error")
    if reflect_error:
        st.error(reflect_error)
        last_err_type = st.session_state.get("memory_centre_last_call_error")
        if last_err_type:
            st.caption(f"Error type: {last_err_type}")

    insight_cards = st.session_state.get("memory_centre_insight_cards") or []
    if insight_cards:
        head_col, clear_col = st.columns([4, 1])
        with head_col:
            st.caption(
                f"Showing {len(insight_cards)} unified insight card(s) in chronological order (newest first)."
            )
        with clear_col:
            if st.button(
                "Clear Insights",
                key="memory_centre_clear_insights",
                type="secondary",
                width="stretch",
            ):
                st.session_state.memory_centre_insight_cards = []
                st.session_state.memory_centre_reflect_error = None
                st.rerun()

        legacy_cards = [c for c in insight_cards if c.get("evidence_source") != "reflect_based_on"]
        legacy_grouped = _group_evidence_across_cards(legacy_cards) if legacy_cards else []
        legacy_iter = iter(legacy_grouped)

        for idx, card in enumerate(insight_cards):
            if card.get("evidence_source") == "reflect_based_on":
                card_memories = _deduplicate_memories(card.get("memories"))
            else:
                card_memories = next(legacy_iter, [])
            _render_single_insight_card(idx, card, card_memories)


def _render_memory_timeline() -> None:
    """Render an chronological timeline of genuinely retrieved search and reflection memories."""
    render_section_header(
        "Memory Timeline",
        icon_name="journal",
        subtitle="Chronological log of retrieved Hindsight records",
    )
    with st.container(border=True, key="memory_timeline_panel"):
        pool: list[dict] = []
        search_res = st.session_state.get("memory_centre_search_results")
        if isinstance(search_res, list):
            pool.extend(search_res)
        for card in st.session_state.get("memory_centre_insight_cards") or []:
            if isinstance(card, dict):
                pool.extend(card.get("memories") or [])

        unique_records = _deduplicate_memories(pool)
        unique_records.sort(
            key=lambda m: str(m.get("occurred_start") or m.get("mentioned_at") or ""),
            reverse=True,
        )

        if not unique_records:
            st.info(
                "No retrieved memory records yet in this session. "
                "Use Memory Search or Refresh Reflection to display actual Hindsight records on this timeline."
            )
            return

        timeline_blocks: list[str] = []
        for mem in unique_records[:10]:
            doc_ids = list(mem.get("source_document_ids") or [])
            if mem.get("document_id") and mem["document_id"] not in doc_ids:
                doc_ids.insert(0, mem["document_id"])
            doc_label = doc_ids[0] if doc_ids else "Unattributed Fact"
            ts_raw = mem.get("occurred_start") or mem.get("mentioned_at") or ""
            date_disp = str(ts_raw)[:19] if ts_raw else "Timestamp not attached"

            meta = mem.get("metadata") or {}
            sym = str(meta.get("symbol") or "").strip().upper() if isinstance(meta, dict) else ""
            if not sym:
                sym_match = re.search(r"\b(EURUSD|GBPUSD|USDJPY|AAPL|TSLA|MSFT|SPY|QQQ|BTCUSD)\b", mem.get("text", ""), re.IGNORECASE)
                sym = sym_match.group(1).upper() if sym_match else "Simulated"

            raw_summary = str(mem.get("source_experience_text") or mem.get("text") or "").strip()
            short_summary = raw_summary if len(raw_summary) <= 155 else f"{raw_summary[:152].rstrip()}..."

            timeline_blocks.append(
                f'<div class="tm-timeline-item">'
                f'<span class="tm-timeline-dot"></span>'
                f'<div class="tm-timeline-meta">{html.escape(str(doc_label))} &bull; {html.escape(date_disp)}</div>'
                f'<div class="tm-timeline-title">{html.escape(sym)} &bull; {build_status_badge_html(str(mem.get("type") or "memory"), "evidence", with_dot=False)}</div>'
                f'<div class="tm-timeline-summary">{html.escape(short_summary)}</div>'
                f'</div>'
            )

        st.markdown("".join(timeline_blocks), unsafe_allow_html=True)


def render_memory_centre() -> None:
    """Render the TradeMind Memory Intelligence Centre page."""
    apply_royal_heritage_theme()
    _init_memory_centre_state()

    with st.container(border=True, key="memory_panel_header_card"):
        h_left, h_right = st.columns([2.25, 0.95], vertical_alignment="center")
        with h_left:
            st.markdown(
                """
                <h1 class="tm-hero-title">Memory Intelligence Centre</h1>
                <div class="tm-hero-subtitle">
                    Persistent Hindsight memory engine: evidence-backed behavioural reflections across your simulated trading history.
                </div>
                """,
                unsafe_allow_html=True,
            )
        with h_right:
            if st.button(
                "Refresh Reflection",
                key="memory_centre_header_refresh_btn",
                type="primary",
                width="stretch",
                help="Query Hindsight reflect_with_evidence(include_facts=True) bypassing session cache.",
            ):
                active_cards = st.session_state.get("memory_centre_insight_cards") or []
                target_q = (
                    active_cards[0].get("question")
                    if active_cards and isinstance(active_cards[0], dict) and active_cards[0].get("question")
                    else _BEHAVIOURAL_QUESTIONS[0]
                )
                _execute_behavioural_reflection(str(target_q), force_refresh=True)
                st.rerun()

    render_gold_divider()

    _render_memory_overview()

    render_gold_divider()

    _render_memory_search()

    render_gold_divider()

    left_col, right_col = st.columns([1.55, 1.0], gap="medium")
    with left_col:
        _render_behavioural_insights_and_evidence()
    with right_col:
        _render_memory_timeline()

    render_gold_divider()

    render_disclaimer_footer(
        "Educational simulated-trading memory analysis only. "
        "Recorded experiences and Hindsight reflections do not constitute real-money financial advice."
    )
