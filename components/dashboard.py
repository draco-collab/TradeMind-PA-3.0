import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.market_chart import render_market_overview
from components.theme import (
    PALETTE,
    apply_royal_heritage_theme,
    build_status_badge_html,
    get_journal_column_config,
    render_disclaimer_footer,
    render_gold_divider,
    render_premium_card_tag,
    render_section_header,
)
from services.analytics import get_analytics, get_equity_curve
from services.data_service import get_last_data_error, load_trades
from services.hindsight_service import get_primary_bank_id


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


def _navigate_to(page_name: str) -> None:
    """Callback to switch top-level sidebar navigation safely."""
    st.session_state.nav_page = page_name


def _build_equity_figure(equity) -> go.Figure:
    """Build an Ivory Royal equity curve Plotly figure."""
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
            font=dict(size=13.5, color=PALETTE["main_text"]),
            x=0.5,
            xref="container",
            y=0.97,
            yref="container",
            xanchor="center",
            yanchor="top",
            automargin=True,
        ),
        height=380,
        autosize=True,
        paper_bgcolor=PALETTE["pearl_white"],
        plot_bgcolor=PALETTE["pearl_white"],
        font=dict(color=PALETTE["main_text"], size=12),
        margin=dict(l=72, r=24, t=60, b=72),
        hoverlabel=dict(
            bgcolor=PALETTE["pearl_white"],
            bordercolor=PALETTE["royal_gold"],
            font=dict(color=PALETTE["main_text"]),
        ),
        xaxis=dict(
            title=dict(text="Date", standoff=14),
            ticklabelstandoff=6,
            automargin=True,
            gridcolor=PALETTE["light_grey"],
            zerolinecolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#DCD7CA",
        ),
        yaxis=dict(
            title=dict(text="Cumulative P/L", standoff=14),
            ticklabelstandoff=6,
            automargin=True,
            gridcolor=PALETTE["light_grey"],
            zerolinecolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#DCD7CA",
        ),
        showlegend=False,
    )
    return fig


def _build_strategy_figure(strategy_data: dict) -> go.Figure:
    """Build an Ivory Royal strategy attribution bar chart preserving margins & labels."""
    strategies = [
        str(name).strip() if str(name).strip() else "Unspecified"
        for name in strategy_data.keys()
    ]
    values = [float(v) for v in strategy_data.values()]
    max_positive = max((v for v in values if v > 0), default=None)
    bar_colors = []
    for val in values:
        if val < 0:
            bar_colors.append(PALETTE["spanish_red"])
        elif max_positive is not None and val == max_positive:
            bar_colors.append(PALETTE["royal_green"])
        else:
            bar_colors.append(PALETTE["elegant_blue"])

    fig = go.Figure(
        data=[
            go.Bar(
                x=strategies,
                y=values,
                marker=dict(
                    color=bar_colors,
                    line=dict(color=PALETTE["royal_gold"], width=0.8),
                ),
                text=[_format_signed(v) for v in values],
                textposition="outside",
                textfont=dict(size=12, color=PALETTE["main_text"]),
                hovertemplate="<b>%{x}</b><br>Total Simulated P/L: %{y:+.2f}<extra></extra>",
                cliponaxis=False,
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
            font=dict(size=13.5, color=PALETTE["main_text"]),
            x=0.5,
            xref="container",
            y=0.97,
            yref="container",
            xanchor="center",
            yanchor="top",
            automargin=True,
        ),
        height=390,
        autosize=True,
        paper_bgcolor=PALETTE["pearl_white"],
        plot_bgcolor=PALETTE["pearl_white"],
        font=dict(color=PALETTE["main_text"], size=12),
        margin=dict(l=72, r=24, t=64, b=76),
        hoverlabel=dict(
            bgcolor=PALETTE["pearl_white"],
            bordercolor=PALETTE["royal_gold"],
            font=dict(color=PALETTE["main_text"]),
        ),
        xaxis=dict(
            title=dict(text="Strategy", standoff=14),
            ticklabelstandoff=6,
            automargin=True,
            gridcolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#DCD7CA",
        ),
        yaxis=dict(
            title=dict(text="Total Simulated P/L", standoff=14),
            ticklabelstandoff=6,
            automargin=True,
            rangemode="tozero",
            gridcolor=PALETTE["light_grey"],
            zerolinecolor=PALETTE["light_grey"],
            showline=True,
            linecolor="#DCD7CA",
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


def _compute_factual_journal_summary(trades: pd.DataFrame) -> dict:
    """Compute strictly factual strategy win rates and field-completeness counts from loaded CSV trades."""
    if trades is None or trades.empty:
        return {
            "latest_date": None,
            "strategy_rows": [],
            "risk_rule_count": 0,
            "notes_count": 0,
            "total": 0,
        }

    df = trades.copy()
    df["profit_loss"] = pd.to_numeric(df["profit_loss"], errors="coerce").fillna(0.0)
    norm_strat = (
        df["strategy"].fillna("").astype(str).str.strip().replace("", "Unspecified")
    )
    df["_norm_strat"] = norm_strat

    max_abs = float(df.groupby("_norm_strat")["profit_loss"].sum().abs().max() or 1.0)
    max_abs = max(max_abs, 1.0)

    strategy_rows = []
    for strat_name, grp in df.groupby("_norm_strat", sort=True):
        net_pnl = round(float(grp["profit_loss"].sum()), 2)
        count = len(grp)
        wins = int((grp["profit_loss"] > 0).sum())
        win_pct = round((wins / count) * 100.0, 1) if count else 0.0
        bar_pct = max(8, min(100, int(round((abs(net_pnl) / max_abs) * 100))))
        strategy_rows.append(
            {
                "strategy": strat_name,
                "net_pnl": net_pnl,
                "count": count,
                "win_pct": win_pct,
                "bar_pct": bar_pct,
            }
        )
    strategy_rows.sort(key=lambda item: item["net_pnl"], reverse=True)

    risk_rule_count = int(
        (df["risk_rule"].fillna("").astype(str).str.strip() != "").sum()
    )
    notes_count = int((df["notes"].fillna("").astype(str).str.strip() != "").sum())
    latest_date = str(df["date"].dropna().iloc[-1])[:19] if not df["date"].dropna().empty else None

    return {
        "latest_date": latest_date,
        "strategy_rows": strategy_rows,
        "risk_rule_count": risk_rule_count,
        "notes_count": notes_count,
        "total": len(df),
    }


def render_dashboard():
    apply_royal_heritage_theme()

    trades = load_trades()
    data_load_err = get_last_data_error()
    analytics = get_analytics()
    factual = _compute_factual_journal_summary(trades)
    active_bank = get_primary_bank_id()

    latest_session = (
        f"Latest Record: {factual['latest_date']} • Bank: {active_bank}"
        if factual["latest_date"]
        else f"Bank: {active_bank} • Ready for Entries"
    )
    sim_badge = build_status_badge_html("Educational Simulation", "ai")

    with st.container(border=True, key="chart_dash_hero_banner"):
        hero_col1, hero_col2 = st.columns([2.25, 1.05], vertical_alignment="center")
        with hero_col1:
            st.markdown(
                f"""
                <div style="margin-bottom:0.25rem;display:flex;flex-wrap:wrap;gap:0.55rem;align-items:center;">
                    {sim_badge}
                    <span class="tm-hero-session-pill">{html.escape(latest_session)}</span>
                </div>
                <h1 class="tm-hero-title">Welcome to TradeMind PA</h1>
                <div class="tm-hero-subtitle">
                    It remembers your decisions. Learns from your experiences. Challenges your recurring mistakes.
                </div>
                """,
                unsafe_allow_html=True,
            )
        with hero_col2:
            btn_col1, btn_col2 = st.columns(2, gap="small")
            with btn_col1:
                st.button(
                    "Open Hindsight",
                    key="dash_open_hindsight_btn",
                    type="secondary",
                    width="stretch",
                    on_click=_navigate_to,
                    args=("Memory Intelligence",),
                )
            with btn_col2:
                st.button(
                    "+ Log Trade",
                    key="dash_log_trade_btn",
                    type="primary",
                    width="stretch",
                    on_click=_navigate_to,
                    args=("Trading Journal",),
                )

    if data_load_err:
        err_clean = str(data_load_err).strip().rstrip(".")
        st.warning(
            f"CSV Read Warning: {err_clean}. "
            "Performance metrics and tables cannot reflect stored trades until CSV storage is repaired."
        )

    render_section_header(
        "Performance Overview",
        icon_name="overview",
        subtitle="Calculated directly from recorded CSV ledger entries",
    )

    wins = int(analytics["winning_trades"])
    losses = int(analytics["losing_trades"])
    total_pnl = float(analytics["total_profit_loss"])
    avg_pnl = float(analytics["average_profit_loss"])
    pnl_tone = _value_tone(total_pnl)
    win_tone = (
        "pos"
        if analytics["win_rate"] >= 50
        else ("neg" if analytics["total_trades"] > 0 else "flat")
    )
    winloss_tone = "pos" if wins > losses else ("neg" if losses > wins else "flat")

    kpi_col1, kpi_col2, kpi_col3, kpi_col4 = st.columns(4, gap="medium")

    with kpi_col1:
        with st.container(border=True, key="metric_card_total_trades"):
            st.metric("Total Trades", analytics["total_trades"])
            st.markdown(
                f'<div class="tm-kpi-subcaption">Recorded in local CSV ledger</div>',
                unsafe_allow_html=True,
            )

    with kpi_col2:
        with st.container(border=True, key=f"metric_card_winning_{winloss_tone}"):
            st.metric("Winning / Losing", f"{wins}W / {losses}L")
            st.markdown(
                f'<div class="tm-kpi-subcaption">Wins vs losses (non-monetary)</div>',
                unsafe_allow_html=True,
            )

    with kpi_col3:
        with st.container(border=True, key=f"metric_card_total_pnl_gold_{pnl_tone}"):
            render_premium_card_tag("Net Performance")
            st.metric("Total Simulated P/L", _format_signed(total_pnl))
            st.markdown(
                f'<div class="tm-kpi-subcaption">Virtual units • Non-monetary</div>',
                unsafe_allow_html=True,
            )

    with kpi_col4:
        with st.container(border=True, key=f"metric_card_win_rate_gold_{win_tone}"):
            render_premium_card_tag("Key Benchmark")
            st.metric("Win Rate", f'{analytics["win_rate"]}%')
            st.markdown(
                f'<div class="tm-kpi-subcaption">Avg P/L: {_format_signed(avg_pnl)}</div>',
                unsafe_allow_html=True,
            )

    if analytics["total_trades"] > 0:
        _render_best_worst_strip(
            analytics["best_trade"],
            analytics["worst_trade"],
        )

    render_gold_divider()

    # Primary Two-Column Analytics Row: Simulated Equity Curve (Left) & Strategy Performance (Right)
    chart_left, chart_right = st.columns([1.15, 1.0], gap="medium")

    equity = get_equity_curve()
    with chart_left:
        with st.container(border=True, key="chart_equity_card"):
            render_section_header(
                "Simulated Equity Curve",
                icon_name="curve",
                subtitle="Cumulative virtual ledger progression",
            )
            if data_load_err:
                st.warning("Equity curve unavailable because trading journal CSV loading failed.")
            elif not equity.empty:
                fig = _build_equity_figure(equity)
                st.plotly_chart(fig, width="stretch", theme=None)
            else:
                st.info("No journal entries available yet.")

    strategy_data = analytics["strategy_performance"]
    with chart_right:
        with st.container(border=True, key="chart_strategy_card"):
            render_section_header(
                "Strategy Performance",
                icon_name="strategy",
                subtitle="Simulated net contribution by playbook",
            )
            if data_load_err:
                st.warning("Strategy performance unavailable because trading journal CSV loading failed.")
            elif strategy_data:
                fig_strategy = _build_strategy_figure(strategy_data)
                st.plotly_chart(fig_strategy, width="stretch", theme=None)

                rows_html = []
                for row in factual["strategy_rows"]:
                    bar_color = (
                        PALETTE["royal_green"]
                        if row["net_pnl"] > 0
                        else (PALETTE["spanish_red"] if row["net_pnl"] < 0 else PALETTE["elegant_blue"])
                    )
                    val_cls = "tm-val-pos" if row["net_pnl"] > 0 else ("tm-val-neg" if row["net_pnl"] < 0 else "tm-val-neutral")
                    rows_html.append(
                        f'<div style="margin-top:0.42rem;">'
                        f'<div style="display:flex;justify-content:space-between;font-size:0.79rem;margin-bottom:0.15rem;">'
                        f'<strong>{html.escape(row["strategy"])}</strong>'
                        f'<span class="{val_cls}">{_format_signed(row["net_pnl"])} '
                        f'<span style="color:rgba(37,48,68,0.62);font-weight:500;">({row["count"]} trades • {row["win_pct"]:.0f}% WR)</span></span>'
                        f'</div>'
                        f'<div style="height:6px;background:#EFECE3;border-radius:999px;overflow:hidden;">'
                        f'<div style="width:{row["bar_pct"]}%;height:100%;background:{bar_color};border-radius:999px;"></div>'
                        f'</div></div>'
                    )
                st.markdown("".join(rows_html), unsafe_allow_html=True)
            else:
                st.info("No strategy data available.")

    render_gold_divider()

    # Interactive Simulated Market Chart Overview
    render_market_overview()

    render_gold_divider()

    # Historical Trade Ledger & Factual Hygiene / Outcome Tracking
    ledger_col, hygiene_col = st.columns([1.45, 1.0], gap="medium")

    with ledger_col:
        render_section_header(
            "Recent Journal Entries",
            icon_name="journal",
            subtitle="Latest 5 recorded simulated trades",
        )
        with st.container(border=True, key="recent_journal_card"):
            if data_load_err:
                st.warning("Recent journal entries could not be loaded cleanly from CSV.")
            elif not trades.empty:
                recent_trades = trades.tail(5).iloc[::-1]
                st.dataframe(
                    recent_trades,
                    width="stretch",
                    hide_index=True,
                    column_config=get_journal_column_config(),
                )
            else:
                st.info("Your journal is currently empty.")

    with hygiene_col:
        render_section_header(
            "Habit Hygiene",
            icon_name="shield",
            subtitle="Recorded field completeness",
        )
        with st.container(border=True, key="chart_hygiene_summary_card"):
            if data_load_err:
                st.warning("Hygiene summary unavailable while CSV loading fails.")
            elif factual["total"] > 0:
                total_n = factual["total"]
                rule_pct = round((factual["risk_rule_count"] / total_n) * 100.0, 1)
                notes_pct = round((factual["notes_count"] / total_n) * 100.0, 1)
                top_strat = (
                    factual["strategy_rows"][0]["strategy"]
                    if factual["strategy_rows"]
                    else "Unspecified"
                )
                st.markdown(
                    f"""
                    <div class="tm-sync-card">
                        <div class="tm-sync-head">
                            <span class="tm-sync-title">Risk Rule Documentation</span>
                            {build_status_badge_html(f"{factual['risk_rule_count']}/{total_n} Trades", "evidence", with_dot=False)}
                        </div>
                        <div class="tm-sync-meta">{rule_pct}% of simulated entries include a stated predefined risk rule.</div>
                    </div>
                    <div class="tm-sync-card">
                        <div class="tm-sync-head">
                            <span class="tm-sync-title">Reflection Notes Recorded</span>
                            {build_status_badge_html(f"{factual['notes_count']}/{total_n} Trades", "info", with_dot=False)}
                        </div>
                        <div class="tm-sync-meta">{notes_pct}% of entries record lessons or execution notes for Hindsight recall.</div>
                    </div>
                    <div class="tm-recorded-facts-box" style="margin-bottom:0;">
                        <strong>Leading Recorded Strategy (by Net Simulated P/L):</strong> {html.escape(top_strat)}<br/>
                        <strong>Per-Trade Mean P/L:</strong> {_format_signed(avg_pnl)}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.info("Log simulated trades in the Trading Journal to populate outcome tracking.")

    render_disclaimer_footer(
        "Educational simulation only. "
        "All market charts are synthetic and all ledger statistics reflect only recorded simulated trades."
    )
