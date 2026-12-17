import streamlit as st

from services.assistant_logic import save_trade_and_remember
from services.data_service import load_trades


def render_journal():

    st.title("Trading Journal")
    st.caption("Record, review and remember your simulated trading experiences.")

    st.divider()

    st.subheader("Record a New Simulated Trade")

    with st.form("trade_journal_form"):

        col1, col2 = st.columns(2)

        with col1:
            symbol = st.text_input(
                "Asset / Symbol",
                placeholder="Example: DEMO"
            )

            trade_type = st.selectbox(
                "Trade Type",
                ["buy", "sell"]
            )

            entry_price = st.number_input(
                "Entry Price",
                min_value=0.01,
                value=100.0,
                step=1.0
            )

        with col2:
            exit_price = st.number_input(
                "Exit Price",
                min_value=0.01,
                value=105.0,
                step=1.0
            )

            quantity = st.number_input(
                "Quantity",
                min_value=1,
                value=1,
                step=1
            )

            strategy = st.text_input(
                "Strategy",
                placeholder="Describe your strategy"
            )

        risk_rule = st.text_input(
            "Predefined Risk Rule",
            placeholder="What risk rule did you follow?"
        )

        notes = st.text_area(
            "Trade Reflection",
            placeholder="What did you learn from this simulated trade?"
        )

        submitted = st.form_submit_button(
            "Save Trade and Remember",
            use_container_width=True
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
                    "notes": notes
                }

                with st.spinner("Saving trade and updating memory..."):

                    result = save_trade_and_remember(trade)

                if result["success"]:

                    st.success(result["message"])

                    st.metric(
                        "Simulated Profit / Loss",
                        f'{result["trade"]["profit_loss"]:.2f}'
                    )

                    st.info(
                        "Your simulated trade has been saved "
                        "and its experience stored in Hindsight."
                    )

                else:
                    st.error(result["message"])

                    if result.get("error"):
                        st.caption(
                            f"Error type: {result['error']}"
                        )

    st.divider()

    st.subheader("Journal History")

    trades = load_trades()

    if not trades.empty:

        st.dataframe(
            trades.sort_values(
                "date",
                ascending=False
            ),
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No journal entries yet.")
