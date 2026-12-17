import plotly.graph_objects as go
import streamlit as st

from components.market_chart import render_market_overview
from components.theme import (
    PALETTE,
    apply_royal_heritage_theme,
    get_journal_column_config,
    render_disclaimer_footer,
    render_gold_divider,
    render_page_header,
    render_premium_card_tag,
    render_section_header,
)
from services.analytics import get_analytics, get_equity_curve
from services.data_service import load_trades


def _format_signed(value: float) -> str:
    """Format numeric P/L values with explicit sign when non-zero."""
    if value == 0:
        return "0.00"
    return f"{value:+.2f}"


def _value_tone(value: float) -> str:
    """Map numeric values to semantic CSS tone suffixes."""
    if value > 0:
        return "pos"
    if value < 0:
        return "neg"
    return "flat"


def _build_equity_figure(equity) -> go.Figure:
    """Build a light Royal Heritage Fintech equity curve figure."""
    marker_colors = [
        PALETTE["spanish_red"] if val < 0 else PALETTE["royal_gold"]
        for val in equity["cumulative_pnl"]
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=equity["date"],
            y=equity["cumulative_pnl"],
            mode="lines+markers",
            name="Cumulative P/L",
            line=dict(color=PALETTE["royal_green"], width=3),
            fill="tozeroy",
            fillcolor="rgba(20, 90, 66, 0.08)",
            marker=dict(
                size=8,
                color=marker_colors,
                line=dict(color=PALETTE["royal_green"], width=1.8),
            ),
            hovertemplate="<b>%{x}</b><br>Cumulative P/L: %{y:+.2f}<extra></extra>",
        )
    )
    fig.add_hline(
        y=0,
        line_dash="dot",
        line_color=PALETTE["royal_gold"],
        line_width=1.2,
        opacity=0.75,
    )
    fig.update_layout(
        title=dict(
            text="Cumulative Simulated Profit / Loss",
            font=dict(size=15, color=PALETTE["main_text"]),
            x=0.01,
        ),
        xaxis_title="Date",
        yaxis_title="Cumulative P/L",
        paper_bgcolor=PALETTE["pearl_white"],
        plot_bgcolor=PALETTE["pearl_white"],
        font=dict(color=PALETTE["main_text"], size=12),
        margin=dict(l=16, r=16, t=48, b=16),
        hoverlabel=dict(
            bgcolor=PALETTE["pearl_white"],
            bordercolor=PALETTE["royal_gold"],
            font=dict(color=PALETTE["main_text"]),
        ),
        xaxis=dict(
            gridcolor=PALETTE["light_grey"],
            zerolinecolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#D6DCE2",
        ),
        yaxis=dict(
            gridcolor=PALETTE["light_grey"],
            zerolinecolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#D6DCE2",
        ),
        showlegend=False,
    )
    return fig


def _build_strategy_figure(strategy_data: dict) -> go.Figure:
    """Build a Royal Heritage Fintech strategy bar chart using green/red polarity."""
    strategies = [
        str(name).strip() if str(name).strip() else "Unspecified"
        for name in strategy_data.keys()
    ]
    values = [float(v) for v in strategy_data.values()]
    max_positive = max((v for v in values if v > 0), default=None)

    bar_colors = [
        PALETTE["spanish_red"] if val < 0 else PALETTE["royal_green"]
        for val in values
    ]
    border_colors = [
        PALETTE["royal_gold"]
        if (max_positive is not None and val == max_positive)
        else ("rgba(170, 36, 56, 0.9)" if val < 0 else "rgba(20, 90, 66, 0.9)")
        for val in values
    ]
    border_widths = [
        2.0 if (max_positive is not None and val == max_positive) else 0.8
        for val in values
    ]

    fig = go.Figure(
        data=[
            go.Bar(
                x=strategies,
                y=values,
                marker=dict(
                    color=bar_colors,
                    line=dict(color=border_colors, width=border_widths),
                ),
                text=[_format_signed(v) for v in values],
                textposition="outside",
                cliponaxis=False,
                hovertemplate="<b>%{x}</b><br>Simulated P/L: %{y:+.2f}<extra></extra>",
            )
        ]
    )
    fig.add_hline(
        y=0,
        line_dash="dot",
        line_color=PALETTE["royal_gold"],
        line_width=1.2,
        opacity=0.75,
    )
    fig.update_layout(
        title=dict(
            text="Net Simulated P/L by Strategy",
            font=dict(size=15, color=PALETTE["main_text"]),
            x=0.01,
        ),
        xaxis_title="Strategy",
        yaxis_title="Total Simulated P/L",
        paper_bgcolor=PALETTE["pearl_white"],
        plot_bgcolor=PALETTE["pearl_white"],
        font=dict(color=PALETTE["main_text"], size=12),
        margin=dict(l=16, r=16, t=48, b=24),
        hoverlabel=dict(
            bgcolor=PALETTE["pearl_white"],
            bordercolor=PALETTE["royal_gold"],
            font=dict(color=PALETTE["main_text"]),
        ),
        xaxis=dict(
            gridcolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#D6DCE2",
        ),
        yaxis=dict(
            gridcolor=PALETTE["light_grey"],
            zerolinecolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#D6DCE2",
        ),
        showlegend=False,
    )
    return fig


def _render_best_worst_strip(best_trade: float, worst_trade: float) -> None:
    """Render compact best/worst simulated trade highlights beneath KPI cards."""
    best_cls = f"tm-val-{_value_tone(best_trade)}"
    worst_cls = f"tm-val-{_value_tone(worst_trade)}"
    st.markdown(
        f"""
        <div class="tm-highlight-strip">
            <div class="tm-highlight-pill">
                <span class="tm-highlight-label">Best Simulated Trade:</span>
                <span class="{best_cls}">{_format_signed(best_trade)}</span>
            </div>
            <div class="tm-highlight-pill">
                <span class="tm-highlight-label">Worst Simulated Trade:</span>
                <span class="{worst_cls}">{_format_signed(worst_trade)}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_dashboard():
    apply_royal_heritage_theme()

    render_page_header(
        title="TradeMind PA 3.0",
        subtitle="Your simulated trading intelligence dashboard",
        badge_label="Performance Intelligence",
    )

    render_gold_divider()

    # Get analytics
    analytics = get_analytics()
    trades = load_trades()

    # Performance metrics
    render_section_header(
        "Performance Overview",
        icon_name="overview",
        subtitle="Simulated ledger summary",
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        with st.container(border=True, key="metric_card_total_trades"):
            st.metric("Total Trades", analytics["total_trades"])

    with col2:
        with st.container(border=True, key="metric_card_winning"):
            st.metric("Winning Trades", analytics["winning_trades"])

    with col3:
        losing_tone = "neg" if analytics["losing_trades"] > 0 else "flat"
        with st.container(border=True, key=f"metric_card_losing_{losing_tone}"):
            st.metric("Losing Trades", analytics["losing_trades"])

    col4, col5, col6 = st.columns(3)

    with col4:
        win_tone = (
            "pos"
            if analytics["win_rate"] >= 50
            else ("neg" if analytics["total_trades"] > 0 else "flat")
        )
        with st.container(border=True, key=f"metric_card_win_rate_gold_{win_tone}"):
            render_premium_card_tag("Key Benchmark")
            st.metric("Win Rate", f'{analytics["win_rate"]}%')

    with col5:
        total_pnl = analytics["total_profit_loss"]
        pnl_tone = _value_tone(total_pnl)
        with st.container(border=True, key=f"metric_card_total_pnl_gold_{pnl_tone}"):
            render_premium_card_tag("Net Performance")
            st.metric("Total Simulated P/L", _format_signed(total_pnl))

    with col6:
        avg_pnl = analytics["average_profit_loss"]
        avg_tone = _value_tone(avg_pnl)
        with st.container(border=True, key=f"metric_card_avg_pnl_{avg_tone}"):
            st.markdown(
                '<div class="tm-premium-tag" style="color: rgba(37,48,68,0.52);">Per-Trade Mean</div>',
                unsafe_allow_html=True,
            )
            st.metric("Average P/L", _format_signed(avg_pnl))

    if analytics["total_trades"] > 0:
        _render_best_worst_strip(
            analytics["best_trade"],
            analytics["worst_trade"],
        )

    render_gold_divider()

    # Interactive simulated market chart showcase
    render_market_overview()

    render_gold_divider()

    # Equity curve
    render_section_header(
        "Simulated Performance Curve",
        icon_name="curve",
        subtitle="Cumulative equity trajectory",
    )

    equity = get_equity_curve()

    with st.container(border=True, key="chart_equity_card"):
        if not equity.empty:
            fig = _build_equity_figure(equity)
            st.plotly_chart(fig, width="stretch", theme=None)
        else:
            st.info("No journal entries available yet.")

    render_gold_divider()

    # Strategy performance
    render_section_header(
        "Strategy Performance",
        icon_name="strategy",
        subtitle="Simulated return attribution",
    )

    strategy_data = analytics["strategy_performance"]

    with st.container(border=True, key="chart_strategy_card"):
        if strategy_data:
            fig_strategy = _build_strategy_figure(strategy_data)
            st.plotly_chart(fig_strategy, width="stretch", theme=None)
        else:
            st.info("No strategy data available.")

    render_gold_divider()

    # Recent journal entries
    render_section_header(
        "Recent Journal Entries",
        icon_name="journal",
        subtitle="Latest 5 recorded simulated trades",
    )

    with st.container(border=True, key="recent_journal_card"):
        if not trades.empty:
            recent_trades = trades.tail(5).iloc[::-1]
            st.dataframe(
                recent_trades,
                width="stretch",
                hide_index=True,
                column_config=get_journal_column_config(),
            )
        else:
            st.info("Your journal is currently empty.")

    render_disclaimer_footer(
        "Educational simulation only. "
        "All displayed results are based on recorded simulated trades."
    )
