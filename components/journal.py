import streamlit as st

from components.theme import (
    apply_royal_heritage_theme,
    get_journal_column_config,
    render_disclaimer_footer,
    render_gold_divider,
    render_page_header,
    render_premium_card_tag,
    render_section_header,
)
from services.assistant_logic import save_trade_and_remember
from services.data_service import load_trades


def _format_pnl(value: float) -> str:
    """Format P/L with explicit polarity sign when non-zero."""
    if value == 0:
        return "0.00"
    return f"{value:+.2f}"


def render_journal():
    apply_royal_heritage_theme()

    render_page_header(
        title="Trading Journal",
        subtitle="Record, review and remember your simulated trading experiences.",
        badge_label="Experience Ledger",
    )

    render_gold_divider()

    render_section_header(
        "Record a New Simulated Trade",
        icon_name="record",
        subtitle="Stored to CSV & Hindsight memory",
    )

    with st.form("trade_journal_form"):
        col1, col2 = st.columns(2)

        with col1:
            symbol = st.text_input(
                "Asset / Symbol",
                placeholder="Example: DEMO",
            )

            trade_type = st.selectbox(
                "Trade Type",
                ["buy", "sell"],
            )

            entry_price = st.number_input(
                "Entry Price",
                min_value=0.01,
                value=100.0,
                step=1.0,
            )

        with col2:
            exit_price = st.number_input(
                "Exit Price",
                min_value=0.01,
                value=105.0,
                step=1.0,
            )

            quantity = st.number_input(
                "Quantity",
                min_value=1,
                value=1,
                step=1,
            )

            strategy = st.text_input(
                "Strategy",
                placeholder="Describe your strategy",
            )

        risk_rule = st.text_input(
            "Predefined Risk Rule",
            placeholder="What risk rule did you follow?",
        )

        notes = st.text_area(
            "Trade Reflection",
            placeholder="What did you learn from this simulated trade?",
        )

        submitted = st.form_submit_button(
            "Save Trade and Remember",
            type="primary",
            width="stretch",
        )

        if submitted:
            if not symbol.strip():
                st.error("Please enter an asset or symbol.")
            else:
                trade = {
                    "symbol": symbol,
                    "trade_type": trade_type,
                    "entry_price": entry_price,
                    "exit_price": exit_price,
                    "quantity": quantity,
                    "strategy": strategy,
                    "risk_rule": risk_rule,
                    "notes": notes,
                }

                with st.spinner("Saving trade and updating memory..."):
                    result = save_trade_and_remember(trade)

                if result["success"]:
                    st.success(result["message"])

                    pnl = float(result["trade"]["profit_loss"])
                    pnl_tone = "pos" if pnl > 0 else ("neg" if pnl < 0 else "flat")

                    with st.container(border=True, key=f"journal_pnl_card_gold_{pnl_tone}"):
                        render_premium_card_tag("Trade Outcome")
                        st.metric("Simulated Profit / Loss", _format_pnl(pnl))

                    st.info(
                        "Your simulated trade has been saved "
                        "and its experience stored in Hindsight."
                    )
                else:
                    error_message = (
                        result.get("message")
                        or result.get("answer")
                        or "Unable to save trade. Please try again."
                    )
                    st.error(error_message)

                    if result.get("error"):
                        st.caption(f"Error type: {result['error']}")

    render_gold_divider()

    trades = load_trades()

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
