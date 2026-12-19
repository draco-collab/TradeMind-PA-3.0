import inspect
import re

from services.hindsight_service import (
    build_structured_trade_memory,
    build_trade_document_id as _build_hindsight_doc_id,
    recall_experiences,
    retain_experience,
)
from services.gemini_service import (
    _is_quota_or_rate_limit_error,
    extract_retry_delay_seconds,
    generate_response,
    get_gemini_model,
)
from services.ollama_service import (
    AI_PROVIDERS,
    PROVIDER_GEMINI,
    PROVIDER_OLLAMA,
    OllamaModelNotFoundError,
    OllamaServiceError,
    OllamaTimeoutError,
    OllamaUnavailableError,
    generate_ollama_response,
    get_ollama_config,
    sanitize_error_text,
)
from services.data_service import DataPersistenceError, load_trades, save_trade


_MEMORY_REVISION_COUNTER = 0

_PERSONAL_SUBJECT_PATTERN = re.compile(
    r"\b(?:my|mine|i|me)\b.*?\b(?:"
    r"trades?|trading|journal|entries|history|past|previous|losses?|wins?|pnl|"
    r"profit|mistakes?|patterns?|habits?|mindset|psychology|discipline|"
    r"risk\s*rules?|rules?|strateg(?:y|ies)|performance|sessions?|decisions?|"
    r"reviews?|experiences?|memories|hindsight|stops?|entries|exits?"
    r")\b"
    r"|\b(?:did\s+i|have\s+i|do\s+i|was\s+i|am\s+i|should\s+i|were\s+my)\b"
    r"|\b(?:previous|past)\s+(?:simulated\s+)?(?:trades?|experiences?|sessions?|mistakes?|wins?|losses?|decisions?)\b"
    r"|\b(?:in\s+my\s+journal|my\s+trading|stored\s+memor(?:y|ies)|you\s+remember)\b",
    flags=re.IGNORECASE,
)

_PERSONAL_ONLY_START_PATTERN = re.compile(
    r"\b(?:what|which|how)\s+(?:is|are|was|were|did|have)\s+my\b",
    flags=re.IGNORECASE,
)

_GENERAL_CONCEPT_PATTERN = re.compile(
    r"\b(?:"
    r"what\s+(?:is|are|does)\s+(?!my\b)(?:a|an|the)?\s*[a-z0-9_-]+|"
    r"explain|define|definition\s+of|meaning\s+of|difference\s+between|"
    r"compare|concept\s+of|principles?\s+of|how\s+(?:does|do)\s+(?!i\b)|"
    r"how\s+to\s+calculate|why\s+(?:is|are|do\s+traders)|pros\s+and\s+cons|"
    r"in\s+general|generally\s+speaking|educational\s+(?:overview|concept)"
    r")\b",
    flags=re.IGNORECASE,
)

_KNOWN_SYMBOL_PATTERN = re.compile(
    r"\b(EURUSD|GBPUSD|USDJPY|AUDUSD|USDCAD|USDCHF|NZDUSD|XAUUSD|"
    r"AAPL|TSLA|MSFT|NVDA|AMZN|GOOGL|META|SPY|QQQ|BTCUSD|ETHUSD|DEMO)\b",
    flags=re.IGNORECASE,
)

_NON_ASSET_UPPER_TOKENS = frozenset(
    {"I", "A", "AI", "PA", "SL", "TP", "RR", "R", "BUY", "SELL", "OR", "AND", "VS", "FOMO", "PNL", "USD"}
)

_ADHERENCE_FOLLOWED_PATTERNS = re.compile(
    r"\b(?:followed|respected|adhered|kept|honoured|honored|maintained)\b.*?\b(?:risk|rule|stop|limit|plan)\b"
    r"|\b(?:fixed|set|placed)\s+stop\s*loss\b",
    flags=re.IGNORECASE,
)

_ADHERENCE_VIOLATED_PATTERNS = re.compile(
    r"\b(?:violated|broke|ignored|skipped|removed|widened|moved|abandoned|disregarded)\b.*?\b(?:risk|rule|stop|limit|plan)\b"
    r"|\b(?:without\s+(?:a\s+)?stop\s*loss|no\s+stop\s*loss)\b",
    flags=re.IGNORECASE,
)

_DISCIPLINED_MINDSET_WORDS = frozenset({"calm", "disciplined", "patient", "focused", "confident"})
_IMPULSIVE_MINDSET_WORDS = frozenset({"fomo", "revenge", "greedy", "fearful", "impulsive", "chased", "chasing", "hesitant"})


def get_memory_cache_version() -> int:
    """Return the current session memory revision counter for cache invalidation."""
    return _MEMORY_REVISION_COUNTER


def bump_memory_cache_version() -> int:
    """Increment the session memory revision counter after retaining a new Hindsight experience."""
    global _MEMORY_REVISION_COUNTER
    _MEMORY_REVISION_COUNTER += 1
    return _MEMORY_REVISION_COUNTER


def _safe_journal_row_count() -> int:
    """Read-only CSV journal row count so new Journal saves also invalidate caches."""
    try:
        return len(load_trades())
    except Exception:
        return 0


def classify_assistant_question(question: str) -> dict:
    """
    Classify an Assistant query as:
    - 'personal': relies on the user's recorded Hindsight trading experiences
    - 'general': conceptual/educational question about simulated trading principles
    - 'mixed': combines general educational concepts with personal historical review
    """
    text = str(question or "").strip()
    if not text:
        return {
            "scope": "personal",
            "has_personal_intent": False,
            "has_general_intent": False,
        }

    has_personal = bool(
        _PERSONAL_SUBJECT_PATTERN.search(text) or _PERSONAL_ONLY_START_PATTERN.search(text)
    )
    has_general = bool(_GENERAL_CONCEPT_PATTERN.search(text))

    if has_personal and has_general:
        scope = "mixed"
    elif has_personal:
        scope = "personal"
    elif has_general:
        scope = "general"
    else:
        scope = "personal"

    return {
        "scope": scope,
        "has_personal_intent": has_personal,
        "has_general_intent": has_general,
    }


def _norm_memory_text(text: str) -> str:
    return " ".join(str(text or "").split()).lower()


def _provenance_richness_score(memory: dict) -> int:
    score = 0
    if memory.get("document_id"):
        score += 4
    if memory.get("source_experience_text"):
        score += 3
    if memory.get("tags"):
        score += 2
    if memory.get("metadata"):
        score += 2
    if memory.get("occurred_start") or memory.get("mentioned_at"):
        score += 1
    return score


def _deduplicate_assistant_memories(memories: list | None) -> list[dict]:
    """
    Deduplicate retrieved Hindsight records while preserving full provenance.
    Merges identical texts that lack distinct document IDs and preserves records
    that originate from separate independent documents.
    """
    candidates: list[dict] = []
    for raw in memories or []:
        if not isinstance(raw, dict):
            continue
        text = raw.get("text")
        if not text or not str(text).strip():
            continue

        doc_id = str(raw.get("document_id") or "").strip() or None
        source_doc_ids = [
            str(d).strip()
            for d in (raw.get("source_document_ids") or [])
            if str(d).strip()
        ]
        if doc_id and doc_id not in source_doc_ids:
            source_doc_ids.insert(0, doc_id)

        tags = [str(t).strip() for t in (raw.get("tags") or []) if str(t).strip()]
        meta = dict(raw.get("metadata") or {}) if isinstance(raw.get("metadata"), dict) else {}
        linked_facts = [
            dict(lf)
            for lf in (raw.get("linked_facts") or [])
            if isinstance(lf, dict) and lf.get("text")
        ]

        candidates.append(
            {
                "id": str(raw["id"]) if raw.get("id") is not None else None,
                "text": str(text),
                "type": str(raw.get("type") or "unknown"),
                "context": raw.get("context"),
                "document_id": doc_id,
                "chunk_id": str(raw["chunk_id"]) if raw.get("chunk_id") is not None else None,
                "tags": tags,
                "metadata": meta,
                "occurred_start": str(raw["occurred_start"]) if raw.get("occurred_start") is not None else None,
                "mentioned_at": str(raw["mentioned_at"]) if raw.get("mentioned_at") is not None else None,
                "source_experience_text": (
                    str(raw["source_experience_text"])
                    if raw.get("source_experience_text")
                    else None
                ),
                "source_document_ids": source_doc_ids,
                "linked_facts": linked_facts,
            }
        )

    by_key: dict[tuple[str, str], dict] = {}
    ordered_keys: list[tuple[str, str]] = []
    for rec in candidates:
        norm = _norm_memory_text(rec["text"])
        key = (rec["document_id"] or "", norm)
        if key not in by_key:
            by_key[key] = rec
            ordered_keys.append(key)
        elif _provenance_richness_score(rec) > _provenance_richness_score(by_key[key]):
            by_key[key] = rec

    attributed_norms = {norm for (doc_id, norm) in ordered_keys if doc_id}
    deduped: list[dict] = []
    for key in ordered_keys:
        doc_id, norm = key
        if not doc_id and norm in attributed_norms:
            continue
        deduped.append(by_key[key])
    return deduped


def _extract_query_symbols(question: str) -> set[str]:
    found = {m.group(1).upper() for m in _KNOWN_SYMBOL_PATTERN.finditer(question or "")}
    for tok in re.findall(r"\b[A-Z]{2,6}\b", question or ""):
        if tok not in _NON_ASSET_UPPER_TOKENS:
            found.add(tok)
    return found


def _extract_record_symbols(memory: dict) -> set[str]:
    combined = " ".join(
        [
            str(memory.get("text") or ""),
            str(memory.get("source_experience_text") or ""),
            " ".join(str(t) for t in (memory.get("tags") or [])),
            str((memory.get("metadata") or {}).get("symbol") or ""),
        ]
    )
    symbols = {m.group(1).upper() for m in _KNOWN_SYMBOL_PATTERN.finditer(combined)}
    meta_sym = str((memory.get("metadata") or {}).get("symbol") or "").strip().upper()
    if meta_sym and meta_sym != "UNSPECIFIED":
        symbols.add(meta_sym)
    for tag in memory.get("tags") or []:
        if str(tag).lower().startswith("symbol:"):
            symbols.add(str(tag).split(":", 1)[1].strip().upper())
    return symbols


def _extract_signal_attributes(memory: dict) -> dict:
    """Inspect real metadata, tags, and verbatim text for adherence, outcome, and mindset signals."""
    meta = memory.get("metadata") or {}
    tags = {str(t).lower() for t in (memory.get("tags") or [])}
    text_blob = " ".join(
        [
            str(memory.get("text") or ""),
            str(memory.get("source_experience_text") or ""),
        ]
    )
    lower_blob = text_blob.lower()

    adherence = str(meta.get("risk_adherence") or "").strip().lower()
    if adherence not in {"followed", "violated", "partial"}:
        if "risk:followed" in tags or _ADHERENCE_FOLLOWED_PATTERNS.search(text_blob):
            adherence = "followed"
        elif "risk:violated" in tags or _ADHERENCE_VIOLATED_PATTERNS.search(text_blob):
            adherence = "violated"
        elif "risk:partial" in tags:
            adherence = "partial"
        else:
            adherence = None

    outcome = str(meta.get("outcome") or "").strip().lower()
    if outcome not in {"win", "loss", "breakeven", "pending"}:
        if "outcome:win" in tags or re.search(r"\b(win|winning|profitable|profit)\b", lower_blob):
            outcome = "win"
        elif "outcome:loss" in tags or re.search(r"\b(loss|losing|lost|stopped out)\b", lower_blob):
            outcome = "loss"
        elif "outcome:pending" in tags:
            outcome = "pending"
        else:
            outcome = None

    mindset_tokens: set[str] = set()
    raw_mindset = str(meta.get("mindset") or "").lower()
    for word in _DISCIPLINED_MINDSET_WORDS | _IMPULSIVE_MINDSET_WORDS:
        if word in raw_mindset or f"mindset:{word}" in tags or re.search(rf"\b{word}\b", lower_blob):
            mindset_tokens.add(word)

    strategy = str(meta.get("strategy") or "").strip().lower()
    if not strategy or strategy == "unspecified":
        for tag in tags:
            if tag.startswith("strategy:"):
                strategy = tag.split(":", 1)[1]
                break

    return {
        "adherence": adherence,
        "outcome": outcome,
        "has_disciplined_mindset": bool(mindset_tokens & _DISCIPLINED_MINDSET_WORDS),
        "has_impulsive_mindset": bool(mindset_tokens & _IMPULSIVE_MINDSET_WORDS),
        "strategy": strategy or None,
    }


def summarize_memory_sources(memories: list[dict] | None) -> dict:
    """
    Count retrieved facts vs distinct independent source experiences using document_id,
    producing accurate singular/plural phrasing so multiple facts from one document are
    never described as multiple separate trades or experiences.
    """
    records = list(memories or [])
    fact_count = len(records)
    independent_doc_ids: list[str] = []
    seen_doc_ids: set[str] = set()
    unattributed_count = 0

    for mem in records:
        if not isinstance(mem, dict):
            unattributed_count += 1
            continue
        mem_doc_ids: list[str] = []
        if mem.get("document_id"):
            mem_doc_ids.append(str(mem["document_id"]))
        for s_doc in mem.get("source_document_ids") or []:
            if s_doc and str(s_doc) not in mem_doc_ids:
                mem_doc_ids.append(str(s_doc))

        if mem_doc_ids:
            for d_id in mem_doc_ids:
                if d_id not in seen_doc_ids:
                    seen_doc_ids.add(d_id)
                    independent_doc_ids.append(d_id)
        else:
            unattributed_count += 1

    source_count = len(independent_doc_ids)
    fact_phrase = "1 retrieved fact" if fact_count == 1 else f"{fact_count} retrieved facts"
    if source_count == 1:
        source_phrase = "1 independent source experience"
    else:
        source_phrase = f"{source_count} independent source experiences"

    if fact_count == 0:
        description = "0 retrieved facts from 0 independent source experiences."
        short_label = "0 facts • 0 source experiences"
    elif source_count == 1:
        doc_label = independent_doc_ids[0]
        if unattributed_count > 0:
            unattr_phrase = (
                "1 unattributed fact"
                if unattributed_count == 1
                else f"{unattributed_count} unattributed facts"
            )
            description = (
                f"{fact_phrase} (including {unattr_phrase}) originating from "
                f"1 independent source experience ({doc_label})."
            )
        else:
            description = f"{fact_phrase} originating from 1 independent source experience ({doc_label})."
        short_label = f"{fact_phrase} • 1 source experience"
    elif source_count >= 2:
        doc_list = ", ".join(independent_doc_ids)
        if unattributed_count > 0:
            unattr_phrase = (
                "1 unattributed fact"
                if unattributed_count == 1
                else f"{unattributed_count} unattributed facts"
            )
            description = f"{fact_phrase} across {source_phrase} ({doc_list}) plus {unattr_phrase}."
        else:
            description = f"{fact_phrase} across {source_phrase} ({doc_list})."
        short_label = f"{fact_phrase} • {source_phrase}"
    else:
        description = (
            f"{fact_phrase} without distinct document IDs "
            "(independent source experience count unverified)."
        )
        short_label = f"{fact_phrase} • source count unverified"

    return {
        "fact_count": fact_count,
        "independent_source_count": source_count,
        "independent_document_ids": independent_doc_ids,
        "unattributed_count": unattributed_count,
        "fact_phrase": fact_phrase,
        "source_phrase": source_phrase,
        "description": description,
        "short_label": short_label,
    }


def assess_assistant_evidence(memories: list[dict], question: str = "") -> dict:
    """
    Evaluate evidence quality conservatively without inflating counts or assuming
    two records automatically prove a recurring behavioural pattern.
    """
    records = list(memories or [])
    record_count = len(records)
    source_summary = summarize_memory_sources(records)

    if record_count == 0:
        return {
            "record_count": 0,
            "fact_count": 0,
            "relevant_count": 0,
            "weak_relevance_count": 0,
            "independent_document_ids": [],
            "independent_document_count": 0,
            "unattributed_count": 0,
            "has_consolidated_observation": False,
            "has_contradictions": False,
            "contradiction_notes": [],
            "consistency_summary": "No Hindsight records were retrieved.",
            "source_summary": source_summary["description"],
            "evidence_tier": "none",
            "pattern_analysis_supported": False,
            "confidence_label": "No Recorded Evidence",
            "caution_note": "No relevant Hindsight memories matched this query.",
        }

    query_symbols = _extract_query_symbols(question)
    relevant_count = 0
    weak_relevance_count = 0
    independent_doc_ids = source_summary["independent_document_ids"]
    independent_doc_count = source_summary["independent_source_count"]
    unattributed_count = source_summary["unattributed_count"]
    has_observation = False

    adherences: set[str] = set()
    outcomes: set[str] = set()
    disciplined_count = 0
    impulsive_count = 0

    for mem in records:
        if str(mem.get("type") or "").lower() == "observation":
            has_observation = True

        mem_symbols = _extract_record_symbols(mem)
        explicit_score = (mem.get("metadata") or {}).get("relevance_score")
        is_weak = False
        if explicit_score is not None:
            try:
                if float(explicit_score) < 0.35:
                    is_weak = True
            except (TypeError, ValueError):
                pass
        if not is_weak and query_symbols and mem_symbols and not (query_symbols & mem_symbols):
            is_weak = True

        if is_weak:
            weak_relevance_count += 1
        else:
            relevant_count += 1

        sig = _extract_signal_attributes(mem)
        if sig["adherence"]:
            adherences.add(sig["adherence"])
        if sig["outcome"] and sig["outcome"] != "pending":
            outcomes.add(sig["outcome"])
        if sig["has_disciplined_mindset"]:
            disciplined_count += 1
        if sig["has_impulsive_mindset"]:
            impulsive_count += 1

    contradiction_notes: list[str] = []
    if "followed" in adherences and "violated" in adherences:
        contradiction_notes.append(
            "Risk-rule adherence records conflict: both followed and violated entries are present."
        )
    elif "followed" in adherences and "partial" in adherences:
        contradiction_notes.append(
            "Risk-rule adherence varies across records (both full adherence and partial adherence recorded)."
        )
    if "win" in outcomes and "loss" in outcomes:
        contradiction_notes.append(
            "Recorded outcomes are mixed across retrieved setups (both winning and losing entries appear)."
        )
    if disciplined_count > 0 and impulsive_count > 0:
        contradiction_notes.append(
            "Mindset states conflict across retrieved records (disciplined/calm vs FOMO/impulsive/revenge markers)."
        )

    has_contradictions = bool(contradiction_notes)

    if relevant_count == 0:
        evidence_tier = "weak_relevance"
        pattern_supported = False
        confidence_label = "Weak / Indirect Relevance"
        consistency_summary = "Retrieved memories do not directly match the specific symbol/topic queried."
        caution_note = (
            "Retrieved Hindsight records reference different symbols or weak matches. "
            "Treat any comparison cautiously and do not generalize into a pattern."
        )
    elif has_contradictions:
        evidence_tier = "conflicting"
        pattern_supported = False
        confidence_label = "Conflicting / Mixed Evidence"
        consistency_summary = "; ".join(contradiction_notes)
        caution_note = (
            "Retrieved records contain conflicting behaviour or outcomes. "
            "Present both sides objectively without claiming a uniform behavioural pattern."
        )
    elif record_count == 1 or independent_doc_count == 1:
        evidence_tier = "single_source"
        pattern_supported = False
        confidence_label = "Single Recorded Source"
        consistency_summary = (
            source_summary["description"]
            if independent_doc_count == 1
            else "1 unattributed memory fact retrieved without a document ID."
        )
        caution_note = (
            "Only 1 independent recorded experience supports this response. "
            "Do not treat an isolated experience as a recurring behavioural pattern."
        )
    elif independent_doc_count == 2 or (independent_doc_count == 0 and record_count >= 2):
        evidence_tier = "emerging_limited"
        pattern_supported = False
        if independent_doc_count == 2:
            consistency_summary = (
                f"{source_summary['description']} Only 2 independent source experiences align."
            )
            caution_note = (
                "Only 2 independent recorded documents match. Two memories alone are not automatic proof "
                "of a recurring behavioural pattern; describe cautiously as a preliminary observation."
            )
            confidence_label = "Preliminary (2 Independent Docs — Caution)"
        else:
            consistency_summary = (
                f"{record_count} unattributed memory facts retrieved without distinct document IDs."
            )
            caution_note = (
                "Retrieved memories lack distinct document IDs to confirm independent trades. "
                "Describe cautiously without assuming multiple separate trades."
            )
            confidence_label = "Unattributed Records (Caution)"
    else:
        evidence_tier = "consistent_multi"
        pattern_supported = True
        confidence_label = f"Consistent Across {independent_doc_count} Independent Docs"
        consistency_summary = (
            f"{source_summary['description']} Evidence is consistent across {independent_doc_count} "
            "independent source experiences without detected behavioural contradictions."
        )
        caution_note = None

    return {
        "record_count": record_count,
        "fact_count": record_count,
        "relevant_count": relevant_count,
        "weak_relevance_count": weak_relevance_count,
        "independent_document_ids": independent_doc_ids,
        "independent_document_count": independent_doc_count,
        "unattributed_count": unattributed_count,
        "has_consolidated_observation": has_observation,
        "has_contradictions": has_contradictions,
        "contradiction_notes": contradiction_notes,
        "consistency_summary": consistency_summary,
        "source_summary": source_summary["description"],
        "evidence_tier": evidence_tier,
        "pattern_analysis_supported": pattern_supported,
        "confidence_label": confidence_label,
        "caution_note": caution_note,
    }


def _format_memory_context_lines(memories: list[dict]) -> list[str]:
    """
    Format retrieved memories with full provenance (type, Doc ID, timestamp, outcome,
    risk adherence, tags) while preserving verbatim source_experience_text.
    """
    lines: list[str] = []
    for idx, memory in enumerate(memories, start=1):
        entry_text = str(memory.get("text") or "").strip()
        if not entry_text:
            continue

        header_parts = [f"Memory #{idx}", f"type: {memory.get('type') or 'unknown'}"]
        if memory.get("document_id"):
            header_parts.append(f"Doc ID: {memory['document_id']}")
        ts = memory.get("occurred_start") or memory.get("mentioned_at")
        if ts:
            header_parts.append(f"Date: {str(ts)[:19]}")
        meta = memory.get("metadata") or {}
        if meta.get("symbol") and meta.get("symbol") != "UNSPECIFIED":
            header_parts.append(f"Symbol: {meta['symbol']}")
        if meta.get("outcome") and meta.get("outcome") != "unspecified":
            header_parts.append(f"Outcome: {meta['outcome']}")
        if meta.get("risk_adherence") and meta.get("risk_adherence") != "not_evaluated":
            header_parts.append(f"Risk Adherence: {meta['risk_adherence']}")
        if memory.get("tags"):
            header_parts.append(f"Tags: {', '.join(memory['tags'][:6])}")

        formatted = f"[{' | '.join(header_parts)}] {entry_text}"
        source_exp = memory.get("source_experience_text")
        if source_exp and _norm_memory_text(source_exp) != _norm_memory_text(entry_text):
            formatted = f"{formatted} (Recorded experience: {source_exp})"
        lines.append(formatted)
    return lines


def build_assistant_grounded_prompt(
    question: str,
    question_scope: str,
    memories: list[dict],
    evidence_summary: dict,
) -> str:
    """
    Construct a strictly grounded prompt enforcing provenance citations,
    fact-vs-interpretation separation, source-count accuracy, risk verification rigor,
    question-scope transparency, and pattern caution.
    """
    source_summary = summarize_memory_sources(memories)
    risk_rule_guidance = (
        "- RISK EVIDENCE ACCURACY: Always distinguish (1) presence of a predefined stop-loss, "
        "(2) calculated monetary risk (requiring contract/pip size and currency), and "
        "(3) verified risk percentage against account equity. Never claim that a percentage risk limit "
        "(such as a 1% risk cap) was numerically satisfied or verified unless sufficient account equity "
        "and monetary risk figures are provided; use cautious wording when either figure is missing."
    )

    if not memories:
        if question_scope == "general":
            scope_instruction = (
                "QUESTION CLASSIFICATION: General educational simulated-trading question.\n"
                "NO personal Hindsight trading memories were retrieved or used for this response.\n"
                "Provide a clear, accurate educational explanation of the concept.\n"
                "Explicitly state that this response is general educational guidance and did NOT use personal stored Hindsight memories.\n"
                f"{risk_rule_guidance}"
            )
        else:
            scope_instruction = (
                "QUESTION CLASSIFICATION: Mixed educational + personal historical question.\n"
                "NO personal Hindsight trading memories matched the personal historical part of this query.\n"
                "1. Answer ONLY the general educational concept accurately.\n"
                "2. Explicitly state that 0 personal Hindsight records matched, so no personal trades, performance, or past habits can be reported.\n"
                f"{risk_rule_guidance}"
            )
    else:
        caution_note = evidence_summary.get("caution_note") or ""
        pattern_rule = (
            "Pattern analysis IS supported because >= 3 consistent independent documents matched cleanly."
            if evidence_summary.get("pattern_analysis_supported")
            else f"Pattern analysis MUST BE CAUTIOUS / NOT CLAIMED AS PROVEN HABIT: {caution_note}"
        )
        source_rule = (
            "- SOURCE COUNT HYGIENE: Distinguish the number of retrieved facts "
            f"({source_summary['fact_count']}) from the number of independent source experiences by document_id "
            f"({source_summary['independent_source_count']}). "
            + (
                "Only 1 independent source experience exists: use singular wording (e.g., '1 independent source experience') "
                "and NEVER describe multiple extracted facts from that single document as multiple historical trades or records."
                if source_summary["independent_source_count"] == 1
                else "Reference independent source experiences accurately without treating repeated facts from one document_id as separate trades."
            )
        )
        scope_instruction = (
            f"QUESTION CLASSIFICATION: {question_scope.title()} query grounded in {source_summary['description']}\n"
            f"EVIDENCE ASSESSMENT ({evidence_summary.get('confidence_label')}): "
            f"{evidence_summary.get('consistency_summary')}\n"
            f"PATTERN GUARDRAIL: {pattern_rule}\n"
            f"STRICT EVIDENCE RULES:\n"
            f"- Cite specific Memory # and Doc ID (when provided) for every recorded fact you mention.\n"
            f"- Clearly separate **Recorded Facts (from Hindsight)** from **AI Analysis & Interpretation**.\n"
            f"{source_rule}\n"
            f"{risk_rule_guidance}\n"
            f"- If a retrieved memory states 'followed predefined risk rule' qualitatively without account equity or currency risk figures, report it strictly as a recorded qualitative label and state cautiously that numerical percentage compliance cannot be independently verified from the stored numbers.\n"
            f"- If contradictions exist, report both sides objectively using cautious language.\n"
            f"- Never invent trades, outcomes, numbers, or statistics not present in the memories."
        )

    return f"""{question}

---
INSTRUCTIONS FOR TRADEMIND RESPONSE:
{scope_instruction}
- Keep strictly within an educational simulated-trading scope (no broker actions, no predictions, no real-money financial advice).
"""


def _build_recorded_facts_highlights(memories: list[dict]) -> list[str]:
    """Extract concise factual bullet strings directly from actual retrieved Hindsight records."""
    highlights: list[str] = []
    for idx, mem in enumerate(memories[:4], start=1):
        meta_bits = []
        if mem.get("document_id"):
            meta_bits.append(f"Doc ID: {mem['document_id']}")
        ts = mem.get("occurred_start") or mem.get("mentioned_at")
        if ts:
            meta_bits.append(str(ts)[:10])
        m_meta = mem.get("metadata") or {}
        if m_meta.get("outcome") and m_meta.get("outcome") != "unspecified":
            meta_bits.append(f"Outcome: {m_meta['outcome']}")
        if m_meta.get("risk_adherence") and m_meta.get("risk_adherence") != "not_evaluated":
            meta_bits.append(f"Risk: {m_meta['risk_adherence']}")
        prefix = f"Record #{idx}" + (f" ({', '.join(meta_bits)})" if meta_bits else "")
        highlights.append(f"{prefix}: {mem['text']}")
    return highlights


def _build_empty_personal_response(evidence_summary: dict, provider: str, model: str) -> dict:
    """Return a zero-hallucination deterministic response when personal history queries match no memories."""
    answer = (
        "**Recorded Hindsight Facts**\n"
        "- No matching historical simulated-trading memories were retrieved from Hindsight for this question.\n\n"
        "**AI Analysis & Guidance**\n"
        "Because 0 relevant Hindsight records exist for this personal history query, I cannot report past trades, "
        "rule adherence, outcomes, or recurring patterns without inventing data.\n\n"
        "**Next Step:** Record simulated trades in the **Trading Journal** or save reviewed setups in "
        "**AI Decision Review** to build persistent Hindsight memory for future analysis."
    )
    return {
        "success": True,
        "answer": answer,
        "memories": [],
        "provider": provider,
        "model": model,
        "question_scope": "personal",
        "used_personal_evidence": False,
        "used_llm": False,
        "from_cache": False,
        "evidence_summary": evidence_summary,
        "recorded_facts_highlights": [],
    }


def _prune_cache_by_version(cache_dict: dict | None, current_version: tuple[int, int]) -> None:
    """Remove stale entries from a bounded cache whenever memory revision or CSV row count changes."""
    if not isinstance(cache_dict, dict):
        return
    stale_keys = [
        k for k in list(cache_dict.keys())
        if not (isinstance(k, tuple) and len(k) >= 1 and k[-1] == current_version)
    ]
    for k in stale_keys:
        cache_dict.pop(k, None)


def ask_trademind(
    question,
    provider: str = PROVIDER_GEMINI,
    pre_retrieved_memories: list | None = None,
    ollama_base_url: str | None = None,
    ollama_model: str | None = None,
    *,
    memory_cache: dict | None = None,
    response_cache: dict | None = None,
    bypass_cache: bool = False,
):
    """
    Retrieve Hindsight memories once with full provenance, assess evidence quality,
    distinguish personal vs general vs mixed questions, and generate a grounded response
    without fabricating experiences or repeating unnecessary API requests.
    """
    if not question or not str(question).strip():
        return {
            "success": False,
            "answer": "Please enter a question.",
            "memories": [],
        }

    clean_question = str(question).strip()
    active_provider = provider if provider in AI_PROVIDERS else PROVIDER_GEMINI
    classification = classify_assistant_question(clean_question)
    question_scope = classification["scope"]

    if active_provider == PROVIDER_OLLAMA:
        resolved_url, active_model = get_ollama_config(
            base_url=ollama_base_url,
            model=ollama_model,
        )
    else:
        resolved_url = None
        try:
            active_model = get_gemini_model()
        except ValueError as error:
            safe_detail = sanitize_error_text(str(error)) or "Invalid GEMINI_MODEL configuration."
            return {
                "success": False,
                "stage": "Gemini Model Configuration",
                "answer": (
                    "Gemini model configuration is invalid. "
                    f"{safe_detail} Set GEMINI_MODEL to a supported model (for example, gemini-3.5-flash-lite) in .env, "
                    "or switch to Ollama (Local Fallback) to continue without losing your question."
                ),
                "memories": [],
                "provider": active_provider,
                "model": None,
                "question_scope": question_scope,
                "evidence_summary": assess_assistant_evidence([], clean_question),
                "error": type(error).__name__,
                "error_category": "Invalid Configuration",
                "error_detail": safe_detail,
                "is_quota_error": False,
                "is_config_error": True,
            }

    cache_version = (get_memory_cache_version(), _safe_journal_row_count())
    _prune_cache_by_version(memory_cache, cache_version)
    _prune_cache_by_version(response_cache, cache_version)

    resp_cache_key = (clean_question.lower(), active_provider, active_model, cache_version)
    if (
        not bypass_cache
        and pre_retrieved_memories is None
        and isinstance(response_cache, dict)
        and resp_cache_key in response_cache
    ):
        cached = dict(response_cache[resp_cache_key])
        cached["from_cache"] = True
        return cached

    # Stage 1: Hindsight RECALL (isolated error handling, never masked as generic AI failure)
    recall_cache_key = (clean_question.lower(), cache_version)
    memories: list[dict] = []
    if pre_retrieved_memories is not None:
        print("STEP 1-2: Reusing previously retrieved Hindsight memories.")
        memories = _deduplicate_assistant_memories(pre_retrieved_memories)
    elif (
        not bypass_cache
        and isinstance(memory_cache, dict)
        and recall_cache_key in memory_cache
    ):
        print("STEP 1-2: Loaded Hindsight recall from session memory cache.")
        memories = _deduplicate_assistant_memories(memory_cache[recall_cache_key])
    else:
        try:
            print("STEP 1: Connecting to Hindsight...")
            raw_memories = recall_experiences(clean_question)
            print("STEP 2: Hindsight recall completed.")
            memories = _deduplicate_assistant_memories(raw_memories)
            if isinstance(memory_cache, dict):
                if len(memory_cache) >= 15:
                    memory_cache.pop(next(iter(memory_cache)), None)
                memory_cache[recall_cache_key] = list(memories)
        except Exception as error:
            safe_detail = sanitize_error_text(str(error)) or type(error).__name__
            return {
                "success": False,
                "stage": "Hindsight Memory Retrieval",
                "answer": (
                    f"Unable to retrieve persistent memories from Hindsight: {safe_detail}"
                ),
                "memories": [],
                "provider": active_provider,
                "model": active_model,
                "question_scope": question_scope,
                "error": type(error).__name__,
                "error_category": getattr(error, "error_category", "Hindsight Service Error"),
                "error_detail": safe_detail,
                "is_quota_error": False,
            }

    evidence_summary = assess_assistant_evidence(memories, clean_question)
    fact_highlights = _build_recorded_facts_highlights(memories)

    if not memories and question_scope == "personal":
        result = _build_empty_personal_response(
            evidence_summary, active_provider, active_model
        )
        if isinstance(response_cache, dict):
            if len(response_cache) >= 15:
                response_cache.pop(next(iter(response_cache)), None)
            response_cache[resp_cache_key] = dict(result)
        return result

    memory_texts = _format_memory_context_lines(memories)
    grounded_question = build_assistant_grounded_prompt(
        clean_question, question_scope, memories, evidence_summary
    )

    # Stage 2: Gemini Primary or Ollama Local Fallback
    try:
        if active_provider == PROVIDER_OLLAMA:
            print(f"STEP 3: Sending text-only request to local Ollama ({active_model})...")
            answer = generate_ollama_response(
                question=grounded_question,
                memories=memory_texts,
                images=None,
                base_url=resolved_url,
                model=active_model,
            )
            print("STEP 4: Ollama response received.")
        else:
            print("STEP 3: Sending request to Gemini...")
            answer = generate_response(
                question=grounded_question,
                memories=memory_texts,
            )
            print("STEP 4: Gemini response received.")

        result = {
            "success": True,
            "answer": answer,
            "memories": memories,
            "provider": active_provider,
            "model": active_model,
            "question_scope": question_scope,
            "used_personal_evidence": bool(memories),
            "used_llm": True,
            "from_cache": False,
            "evidence_summary": evidence_summary,
            "recorded_facts_highlights": fact_highlights,
        }
        if isinstance(response_cache, dict):
            if len(response_cache) >= 15:
                response_cache.pop(next(iter(response_cache)), None)
            response_cache[resp_cache_key] = dict(result)
        return result

    except (
        OllamaUnavailableError,
        OllamaTimeoutError,
        OllamaModelNotFoundError,
        OllamaServiceError,
    ) as error:
        return {
            "success": False,
            "stage": f"Ollama Local Generation ({active_model})",
            "answer": (
                f"{sanitize_error_text(str(error))} Note: Local model {active_model} supports text-based analysis only "
                "(chart-image analysis requires a compatible vision model)."
            ),
            "memories": memories,
            "provider": active_provider,
            "model": active_model,
            "question_scope": question_scope,
            "evidence_summary": evidence_summary,
            "error": type(error).__name__,
            "error_category": error.error_category,
            "is_quota_error": False,
        }

    except Exception as error:
        if active_provider == PROVIDER_GEMINI and _is_quota_or_rate_limit_error(error):
            retry_after = extract_retry_delay_seconds(error)
            return {
                "success": False,
                "stage": "Gemini Response Generation",
                "answer": (
                    "Gemini API quota or rate limit reached (HTTP 429). "
                    "TradeMind will not switch AI providers automatically. "
                    "Select Ollama (Local Fallback) to answer this question using your retrieved Hindsight memories."
                ),
                "memories": memories,
                "provider": active_provider,
                "model": active_model,
                "question_scope": question_scope,
                "evidence_summary": evidence_summary,
                "error": type(error).__name__,
                "error_category": "Quota / Rate Limit",
                "status_code": 429,
                "retry_after_seconds": retry_after,
                "is_quota_error": True,
                "failed_question": clean_question,
            }

        raw_code = getattr(error, "code", None)
        if not isinstance(raw_code, int):
            raw_code = getattr(error, "status_code", None)
        status_code = raw_code if isinstance(raw_code, int) else None
        api_status = str(getattr(error, "status", "") or "").upper()
        safe_detail = sanitize_error_text(str(getattr(error, "message", None) or error)) or type(error).__name__
        lower_detail = safe_detail.lower()

        is_auth_error = (
            status_code in (401, 403)
            or api_status in ("UNAUTHENTICATED", "PERMISSION_DENIED")
            or "api key" in lower_detail
            or "credentials are missing" in lower_detail
        )
        is_config_error = (
            not is_auth_error
            and (
                isinstance(error, ValueError)
                or "placeholder" in lower_detail
                or "invalid gemini_model" in lower_detail
                or (
                    (status_code in (400, 404) or api_status in ("INVALID_ARGUMENT", "NOT_FOUND"))
                    and "model" in lower_detail
                )
            )
        )
        is_invalid_request = (
            status_code in (400, 404)
            or api_status in ("INVALID_ARGUMENT", "NOT_FOUND")
        )

        if is_config_error:
            return {
                "success": False,
                "stage": "Gemini Model Configuration" if isinstance(error, ValueError) else "Gemini Response Generation",
                "answer": (
                    "Gemini model or service configuration is invalid. "
                    f"{safe_detail} Verify GEMINI_MODEL in .env (for example, gemini-3.5-flash-lite), "
                    "or switch to Ollama (Local Fallback) to answer using your retrieved Hindsight memories."
                ),
                "memories": memories,
                "provider": active_provider,
                "model": active_model,
                "question_scope": question_scope,
                "evidence_summary": evidence_summary,
                "error": type(error).__name__,
                "error_category": "Invalid Configuration",
                "status_code": status_code,
                "error_detail": safe_detail,
                "is_quota_error": False,
                "is_config_error": True,
            }

        if is_auth_error:
            return {
                "success": False,
                "stage": "Gemini Response Generation",
                "answer": (
                    "Gemini API authentication or permission check failed. "
                    "Verify your API credentials in .env or select Ollama (Local Fallback)."
                ),
                "memories": memories,
                "provider": active_provider,
                "model": active_model,
                "question_scope": question_scope,
                "evidence_summary": evidence_summary,
                "error": type(error).__name__,
                "error_category": "Authentication Error",
                "status_code": status_code,
                "error_detail": safe_detail,
                "is_quota_error": False,
            }

        if is_invalid_request:
            return {
                "success": False,
                "stage": "Gemini Response Generation",
                "answer": (
                    f"Gemini rejected the request as invalid: {safe_detail}"
                ),
                "memories": memories,
                "provider": active_provider,
                "model": active_model,
                "question_scope": question_scope,
                "evidence_summary": evidence_summary,
                "error": type(error).__name__,
                "error_category": "Invalid Request",
                "status_code": status_code,
                "error_detail": safe_detail,
                "is_quota_error": False,
            }

        return {
            "success": False,
            "stage": "Gemini Response Generation" if active_provider == PROVIDER_GEMINI else "AI Generation",
            "answer": (
                "Unable to process your request. "
                "Please check the AI services and try again."
            ),
            "memories": memories,
            "provider": active_provider,
            "model": active_model,
            "question_scope": question_scope,
            "evidence_summary": evidence_summary,
            "error": type(error).__name__,
            "error_category": "AI Service Error",
            "error_detail": safe_detail,
            "is_quota_error": False,
        }


def build_trade_experience_text(saved_trade: dict) -> str:
    """Format a persisted simulated trade dictionary into structured Hindsight content."""
    return build_structured_trade_memory(
        saved_trade,
        source_workflow="trading_journal",
    )["content"]


def build_trade_document_id(saved_trade: dict) -> str:
    """Create a deterministic Hindsight document ID for idempotent journal retries."""
    return _build_hindsight_doc_id(
        saved_trade,
        source_workflow="trading_journal",
    )


def _retain_trade_to_hindsight(
    saved_trade: dict,
    *,
    source_workflow: str = "trading_journal",
    record_type: str | None = None,
) -> dict:
    """Invoke retain_experience with structured metadata, tags, timestamp, and document_id when supported."""
    structured = build_structured_trade_memory(
        saved_trade,
        source_workflow=source_workflow,
        record_type=record_type,
    )

    sig_target = (
        retain_experience.side_effect
        if callable(getattr(retain_experience, "side_effect", None))
        else retain_experience
    )
    try:
        params = inspect.signature(sig_target).parameters
        accepts_varkw = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
        )
    except (TypeError, ValueError):
        params = {}
        accepts_varkw = False

    optional_kwargs = {
        "document_id": structured["document_id"],
        "metadata": structured["metadata"],
        "tags": structured["tags"],
        "timestamp": structured["timestamp"],
    }
    call_kwargs = {
        "experience": structured["content"],
        "context": structured["context"],
    }
    for key, val in optional_kwargs.items():
        if val is not None and (accepts_varkw or key in params):
            call_kwargs[key] = val

    res = retain_experience(**call_kwargs)
    if isinstance(res, dict) and res.get("success") is False:
        raise RuntimeError(res.get("message") or "Hindsight retention did not succeed.")
    bump_memory_cache_version()
    return res if isinstance(res, dict) else {"success": True}


def remember_structured_experience(
    record: dict,
    *,
    source_workflow: str = "decision_review",
    record_type: str | None = None,
) -> dict:
    """Retain a structured trading experience or reflection cleanly into Hindsight."""
    if not isinstance(record, dict) or not str(record.get("symbol") or "").strip():
        return {
            "success": False,
            "memory_saved": False,
            "stage": "Hindsight Memory Retention",
            "message": "Record must include a valid symbol before retaining to Hindsight.",
            "error": "ValueError",
        }

    try:
        retain_res = _retain_trade_to_hindsight(
            record,
            source_workflow=source_workflow,
            record_type=record_type,
        )
        bump_memory_cache_version()
        return {
            "success": True,
            "memory_saved": True,
            "document_id": retain_res.get("document_id"),
            "tags": retain_res.get("tags", []),
            "metadata": retain_res.get("metadata", {}),
            "message": "Structured trading experience retained in Hindsight.",
        }
    except Exception as error:
        safe_detail = sanitize_error_text(str(error)) or type(error).__name__
        return {
            "success": False,
            "memory_saved": False,
            "stage": "Hindsight Memory Retention",
            "message": "Unable to retain structured experience in Hindsight.",
            "error": type(error).__name__,
            "error_category": getattr(error, "error_category", "Hindsight Service Error"),
            "error_detail": safe_detail,
        }


def retry_remember_trade(saved_trade: dict) -> dict:
    """
    Retry retaining an already CSV-saved simulated trade into Hindsight
    without writing a duplicate row to CSV.
    """
    if not isinstance(saved_trade, dict) or not saved_trade.get("symbol"):
        return {
            "success": False,
            "saved": False,
            "memory_saved": False,
            "sync_status": "invalid_retry_payload",
            "stage": "Hindsight Memory Sync",
            "message": "No previously saved trade payload was provided for Hindsight sync retry.",
            "memories": [],
            "error": "ValueError",
        }

    try:
        _retain_trade_to_hindsight(saved_trade)
        bump_memory_cache_version()
        return {
            "success": True,
            "saved": True,
            "memory_saved": True,
            "sync_status": "synced",
            "trade": saved_trade,
            "message": "Hindsight persistent memory synced for your saved trade without duplicating CSV records.",
        }
    except Exception as error:
        safe_detail = sanitize_error_text(str(error)) or type(error).__name__
        return {
            "success": False,
            "saved": True,
            "memory_saved": False,
            "sync_status": "csv_saved_hindsight_failed",
            "stage": "Hindsight Memory Sync",
            "trade": saved_trade,
            "message": (
                "Trade remains safely stored in your local CSV journal, "
                "but Hindsight persistent memory sync failed again."
            ),
            "answer": "Trade remains saved in CSV, but Hindsight memory sync failed.",
            "memories": [],
            "error": type(error).__name__,
            "error_category": getattr(error, "error_category", "Hindsight Service Error"),
            "error_detail": safe_detail,
        }


def save_trade_and_remember(trade):
    """
    Save a simulated trade to CSV and retain its experience in Hindsight,
    separating CSV and Hindsight failure states cleanly.
    """
    # Step 1: Persist to CSV journal first
    try:
        saved_trade = save_trade(trade)
    except (ValueError, DataPersistenceError, OSError) as error:
        safe_detail = sanitize_error_text(str(error)) or type(error).__name__
        return {
            "success": False,
            "saved": False,
            "memory_saved": False,
            "sync_status": "csv_failed",
            "stage": "CSV Journal Storage",
            "message": f"Unable to save trade to CSV journal: {safe_detail}",
            "answer": f"Unable to save trade to CSV journal: {safe_detail}",
            "memories": [],
            "error": type(error).__name__,
            "error_detail": safe_detail,
        }
    except Exception as error:
        safe_detail = sanitize_error_text(str(error)) or type(error).__name__
        return {
            "success": False,
            "saved": False,
            "memory_saved": False,
            "sync_status": "csv_failed",
            "stage": "CSV Journal Storage",
            "message": f"Unexpected CSV storage failure: {safe_detail}",
            "answer": f"Unexpected CSV storage failure: {safe_detail}",
            "memories": [],
            "error": type(error).__name__,
            "error_detail": safe_detail,
        }

    # Step 2: Retain experience in Hindsight (CSV is already persisted safely)
    try:
        _retain_trade_to_hindsight(saved_trade)
        bump_memory_cache_version()
        return {
            "success": True,
            "saved": True,
            "memory_saved": True,
            "sync_status": "synced",
            "trade": saved_trade,
            "message": "Trade saved and remembered successfully.",
        }
    except Exception as error:
        safe_detail = sanitize_error_text(str(error)) or type(error).__name__
        return {
            "success": False,
            "saved": True,
            "memory_saved": False,
            "sync_status": "csv_saved_hindsight_failed",
            "stage": "Hindsight Memory Sync",
            "trade": saved_trade,
            "message": (
                "Trade was saved to your local CSV journal, "
                "but storing its experience in Hindsight failed. "
                "Use 'Retry Hindsight Memory Sync' to sync memory without duplicating the CSV record."
            ),
            "answer": "Trade saved to CSV, but Hindsight memory retention failed.",
            "memories": [],
            "error": type(error).__name__,
            "error_category": getattr(error, "error_category", "Hindsight Service Error"),
            "error_detail": safe_detail,
        }


