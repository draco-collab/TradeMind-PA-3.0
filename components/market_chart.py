import hashlib
import html
import math
import random
from datetime import datetime, timedelta

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from components.theme import PALETTE, get_gold_icon_svg, render_section_header

SUPPORTED_SYMBOLS = ("AAPL", "TSLA", "MSFT")
SUPPORTED_TIMEFRAMES = ("1D", "1W", "1M")

_ANCHOR_DATE = datetime(2026, 12, 17, 16, 0)

_SYMBOL_PROFILES = {
    "AAPL": {
        "label": "AAPL (Simulated Equity)",
        "base_price": 196.50,
        "volatility": 0.0055,
        "drift": 0.0006,
        "base_volume": 680_000,
    },
    "TSLA": {
        "label": "TSLA (Simulated Equity)",
        "base_price": 264.00,
        "volatility": 0.0115,
        "drift": 0.0004,
        "base_volume": 1_250_000,
    },
    "MSFT": {
        "label": "MSFT (Simulated Equity)",
        "base_price": 428.00,
        "volatility": 0.0048,
        "drift": 0.0007,
        "base_volume": 520_000,
    },
}

_TIMEFRAME_PROFILES = {
    "1D": {
        "bars": 39,
        "vol_scale": 0.45,
        "volume_mult": 1.0,
        "title_hint": "10-Min Simulated Session",
    },
    "1W": {
        "bars": 35,
        "vol_scale": 0.85,
        "volume_mult": 3.4,
        "title_hint": "1-Hour Simulated Multi-Session",
    },
    "1M": {
        "bars": 22,
        "vol_scale": 1.45,
        "volume_mult": 16.0,
        "title_hint": "Daily Simulated Sessions",
    },
}


def _build_seed(symbol: str, timeframe: str) -> int:
    """Create a cross-run deterministic integer seed for symbol/timeframe."""
    digest = hashlib.sha256(f"trademind-sim:{symbol}:{timeframe}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def _build_timestamps(timeframe: str) -> list[str]:
    """Generate deterministic formatted bar labels without weekend gaps."""
    if timeframe == "1D":
        start = _ANCHOR_DATE.replace(hour=9, minute=30, second=0, microsecond=0)
        return [(start + timedelta(minutes=10 * idx)).strftime("%H:%M") for idx in range(39)]

    if timeframe == "1W":
        days: list[datetime] = []
        cursor = _ANCHOR_DATE.replace(hour=9, minute=30, second=0, microsecond=0)
        while len(days) < 5:
            if cursor.weekday() < 5:
                days.append(cursor)
            cursor -= timedelta(days=1)
        days.reverse()

        labels: list[str] = []
        for day in days:
            for hour_offset in range(7):
                bar_time = day + timedelta(hours=hour_offset)
                labels.append(bar_time.strftime("%b %d %H:%M"))
        return labels

    days = []
    cursor = _ANCHOR_DATE.replace(hour=16, minute=0, second=0, microsecond=0)
    while len(days) < 22:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= timedelta(days=1)
    days.reverse()
    return [day.strftime("%b %d") for day in days]


def generate_synthetic_ohlcv(symbol: str, timeframe: str) -> pd.DataFrame:
    """
    Generate deterministic synthetic OHLCV sample data for educational charting.

    Values are purely synthetic and never represent live or historical market quotes.
    """
    norm_symbol = str(symbol).strip().upper()
    norm_timeframe = str(timeframe).strip().upper()

    if norm_symbol not in _SYMBOL_PROFILES:
        raise ValueError(f"Unsupported symbol: {symbol}")
    if norm_timeframe not in _TIMEFRAME_PROFILES:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    sym_cfg = _SYMBOL_PROFILES[norm_symbol]
    tf_cfg = _TIMEFRAME_PROFILES[norm_timeframe]

    rng = random.Random(_build_seed(norm_symbol, norm_timeframe))
    timestamps = _build_timestamps(norm_timeframe)
    n_bars = len(timestamps)

    step_vol = sym_cfg["volatility"] * tf_cfg["vol_scale"]
    step_drift = sym_cfg["drift"] * tf_cfg["vol_scale"]
    price = sym_cfg["base_price"] * (1.0 + rng.uniform(-0.015, 0.015))
    anchor_price = sym_cfg["base_price"]

    rows = []
    for idx, ts in enumerate(timestamps):
        gap = rng.gauss(0.0, step_vol * 0.25) if (norm_timeframe != "1D" and idx > 0) else 0.0
        open_p = max(1.0, round(price * (1.0 + gap), 2))

        wave = math.sin((idx / max(1, n_bars - 1)) * math.pi * 2.3) * step_vol * 0.45
        mean_rev = ((anchor_price - open_p) / anchor_price) * 0.06
        ret = step_drift + wave + mean_rev + rng.gauss(0.0, step_vol)
        close_p = max(1.0, round(open_p * (1.0 + ret), 2))

        wick_sigma = open_p * step_vol * 0.55
        high_p = round(max(open_p, close_p) + abs(rng.gauss(0.0, wick_sigma)), 2)
        low_p = round(max(0.5, min(open_p, close_p) - abs(rng.gauss(0.0, wick_sigma))), 2)

        intraday_pos = (idx % 7) / 6.0 if norm_timeframe == "1W" else idx / max(1, n_bars - 1)
        u_shape = 1.0 + 0.55 * ((intraday_pos - 0.5) * 2.0) ** 2
        range_impulse = 1.0 + min(2.2, ((high_p - low_p) / open_p) / max(step_vol, 1e-4) * 0.25)
        volume = int(
            max(
                1_000,
                sym_cfg["base_volume"]
                * tf_cfg["volume_mult"]
                * u_shape
                * range_impulse
                * rng.uniform(0.76, 1.28),
            )
        )

        rows.append(
            {
                "timestamp": ts,
                "open": open_p,
                "high": high_p,
                "low": low_p,
                "close": close_p,
                "volume": volume,
            }
        )
        price = close_p

    df = pd.DataFrame(rows)
    df["ema_8"] = df["close"].ewm(span=8, adjust=False).mean().round(2)
    return df


def build_market_candlestick_figure(
    df: pd.DataFrame, symbol: str, timeframe: str
) -> go.Figure:
    """Build a responsive Plotly candlestick + volume chart in Royal Heritage Fintech colors."""
    if df.empty:
        raise ValueError("Synthetic OHLCV dataframe is empty.")

    norm_symbol = str(symbol).strip().upper()
    norm_timeframe = str(timeframe).strip().upper()
    tf_hint = _TIMEFRAME_PROFILES.get(norm_timeframe, {}).get("title_hint", norm_timeframe)

    is_up = df["close"] >= df["open"]
    volume_colors = [
        "rgba(20, 90, 66, 0.78)" if up else "rgba(170, 36, 56, 0.78)"
        for up in is_up
    ]
    candle_hover_text = [
        (
            f"<b>{row.timestamp}</b><br>"
            f"Open (Sim): {row.open:,.2f}<br>"
            f"High (Sim): {row.high:,.2f}<br>"
            f"Low (Sim): {row.low:,.2f}<br>"
            f"Close (Sim): {row.close:,.2f}<br>"
            f"Volume (Sim): {row.volume:,}"
        )
        for row in df.itertuples(index=False)
    ]

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.10,
        row_heights=[0.70, 0.30],
    )

    fig.add_trace(
        go.Candlestick(
            x=df["timestamp"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name=f"{norm_symbol} (Simulated)",
            hovertext=candle_hover_text,
            hoverinfo="text",
            increasing=dict(
                line=dict(color=PALETTE["royal_green"], width=1.2),
                fillcolor=PALETTE["royal_green"],
            ),
            decreasing=dict(
                line=dict(color=PALETTE["spanish_red"], width=1.2),
                fillcolor=PALETTE["spanish_red"],
            ),
        ),
        row=1,
        col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=df["timestamp"],
            y=df["ema_8"],
            mode="lines",
            name="8-Bar Reference EMA",
            line=dict(color=PALETTE["royal_gold"], width=1.6, dash="dot"),
            hovertemplate="<b>%{x}</b><br>Reference EMA (Sim): %{y:.2f}<extra></extra>",
        ),
        row=1,
        col=1,
    )

    fig.add_trace(
        go.Bar(
            x=df["timestamp"],
            y=df["volume"],
            name="Simulated Volume",
            marker=dict(color=volume_colors, line=dict(width=0)),
            hovertemplate="<b>%{x}</b><br>Simulated Volume: %{y:,}<extra></extra>",
            showlegend=False,
        ),
        row=2,
        col=1,
    )

    x_nticks = 5

    fig.update_layout(
        title=dict(
            text=f"{norm_symbol} ({norm_timeframe}) • Simulated Market Chart",
            font=dict(size=13, color=PALETTE["main_text"]),
            x=0.5,
            xref="container",
            y=0.97,
            yref="container",
            xanchor="center",
            yanchor="top",
            automargin=True,
        ),
        height=560,
        autosize=True,
        hovermode="closest",
        paper_bgcolor=PALETTE["pearl_white"],
        plot_bgcolor=PALETTE["pearl_white"],
        font=dict(color=PALETTE["main_text"], size=12),
        margin=dict(l=76, r=28, t=88, b=68),
        hoverlabel=dict(
            bgcolor=PALETTE["pearl_white"],
            bordercolor=PALETTE["royal_gold"],
            font=dict(size=12, color=PALETTE["main_text"]),
            align="left",
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            bgcolor="rgba(255, 255, 255, 0.92)",
            bordercolor=PALETTE["champagne_gold"],
            borderwidth=1,
            font=dict(size=11, color=PALETTE["main_text"]),
        ),
        xaxis_rangeslider_visible=False,
        bargap=0.28,
    )

    fig.update_xaxes(
        type="category",
        nticks=x_nticks,
        tickangle=0,
        ticklabelstandoff=8,
        automargin=True,
        gridcolor=PALETTE["light_grey"],
        showline=True,
        linecolor="#D6DCE2",
        tickfont=dict(size=11, color=PALETTE["main_text"]),
    )
    fig.update_xaxes(showticklabels=False, row=1, col=1)
    fig.update_xaxes(
        title=dict(
            text="Session Timeline (Simulated)",
            standoff=14,
            font=dict(size=11.5, color="rgba(37, 48, 68, 0.78)"),
        ),
        row=2,
        col=1,
    )
    fig.update_yaxes(
        title=dict(
            text="Simulated Price",
            standoff=14,
            font=dict(size=12, color=PALETTE["main_text"]),
        ),
        nticks=6,
        ticklabelstandoff=6,
        automargin=True,
        gridcolor=PALETTE["light_grey"],
        showline=True,
        linecolor="#D6DCE2",
        tickformat=",.2f",
        tickfont=dict(size=11, color=PALETTE["main_text"]),
        row=1,
        col=1,
    )
    fig.update_yaxes(
        title=dict(
            text="Volume",
            standoff=14,
            font=dict(size=12, color=PALETTE["main_text"]),
        ),
        nticks=4,
        ticklabelstandoff=6,
        tickformat="~s",
        rangemode="tozero",
        automargin=True,
        gridcolor=PALETTE["light_grey"],
        showline=True,
        linecolor="#D6DCE2",
        tickfont=dict(size=11, color=PALETTE["main_text"]),
        row=2,
        col=1,
    )

    return fig


def _render_simulated_stats_strip(df: pd.DataFrame, symbol: str) -> None:
    """Render compact synthetic session OHLCV summary explicitly marked as simulated."""
    first_open = float(df["open"].iloc[0])
    last_close = float(df["close"].iloc[-1])
    period_high = float(df["high"].max())
    period_low = float(df["low"].min())
    total_volume = int(df["volume"].sum())
    pct_change = ((last_close - first_open) / first_open) * 100.0 if first_open else 0.0

    change_color = PALETTE["royal_green"] if pct_change >= 0 else PALETTE["spanish_red"]
    safe_symbol = html.escape(symbol)

    st.markdown(
        f"""
        <div class="tm-market-stats-row">
            <div class="tm-market-stat-chip tm-market-stat-chip-gold">
                <span class="tm-market-stat-label">{safe_symbol} Sim Close</span>
                <span class="tm-market-stat-val">{last_close:,.2f}</span>
            </div>
            <div class="tm-market-stat-chip">
                <span class="tm-market-stat-label">Sim Change</span>
                <span class="tm-market-stat-val" style="color:{change_color};">{pct_change:+.2f}%</span>
            </div>
            <div class="tm-market-stat-chip">
                <span class="tm-market-stat-label">Sim Open</span>
                <span class="tm-market-stat-val">{first_open:,.2f}</span>
            </div>
            <div class="tm-market-stat-chip">
                <span class="tm-market-stat-label">Sim High</span>
                <span class="tm-market-stat-val">{period_high:,.2f}</span>
            </div>
            <div class="tm-market-stat-chip">
                <span class="tm-market-stat-label">Sim Low</span>
                <span class="tm-market-stat-val">{period_low:,.2f}</span>
            </div>
            <div class="tm-market-stat-chip">
                <span class="tm-market-stat-label">Sim Volume</span>
                <span class="tm-market-stat-val">{total_volume:,}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_market_overview() -> None:
    """Render the interactive simulated Market Overview section for the Dashboard."""
    render_section_header(
        "Market Overview",
        icon_name="market",
        subtitle="Synthetic OHLCV candlestick & volume viewer",
    )

    with st.container(border=True, key="chart_market_overview_card"):
        shield_svg = get_gold_icon_svg("shield", size=16)
        st.markdown(
            f"""
            <div class="tm-market-disclaimer">
                <span class="tm-market-disclaimer-badge">
                    {shield_svg}
                    <span>SIMULATED MARKET DATA &mdash; NOT LIVE PRICES</span>
                </span>
                <span class="tm-market-disclaimer-note">
                    Deterministic synthetic OHLCV series for educational visualization only.
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        col_sym, col_tf = st.columns([1.25, 1.0], gap="medium")
        with col_sym:
            selected_symbol = st.segmented_control(
                "Simulated Symbol",
                options=list(SUPPORTED_SYMBOLS),
                default="AAPL",
                selection_mode="single",
                required=True,
                key="market_symbol_selector",
            )
        with col_tf:
            selected_timeframe = st.segmented_control(
                "Timeframe",
                options=list(SUPPORTED_TIMEFRAMES),
                default="1D",
                selection_mode="single",
                required=True,
                key="market_timeframe_selector",
            )

        symbol = selected_symbol or "AAPL"
        timeframe = selected_timeframe or "1D"

        try:
            ohlcv_df = generate_synthetic_ohlcv(symbol, timeframe)
            _render_simulated_stats_strip(ohlcv_df, symbol)
            fig = build_market_candlestick_figure(ohlcv_df, symbol, timeframe)
            st.plotly_chart(
                fig,
                width="stretch",
                theme=None,
                config={
                    "displaylogo": False,
                    "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
                },
            )
        except Exception as error:
            st.error(
                f"Unable to render the simulated market chart for {symbol} ({timeframe})."
            )
            st.caption(f"Details: {type(error).__name__}")
