import hashlib
import html
import json

import pandas as pd
import streamlit as st

from components.theme import (
    apply_royal_heritage_theme,
    build_status_badge_html,
    get_journal_column_config,
    render_disclaimer_footer,
    render_gold_divider,
    render_page_header,
    render_premium_card_tag,
    render_section_header,
)
from services.assistant_logic import (
    build_trade_document_id,
    retry_remember_trade,
    save_trade_and_remember,
)
from services.data_service import get_last_data_error, load_trades

_MINDSET_OPTIONS = [
    "Not Specified",
    "Calm & Disciplined",
    "Confident",
    "Hesitant",
    "FOMO",
    "Revenge",
    "Greedy",
    "Fearful",
    "Bored",
]


def _init_journal_state() -> None:
    """Initialize session state for Hindsight sync recovery without CSV duplication."""
    if "journal_pending_hindsight_trade" not in st.session_state:
        st.session_state.journal_pending_hindsight_trade = None
    if "journal_pending_trade_fingerprint" not in st.session_state:
        st.session_state.journal_pending_trade_fingerprint = None
    if "journal_last_synced_record" not in st.session_state:
        st.session_state.journal_last_synced_record = None
    if "journal_last_sync_error" not in st.session_state:
        st.session_state.journal_last_sync_error = None


def _build_trade_submission_fingerprint(trade: dict) -> str:
    """Build a normalized fingerprint for submitted journal inputs to guard against duplicate CSV saves."""
    payload = json.dumps(
        {
            "symbol": str(trade.get("symbol", "")).strip().upper(),
            "trade_type": str(trade.get("trade_type", "")).strip().lower(),
            "entry_price": round(float(trade.get("entry_price", 0)), 6),
            "exit_price": round(float(trade.get("exit_price", 0)), 6),
            "quantity": round(float(trade.get("quantity", 0)), 6),
            "strategy": str(trade.get("strategy", "")).strip(),
            "risk_rule": str(trade.get("risk_rule", "")).strip(),
            "notes": str(trade.get("notes", "")).strip(),
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _format_pnl(value: float) -> str:
    """Format P/L with explicit polarity sign when non-zero."""
    if value == 0:
        return "0.00"
    return f"{value:+.2f}"


def _compute_preview_pnl(trade_type: str, entry_price: float, exit_price: float, quantity: float) -> float:
    """Compute raw simulated P/L matching services.data_service.save_trade()."""
    if str(trade_type).strip().lower() == "buy":
        return round((float(exit_price) - float(entry_price)) * float(quantity), 2)
    return round((float(entry_price) - float(exit_price)) * float(quantity), 2)


def _render_trade_outcome_card(trade: dict) -> None:
    """Render the simulated P/L summary card for a saved journal trade."""
    pnl = float(trade["profit_loss"])
    pnl_tone = "pos" if pnl > 0 else ("neg" if pnl < 0 else "flat")
    with st.container(border=True, key=f"journal_pnl_card_gold_{pnl_tone}"):
        render_premium_card_tag("Trade Outcome")
        st.metric("Simulated Profit / Loss", _format_pnl(pnl))


def _record_synced_summary(saved_trade: dict) -> None:
    """Store factual metadata for the most recently confirmed Hindsight sync."""
    doc_id = build_trade_document_id(saved_trade)
    st.session_state.journal_last_synced_record = {
        "document_id": doc_id,
        "date": str(saved_trade.get("date") or ""),
        "symbol": str(saved_trade.get("symbol") or "").upper(),
        "trade_type": str(saved_trade.get("trade_type") or "").upper(),
        "strategy": str(saved_trade.get("strategy") or "Unspecified") or "Unspecified",
        "profit_loss": float(saved_trade.get("profit_loss", 0.0)),
    }
    st.session_state.journal_last_sync_error = None


def _render_sync_sidebar_column(trades: pd.DataFrame, data_load_err: str | None) -> None:
    """Render Synchronization Status (CSV Ledger + Hindsight Memory) and Last Indexed Memory cards."""
    pending_unsynced = st.session_state.get("journal_pending_hindsight_trade")
    last_synced = st.session_state.get("journal_last_synced_record")
    last_err = st.session_state.get("journal_last_sync_error")

    with st.container(border=True, key="journal_sync_panel"):
        render_section_header(
            "Synchronization Status",
            icon_name="shield",
            subtitle="Local CSV & Hindsight persistence",
        )

        # 1. CSV Ledger Card
        if data_load_err:
            csv_badge = build_status_badge_html("Error", "error")
            csv_desc = f"CSV read error: {html.escape(data_load_err)}"
        else:
            csv_badge = build_status_badge_html("Synced", "synced")
            csv_desc = f"{len(trades)} record(s) persisted locally in CSV ledger."

        st.markdown(
            f"""
            <div class="tm-sync-card">
                <div class="tm-sync-head">
                    <span class="tm-sync-title">1. CSV Ledger</span>
                    {csv_badge}
                </div>
                <div class="tm-sync-meta">{csv_desc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # 2. Hindsight Memory Card (never falsely marks Synced)
        if pending_unsynced:
            hs_badge = build_status_badge_html("Retry Needed", "error")
            hs_desc = (
                f"{html.escape(str(pending_unsynced.get('symbol', 'Trade')))} "
                f"({html.escape(str(pending_unsynced.get('trade_type', '')).upper())}) is saved in CSV, "
                "but Hindsight memory retention has not succeeded yet."
            )
        elif last_err:
            hs_badge = build_status_badge_html("Error", "error")
            hs_desc = html.escape(str(last_err))
        elif last_synced:
            hs_badge = build_status_badge_html("Synced", "synced")
            hs_desc = (
                f"Confirmed Doc ID <span class='tm-mono'>{html.escape(last_synced['document_id'])}</span> "
                "retained in Hindsight."
            )
        else:
            hs_badge = build_status_badge_html("Pending", "pending")
            hs_desc = "Submit a simulated trade or retry a queued entry to sync with Hindsight."

        st.markdown(
            f"""
            <div class="tm-sync-card" style="margin-bottom:0.35rem;">
                <div class="tm-sync-head">
                    <span class="tm-sync-title">2. Hindsight Memory</span>
                    {hs_badge}
                </div>
                <div class="tm-sync-meta">{hs_desc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if pending_unsynced:
            with st.container(border=True, key="journal_pending_sync_card"):
                st.warning(
                    f"Unsynced Trade Notice: {pending_unsynced.get('symbol')} "
                    f"({str(pending_unsynced.get('trade_type', '')).upper()}, "
                    f"P/L {_format_pnl(float(pending_unsynced.get('profit_loss', 0)))}) "
                    f"is saved in CSV ({pending_unsynced.get('date')}), but has not synced to Hindsight yet."
                )
                r_col1, r_col2 = st.columns([1.8, 1.0], gap="small")
                with r_col1:
                    if st.button(
                        "Retry Hindsight Memory Sync",
                        key="journal_retry_hindsight_btn",
                        type="primary",
                        width="stretch",
                    ):
                        with st.spinner("Retrying Hindsight memory sync (no CSV changes)..."):
                            retry_res = retry_remember_trade(pending_unsynced)
                        if retry_res["success"]:
                            st.session_state.journal_pending_hindsight_trade = None
                            st.session_state.journal_pending_trade_fingerprint = None
                            _record_synced_summary(pending_unsynced)
                            st.success(retry_res["message"])
                            st.rerun()
                        else:
                            st.session_state.journal_last_sync_error = retry_res.get("message")
                            st.error(retry_res["message"])
                            if retry_res.get("error_detail"):
                                st.caption(f"Details: {retry_res['error_detail']}")
                with r_col2:
                    if st.button(
                        "Dismiss Notice",
                        key="journal_dismiss_retry_btn",
                        type="secondary",
                        width="stretch",
                    ):
                        st.session_state.journal_pending_hindsight_trade = None
                        st.session_state.journal_pending_trade_fingerprint = None
                        st.rerun()

    with st.container(border=True, key="journal_last_memory_card"):
        render_section_header(
            "Last Indexed Memory",
            icon_name="memory",
            subtitle="Session Hindsight reference",
        )
        if last_synced:
            pnl_cls = "tm-val-pos" if last_synced["profit_loss"] > 0 else ("tm-val-neg" if last_synced["profit_loss"] < 0 else "tm-val-neutral")
            st.markdown(
                f"""
                <div class="tm-recorded-facts-box" style="margin-bottom:0;">
                    <div class="tm-mono" style="font-size:0.74rem;color:#145A42;margin-bottom:0.22rem;">
                        {html.escape(last_synced["document_id"])} &bull; {html.escape(last_synced["date"][:19])}
                    </div>
                    <strong>{html.escape(last_synced["symbol"])}</strong> {html.escape(last_synced["trade_type"])} &bull;
                    {html.escape(last_synced["strategy"])} &bull;
                    <span class="{pnl_cls}">{_format_pnl(last_synced["profit_loss"])}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
        elif not trades.empty and not data_load_err:
            latest_row = trades.iloc[-1]
            row_dict = latest_row.to_dict()
            computed_doc = build_trade_document_id(row_dict)
            st.markdown(
                f"""
                <div class="tm-recorded-facts-box" style="margin-bottom:0;">
                    <div style="font-size:0.68rem;font-weight:700;text-transform:uppercase;color:#82621A;margin-bottom:0.2rem;">
                        Latest CSV Ledger Entry (Deterministic ID Preview)
                    </div>
                    <div class="tm-mono" style="font-size:0.73rem;color:#315B91;margin-bottom:0.2rem;">
                        {html.escape(computed_doc)}
                    </div>
                    <strong>{html.escape(str(row_dict.get("symbol", "")))}</strong>
                    ({html.escape(str(row_dict.get("trade_type", "")).upper())}) &bull;
                    {html.escape(str(row_dict.get("date", ""))[:19])} &bull;
                    P/L: <strong>{_format_pnl(float(row_dict.get("profit_loss", 0) or 0))}</strong>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.info("No indexed session memory yet. Save a simulated trade to retain its experience in Hindsight.")


def render_journal():
    apply_royal_heritage_theme()
    _init_journal_state()

    render_page_header(
        title="Simulated Trading Journal",
        subtitle="Record simulated trade executions, behavioural mindset, and risk-rule adherence for persistent AI memory.",
        badge_label="Educational Ledger • Non-Monetary",
    )

    render_gold_divider()

    trades = load_trades()
    data_load_err = get_last_data_error()

    left_col, right_col = st.columns([1.55, 1.0], gap="medium")

    with left_col:
        render_section_header(
            "Log Simulated Experience",
            icon_name="record",
            subtitle="Persisted to CSV & Hindsight memory",
        )

        with st.form("trade_journal_form"):
            row1_c1, row1_c2 = st.columns(2, gap="medium")
            with row1_c1:
                symbol = st.text_input(
                    "Simulated Symbol",
                    placeholder="Example: AAPL, EURUSD, DEMO",
                )
            with row1_c2:
                trade_type = st.selectbox(
                    "Direction",
                    ["buy", "sell"],
                    format_func=lambda val: "BUY (Simulated Long)" if val == "buy" else "SELL (Simulated Short)",
                )

            row2_c1, row2_c2, row2_c3 = st.columns(3, gap="medium")
            with row2_c1:
                entry_price = st.number_input(
                    "Entry Price",
                    min_value=0.01,
                    value=100.0,
                    step=1.0,
                )
            with row2_c2:
                exit_price = st.number_input(
                    "Exit Price",
                    min_value=0.01,
                    value=105.0,
                    step=1.0,
                )
            with row2_c3:
                quantity = st.number_input(
                    "Quantity (Fractional)",
                    min_value=0.01,
                    value=1.0,
                    step=0.01,
                    format="%.2f",
                    help="Supports fractional units (e.g. 0.10, 0.25, 1.50).",
                )

            row3_c1, row3_c2 = st.columns(2, gap="medium")
            with row3_c1:
                strategy = st.text_input(
                    "Strategy Playbook",
                    placeholder="Example: Opening Range Pullback",
                )
            with row3_c2:
                mindset = st.selectbox(
                    "Mindset Selection",
                    _MINDSET_OPTIONS,
                    help="Optional emotional context stored alongside reflection notes.",
                )

            risk_rule = st.text_input(
                "Risk-Rule Adherence / Predefined Rule",
                placeholder="What risk rule did you follow or test?",
            )

            notes = st.text_area(
                "Experience Notes & Reflection",
                placeholder="What did you observe or learn from this simulated trade?",
                height=88,
            )

            preview_pnl = _compute_preview_pnl(trade_type, entry_price, exit_price, quantity)
            preview_cls = "tm-val-pos" if preview_pnl > 0 else ("tm-val-neg" if preview_pnl < 0 else "tm-val-neutral")

            foot_c1, foot_c2 = st.columns([1.3, 1.1], vertical_alignment="center")
            with foot_c1:
                st.markdown(
                    f'<div style="font-size:0.86rem;color:rgba(37,48,68,0.82);padding:0.2rem 0;">'
                    f'<strong>Calculated Simulated P/L:</strong> '
                    f'<span class="{preview_cls} tm-mono">{_format_pnl(preview_pnl)}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with foot_c2:
                submitted = st.form_submit_button(
                    "Save Trade and Remember",
                    type="primary",
                    width="stretch",
                )

            if submitted:
                if not symbol.strip():
                    st.error("Please enter an asset or symbol.")
                else:
                    clean_notes = str(notes or "").strip()
                    if mindset and mindset != "Not Specified":
                        mindset_prefix = f"[Mindset: {mindset}]"
                        composed_notes = (
                            f"{mindset_prefix} {clean_notes}".strip()
                            if mindset_prefix not in clean_notes
                            else clean_notes
                        )
                    else:
                        composed_notes = clean_notes

                    trade = {
                        "symbol": symbol,
                        "trade_type": trade_type,
                        "entry_price": entry_price,
                        "exit_price": exit_price,
                        "quantity": quantity,
                        "strategy": strategy,
                        "risk_rule": risk_rule,
                        "notes": composed_notes,
                    }

                    submitted_fp = _build_trade_submission_fingerprint(trade)
                    pending_trade = st.session_state.get("journal_pending_hindsight_trade")
                    pending_fp = st.session_state.get("journal_pending_trade_fingerprint")

                    if pending_trade and pending_fp == submitted_fp:
                        with st.spinner("Retrying Hindsight memory sync for your saved CSV trade..."):
                            result = retry_remember_trade(pending_trade)
                        reused_existing_csv = True
                    else:
                        with st.spinner("Saving trade and updating memory..."):
                            result = save_trade_and_remember(trade)
                        reused_existing_csv = False

                    if result["success"]:
                        st.session_state.journal_pending_hindsight_trade = None
                        st.session_state.journal_pending_trade_fingerprint = None
                        _record_synced_summary(result["trade"])
                        st.success(result["message"])

                        _render_trade_outcome_card(result["trade"])

                        st.info(
                            "Your simulated trade is persisted in CSV storage and synchronized with Hindsight memory."
                        )
                    elif result.get("saved") and not result.get("memory_saved"):
                        st.session_state.journal_pending_hindsight_trade = result["trade"]
                        st.session_state.journal_pending_trade_fingerprint = submitted_fp
                        st.session_state.journal_last_sync_error = result.get("error_detail") or result.get("message")

                        if reused_existing_csv:
                            st.warning(
                                "CSV storage already recorded this trade (no duplicate row written). "
                                f"{result['message']}"
                            )
                        else:
                            st.warning(result["message"])

                        _render_trade_outcome_card(result["trade"])

                        detail_parts = []
                        if result.get("stage"):
                            detail_parts.append(f"Stage failed: {result['stage']}")
                        if result.get("error_category"):
                            detail_parts.append(result["error_category"])
                        if result.get("error"):
                            detail_parts.append(result["error"])
                        if detail_parts:
                            st.caption(" • ".join(detail_parts))
                        if result.get("error_detail"):
                            st.caption(f"Details: {result['error_detail']}")
                    else:
                        st.session_state.journal_last_sync_error = result.get("message")
                        error_message = (
                            result.get("message")
                            or result.get("answer")
                            or "Unable to save trade. Please try again."
                        )
                        st.error(error_message)
                        if result.get("stage"):
                            st.caption(f"Stage failed: {result['stage']} • Error type: {result.get('error', 'Error')}")
                        elif result.get("error"):
                            st.caption(f"Error type: {result['error']}")

    with right_col:
        _render_sync_sidebar_column(trades, data_load_err)

    render_gold_divider()

    if data_load_err:
        st.error(f"CSV Read Warning: {data_load_err}")

    render_section_header(
        "Journal History",
        icon_name="journal",
        subtitle=f"{len(trades)} recorded simulated trades",
    )

    with st.container(border=True, key="journal_history_card"):
        if not trades.empty:
            st.dataframe(
                trades.sort_values("date", ascending=False),
                width="stretch",
                hide_index=True,
                column_config=get_journal_column_config(),
            )
        else:
            st.info("No journal entries yet.")

    render_disclaimer_footer(
        "Educational simulation only. "
        "Recorded entries are persisted in CSV storage and Hindsight memory."
    )
