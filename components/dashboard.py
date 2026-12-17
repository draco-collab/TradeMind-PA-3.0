import streamlit as st
import plotly.express as px

from services.analytics import get_analytics, get_equity_curve
from services.data_service import load_trades


def render_dashboard():

    st.title("TradeMind PA 3.0")
    st.caption("Your simulated trading intelligence dashboard")

    st.divider()

    # Get analytics
    analytics = get_analytics()
    trades = load_trades()

    # Performance metrics
    st.subheader("Performance Overview")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Total Trades",
        analytics["total_trades"]
    )

    col2.metric(
        "Winning Trades",
        analytics["winning_trades"]
    )

    col3.metric(
        "Losing Trades",
        analytics["losing_trades"]
    )

    col4, col5, col6 = st.columns(3)

    col4.metric(
        "Win Rate",
        f'{analytics["win_rate"]}%'
    )

    col5.metric(
        "Total Simulated P/L",
        f'{analytics["total_profit_loss"]:.2f}'
    )

    col6.metric(
        "Average P/L",
        f'{analytics["average_profit_loss"]:.2f}'
    )

    st.divider()

    # Equity curve
    st.subheader("Simulated Performance Curve")

    equity = get_equity_curve()

    if not equity.empty:

        fig = px.line(
            equity,
            x="date",
            y="cumulative_pnl",
            markers=True,
            title="Cumulative Simulated Profit / Loss"
        )

        fig.update_layout(
            xaxis_title="Date",
            yaxis_title="Cumulative P/L",
            template="plotly_dark"
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No journal entries available yet.")

    st.divider()

    # Strategy performance
    st.subheader("Strategy Performance")

    strategy_data = analytics["strategy_performance"]

    if strategy_data:

        st.bar_chart(strategy_data)

    else:
        st.info("No strategy data available.")

    st.divider()

    # Recent journal entries
    st.subheader("Recent Journal Entries")

    if not trades.empty:

        recent_trades = trades.tail(5).iloc[::-1]

        st.dataframe(
            recent_trades,
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("Your journal is currently empty.")

    st.caption(
        "Educational simulation only. "
        "All displayed results are based on recorded simulated trades."
    )
