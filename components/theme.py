import html
import streamlit as st

PALETTE = {
    "royal_green": "#145A42",
    "royal_gold": "#C6A04A",
    "champagne_gold": "#E5D3A1",
    "spanish_red": "#AA2438",
    "elegant_blue": "#315B91",
    "light_grey": "#E9ECEF",
    "pearl_white": "#FFFFFF",
    "main_text": "#253044",
}

_GOLD_ICON_PATHS = {
    "overview": (
        '<rect x="3" y="12" width="4" height="8" rx="1" fill="#E5D3A1" fill-opacity="0.35" stroke="#C6A04A" stroke-width="1.75"/>'
        '<rect x="10" y="7" width="4" height="13" rx="1" fill="#E5D3A1" fill-opacity="0.45" stroke="#C6A04A" stroke-width="1.75"/>'
        '<rect x="17" y="4" width="4" height="16" rx="1" fill="#C6A04A" fill-opacity="0.22" stroke="#C6A04A" stroke-width="1.75"/>'
    ),
    "curve": (
        '<path d="M3 17L8.5 11.5L13 14.5L21 6.5" stroke="#C6A04A" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M16 6.5H21V11.5" stroke="#C6A04A" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="8.5" cy="11.5" r="1.5" fill="#E5D3A1" stroke="#C6A04A" stroke-width="1.2"/>'
        '<circle cx="13" cy="14.5" r="1.5" fill="#E5D3A1" stroke="#C6A04A" stroke-width="1.2"/>'
    ),
    "strategy": (
        '<path d="M12 3V21" stroke="#C6A04A" stroke-width="1.75" stroke-linecap="round"/>'
        '<path d="M5 8H19" stroke="#C6A04A" stroke-width="1.75" stroke-linecap="round"/>'
        '<path d="M4 15L7 8L10 15C10 16.65 8.65 18 7 18C5.35 18 4 16.65 4 15Z" fill="#E5D3A1" fill-opacity="0.35" stroke="#C6A04A" stroke-width="1.5" stroke-linejoin="round"/>'
        '<path d="M14 15L17 8L20 15C20 16.65 18.65 18 17 18C15.35 18 14 16.65 14 15Z" fill="#E5D3A1" fill-opacity="0.35" stroke="#C6A04A" stroke-width="1.5" stroke-linejoin="round"/>'
        '<path d="M8 21H16" stroke="#C6A04A" stroke-width="1.75" stroke-linecap="round"/>'
    ),
    "journal": (
        '<path d="M5 4.5C5 3.67 5.67 3 6.5 3H18.5C19.05 3 19.5 3.45 19.5 4V20C19.5 20.55 19.05 21 18.5 21H6.5C5.67 21 5 20.33 5 19.5V4.5Z" fill="#E5D3A1" fill-opacity="0.22" stroke="#C6A04A" stroke-width="1.7"/>'
        '<path d="M8.5 3V21" stroke="#C6A04A" stroke-width="1.5"/>'
        '<path d="M12 8H16.5M12 12H16.5M12 16H15" stroke="#C6A04A" stroke-width="1.6" stroke-linecap="round"/>'
    ),
    "record": (
        '<path d="M12 20H20" stroke="#C6A04A" stroke-width="1.75" stroke-linecap="round"/>'
        '<path d="M15.5 4.5L19.5 8.5L9.5 18.5L4.5 19.5L5.5 14.5L15.5 4.5Z" fill="#E5D3A1" fill-opacity="0.3" stroke="#C6A04A" stroke-width="1.7" stroke-linejoin="round"/>'
        '<path d="M13.5 6.5L17.5 10.5" stroke="#C6A04A" stroke-width="1.5"/>'
    ),
    "assistant": (
        '<path d="M12 2.75L14.3 8.7L20.25 11L14.3 13.3L12 19.25L9.7 13.3L3.75 11L9.7 8.7L12 2.75Z" fill="#E5D3A1" fill-opacity="0.35" stroke="#C6A04A" stroke-width="1.65" stroke-linejoin="round"/>'
        '<circle cx="18.5" cy="18.5" r="1.5" fill="#C6A04A"/>'
    ),
    "memory": (
        '<path d="M12 3L20 7.5V16.5L12 21L4 16.5V7.5L12 3Z" fill="#E5D3A1" fill-opacity="0.28" stroke="#C6A04A" stroke-width="1.7" stroke-linejoin="round"/>'
        '<path d="M12 8L15.5 12L12 16L8.5 12L12 8Z" fill="#C6A04A" fill-opacity="0.45" stroke="#C6A04A" stroke-width="1.35" stroke-linejoin="round"/>'
    ),
    "creed": (
        '<path d="M12 3L14.6 9.4L21 12L14.6 14.6L12 21L9.4 14.6L3 12L9.4 9.4L12 3Z" fill="#E5D3A1" fill-opacity="0.3" stroke="#E5D3A1" stroke-width="1.5" stroke-linejoin="round"/>'
    ),
    "shield": (
        '<path d="M12 3L19 6V11.5C19 16 15.9 19.8 12 21C8.1 19.8 5 16 5 11.5V6L12 3Z" fill="#E5D3A1" fill-opacity="0.25" stroke="#C6A04A" stroke-width="1.6" stroke-linejoin="round"/>'
        '<path d="M12 8V12.5M12 15.5H12.01" stroke="#C6A04A" stroke-width="1.75" stroke-linecap="round"/>'
    ),
    "market": (
        '<path d="M7 4V20" stroke="#C6A04A" stroke-width="1.6" stroke-linecap="round"/>'
        '<rect x="4.75" y="8" width="4.5" height="7" rx="1" fill="#E5D3A1" fill-opacity="0.45" stroke="#C6A04A" stroke-width="1.5"/>'
        '<path d="M17 4V20" stroke="#C6A04A" stroke-width="1.6" stroke-linecap="round"/>'
        '<rect x="14.75" y="6.5" width="4.5" height="8.5" rx="1" fill="#C6A04A" fill-opacity="0.25" stroke="#C6A04A" stroke-width="1.5"/>'
    ),
}


def get_logo_svg(size: int = 40, variant: str = "sidebar") -> str:
    """Return a refined Royal Heritage Fintech SVG crest with subtle gold detailing."""
    shield_fill = "#104A36" if variant == "sidebar" else "#145A42"
    outer_stroke = "#C6A04A"
    inner_stroke = "#E5D3A1"
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 48 48" fill="none" '
        'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<path d="M24 3L41 10.2V23.5C41 33.8 33.7 41.9 24 45C14.3 41.9 7 33.8 7 23.5V10.2L24 3Z" '
        f'fill="{shield_fill}" stroke="{outer_stroke}" stroke-width="1.8"/>'
        f'<path d="M24 6.2L38 12.1V23.2C38 31.8 32 38.6 24 41.5C16 38.6 10 31.8 10 23.2V12.1L24 6.2Z" '
        f'stroke="{inner_stroke}" stroke-opacity="0.65" stroke-width="0.9"/>'
        '<rect x="14.5" y="23.5" width="3.5" height="9" rx="1" fill="#E5D3A1" fill-opacity="0.88"/>'
        '<rect x="22.25" y="16.5" width="3.5" height="16" rx="1" fill="#FFFFFF"/>'
        '<rect x="30" y="20" width="3.5" height="12.5" rx="1" fill="#E5D3A1" fill-opacity="0.88"/>'
        '<path d="M24 10.5L26.2 13L24 15.5L21.8 13L24 10.5Z" fill="#C6A04A"/>'
        '<path d="M13.5 34.5C17 36.2 20.5 36.8 24 36.8C27.5 36.8 31 36.2 34.5 34.5" '
        'stroke="#C6A04A" stroke-width="1.3" stroke-linecap="round"/>'
        "</svg>"
    )


def get_gold_icon_svg(icon_name: str, size: int = 18) -> str:
    """Return a small Royal Gold SVG icon for section headers and insight badges."""
    paths = _GOLD_ICON_PATHS.get(icon_name, _GOLD_ICON_PATHS["overview"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">{paths}</svg>'
    )


_THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

:root {
    --tm-royal-green: #145A42;
    --tm-royal-green-deep: #0F4734;
    --tm-royal-gold: #C6A04A;
    --tm-champagne-gold: #E5D3A1;
    --tm-spanish-red: #AA2438;
    --tm-elegant-blue: #315B91;
    --tm-elegant-blue-hover: #254873;
    --tm-light-grey: #E9ECEF;
    --tm-pearl-white: #FFFFFF;
    --tm-main-text: #253044;
    --tm-border-neutral: #D6DCE2;
}

/* Collapse injected style container so it adds zero vertical spacing */
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] > [data-testid="stMarkdownContainer"] > style:only-child),
[data-testid="stMarkdown"]:has(> [data-testid="stMarkdownContainer"] > style:only-child) {
    display: none !important;
    margin: 0 !important;
    padding: 0 !important;
    height: 0 !important;
}

/* Base Canvas & Typography */
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background-color: var(--tm-light-grey) !important;
    color: var(--tm-main-text) !important;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
}

[data-testid="stHeader"] {
    background-color: rgba(233, 236, 239, 0.90) !important;
    backdrop-filter: blur(8px);
    border-bottom: 1px solid rgba(198, 160, 74, 0.30) !important;
}

[data-testid="stMainBlockContainer"] {
    padding-top: 1.4rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1240px !important;
}

/* Sidebar: Royal Green Dominant Branding + Gold Details */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #145A42 0%, #0F4734 100%) !important;
    border-right: 1px solid rgba(198, 160, 74, 0.45) !important;
}

[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] button {
    color: var(--tm-pearl-white);
}

[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg,
[data-testid="stExpandSidebarButton"] svg {
    fill: currentColor;
}

[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {
    gap: 0.35rem;
}

[data-testid="stSidebar"] label[data-baseweb="radio"] {
    background: rgba(255, 255, 255, 0.04) !important;
    border: 1px solid rgba(229, 211, 161, 0.14) !important;
    border-radius: 10px !important;
    padding: 0.56rem 0.85rem !important;
    margin: 0 !important;
    transition: background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
    background: rgba(255, 255, 255, 0.10) !important;
    border-color: rgba(229, 211, 161, 0.38) !important;
}

[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) {
    background: rgba(255, 255, 255, 0.14) !important;
    border: 1px solid rgba(229, 211, 161, 0.58) !important;
    box-shadow: inset 3.5px 0 0 0 var(--tm-royal-gold), 0 3px 10px rgba(0, 0, 0, 0.14) !important;
}

[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) p {
    font-weight: 600 !important;
    color: var(--tm-pearl-white) !important;
}

/* Sidebar Branding Elements */
.tm-sidebar-brand {
    display: flex;
    align-items: center;
    gap: 0.78rem;
    padding: 0.2rem 0.1rem 0.35rem 0.1rem;
}

.tm-sidebar-logo-wrap {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.22));
}

.tm-sidebar-brand-eyebrow {
    font-size: 0.65rem;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--tm-champagne-gold) !important;
    margin-bottom: 0.12rem;
}

.tm-sidebar-brand-title {
    font-family: 'Cormorant Garamond', Georgia, 'Times New Roman', serif;
    font-size: 1.42rem;
    font-weight: 700;
    line-height: 1.1;
    color: var(--tm-pearl-white) !important;
    letter-spacing: 0.01em;
}

.tm-sidebar-version {
    display: inline-block;
    margin-left: 0.3rem;
    padding: 0.08rem 0.42rem;
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 0.66rem;
    font-weight: 700;
    letter-spacing: 0.05em;
    color: var(--tm-champagne-gold) !important;
    border: 1px solid rgba(198, 160, 74, 0.65);
    border-radius: 999px;
    background: rgba(198, 160, 74, 0.14);
    vertical-align: middle;
}

.tm-sidebar-subtitle {
    font-size: 0.77rem;
    color: rgba(255, 255, 255, 0.78) !important;
    margin-top: 0.18rem;
}

.tm-sidebar-gold-rule {
    height: 1px;
    width: 100%;
    margin: 0.85rem 0;
    background: linear-gradient(90deg, #C6A04A 0%, rgba(229, 211, 161, 0.45) 55%, rgba(229, 211, 161, 0.08) 100%);
}

.tm-sidebar-nav-label {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.70rem;
    font-weight: 700;
    letter-spacing: 0.13em;
    text-transform: uppercase;
    color: var(--tm-champagne-gold) !important;
    margin-bottom: 0.45rem;
}

.tm-sidebar-nav-dot {
    width: 5px;
    height: 5px;
    transform: rotate(45deg);
    background-color: var(--tm-royal-gold);
    display: inline-block;
}

.tm-sidebar-creed {
    background: rgba(11, 56, 40, 0.68);
    border: 1px solid rgba(198, 160, 74, 0.48);
    border-left: 3px solid var(--tm-royal-gold);
    border-radius: 10px;
    padding: 0.85rem 0.95rem;
    box-shadow: inset 0 1px 0 rgba(229, 211, 161, 0.14);
}

.tm-sidebar-creed-head {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--tm-champagne-gold) !important;
    margin-bottom: 0.42rem;
}

.tm-sidebar-creed-body {
    font-size: 0.82rem;
    line-height: 1.5;
    color: rgba(255, 255, 255, 0.92) !important;
}

.tm-sidebar-foot {
    margin-top: 0.85rem;
    font-size: 0.71rem;
    color: rgba(229, 211, 161, 0.78) !important;
    letter-spacing: 0.03em;
}

/* Executive Page Header Banner */
.tm-hero-banner {
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-left: 4px solid var(--tm-royal-green);
    border-radius: 12px;
    padding: 1.15rem 1.45rem 1.05rem 1.35rem;
    box-shadow: 0 3px 12px rgba(37, 48, 68, 0.05);
    margin-bottom: 0.35rem;
}

.tm-hero-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    flex-wrap: wrap;
}

.tm-hero-brand-row {
    display: flex;
    align-items: center;
    gap: 0.95rem;
}

.tm-hero-eyebrow {
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--tm-royal-green);
    margin-bottom: 0.15rem;
}

.tm-hero-title {
    font-family: 'Cormorant Garamond', Georgia, 'Times New Roman', serif;
    font-size: 1.95rem;
    font-weight: 700;
    line-height: 1.12;
    color: var(--tm-main-text);
    margin: 0;
}

.tm-hero-subtitle {
    font-size: 0.92rem;
    color: rgba(37, 48, 68, 0.76);
    margin-top: 0.25rem;
}

.tm-hero-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.38rem;
    padding: 0.32rem 0.72rem;
    border-radius: 999px;
    border: 1px solid var(--tm-champagne-gold);
    background: rgba(229, 211, 161, 0.16);
    color: var(--tm-main-text);
    font-size: 0.71rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
}

.tm-hero-badge-dot {
    width: 6px;
    height: 6px;
    border-radius: 999px;
    background: var(--tm-royal-gold);
}

.tm-hero-gold-line {
    height: 1.5px;
    margin-top: 0.9rem;
    background: linear-gradient(90deg, var(--tm-royal-gold) 0%, var(--tm-champagne-gold) 38%, rgba(233, 236, 239, 0.85) 100%);
}

/* Gold Section Dividers & Section Headers */
.tm-gold-divider {
    position: relative;
    height: 1px;
    margin: 1.35rem 0 1.15rem 0;
    background: linear-gradient(
        90deg,
        rgba(233, 236, 239, 0.1) 0%,
        var(--tm-champagne-gold) 20%,
        var(--tm-royal-gold) 50%,
        var(--tm-champagne-gold) 80%,
        rgba(233, 236, 239, 0.1) 100%
    );
}

.tm-gold-divider-diamond {
    position: absolute;
    left: 50%;
    top: 50%;
    width: 7px;
    height: 7px;
    background: var(--tm-royal-gold);
    border: 1.5px solid var(--tm-light-grey);
    transform: translate(-50%, -50%) rotate(45deg);
}

.tm-section-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    padding-bottom: 0.5rem;
    margin-bottom: 0.85rem;
    border-bottom: 1px solid var(--tm-border-neutral);
    background-image: linear-gradient(90deg, var(--tm-royal-gold) 0%, var(--tm-champagne-gold) 26%, transparent 55%);
    background-position: bottom left;
    background-size: 100% 1.5px;
    background-repeat: no-repeat;
}

.tm-section-left {
    display: flex;
    align-items: center;
    gap: 0.65rem;
}

.tm-section-icon {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    background: rgba(229, 211, 161, 0.18);
    border: 1px solid var(--tm-champagne-gold);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.tm-section-title {
    font-size: 1.12rem;
    font-weight: 700;
    color: var(--tm-main-text);
    letter-spacing: -0.01em;
    margin: 0;
}

.tm-section-subtitle {
    font-size: 0.80rem;
    color: rgba(37, 48, 68, 0.68);
}

/* Metric Cards */
[class*="st-key-metric_card_"],
[class*="st-key-journal_pnl_card_"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-radius: 12px !important;
    padding: 0.9rem 1.05rem !important;
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.04) !important;
    transition: box-shadow 0.18s ease, transform 0.18s ease;
}

/* Selected Premium Metric Cards with Fine Gold Borders */
[class*="st-key-metric_card_win_rate_gold"],
[class*="st-key-metric_card_total_pnl_gold"],
[class*="st-key-journal_pnl_card_gold"] {
    background: linear-gradient(180deg, #FFFFFF 0%, #FFFCF4 100%) !important;
    border: 1.5px solid var(--tm-royal-gold) !important;
    box-shadow: inset 0 3px 0 0 var(--tm-champagne-gold), 0 4px 14px rgba(198, 160, 74, 0.13) !important;
}

.tm-premium-tag {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.65rem;
    font-weight: 700;
    letter-spacing: 0.11em;
    text-transform: uppercase;
    color: var(--tm-royal-gold);
    margin-bottom: 0.15rem;
}

[data-testid="stMetric"] {
    background: transparent !important;
    padding: 0 !important;
}

[data-testid="stMetricLabel"] p {
    color: rgba(37, 48, 68, 0.72) !important;
    font-size: 0.83rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.01em !important;
}

[data-testid="stMetricValue"],
[data-testid="stMetricValue"] [data-testid="stMarkdownContainer"],
[data-testid="stMetricValue"] p {
    color: var(--tm-main-text) !important;
    font-size: 1.72rem !important;
    font-weight: 700 !important;
    font-variant-numeric: tabular-nums !important;
}

/* Semantic Positive (Royal Green) & Negative (Spanish Red) Metric Values */
[class*="st-key-metric_card_winning"] [data-testid="stMetricValue"],
[class*="st-key-metric_card_winning"] [data-testid="stMetricValue"] *,
[class*="st-key-metric_card_"][class*="_pos"] [data-testid="stMetricValue"],
[class*="st-key-metric_card_"][class*="_pos"] [data-testid="stMetricValue"] *,
[class*="st-key-journal_pnl_card_"][class*="_pos"] [data-testid="stMetricValue"],
[class*="st-key-journal_pnl_card_"][class*="_pos"] [data-testid="stMetricValue"] * {
    color: var(--tm-royal-green) !important;
}

[class*="st-key-metric_card_"][class*="_neg"] [data-testid="stMetricValue"],
[class*="st-key-metric_card_"][class*="_neg"] [data-testid="stMetricValue"] *,
[class*="st-key-journal_pnl_card_"][class*="_neg"] [data-testid="stMetricValue"],
[class*="st-key-journal_pnl_card_"][class*="_neg"] [data-testid="stMetricValue"] * {
    color: var(--tm-spanish-red) !important;
}

/* Secondary Summary Strip (Best / Worst Trade) */
.tm-highlight-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 0.85rem;
    margin-top: 0.75rem;
}

.tm-highlight-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-radius: 999px;
    padding: 0.34rem 0.85rem;
    font-size: 0.81rem;
    color: var(--tm-main-text);
    font-variant-numeric: tabular-nums;
}

.tm-highlight-label {
    color: rgba(37, 48, 68, 0.70);
    font-weight: 600;
}

.tm-val-pos {
    color: var(--tm-royal-green);
    font-weight: 700;
}

.tm-val-neg {
    color: var(--tm-spanish-red);
    font-weight: 700;
}

.tm-val-neutral {
    color: var(--tm-main-text);
    font-weight: 700;
}

/* Pearl White Cards for Charts, Tables & Forms */
[class*="st-key-chart_"],
[class*="st-key-recent_journal_card"],
[class*="st-key-journal_history_card"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-top: 2px solid var(--tm-champagne-gold) !important;
    border-radius: 12px !important;
    padding: 1rem 1.15rem !important;
    box-shadow: 0 2px 10px rgba(37, 48, 68, 0.04) !important;
}

[data-testid="stForm"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-top: 2.5px solid var(--tm-royal-gold) !important;
    border-radius: 12px !important;
    padding: 1.35rem 1.45rem !important;
    box-shadow: 0 3px 12px rgba(37, 48, 68, 0.05) !important;
}

/* Form & Text Inputs inside Pearl White surfaces */
[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"] > div {
    background-color: #F8F9FA !important;
    border-color: #CFD6DF !important;
    border-radius: 8px !important;
    color: var(--tm-main-text) !important;
}

[data-baseweb="input"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"] > div:focus-within {
    border-color: var(--tm-elegant-blue) !important;
    box-shadow: 0 0 0 2px rgba(49, 91, 145, 0.16) !important;
    background-color: var(--tm-pearl-white) !important;
}

/* Primary Interactive Buttons: Elegant Blue (#315B91) */
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"] {
    background-color: var(--tm-elegant-blue) !important;
    border-color: var(--tm-elegant-blue) !important;
    color: var(--tm-pearl-white) !important;
    font-weight: 600 !important;
    border-radius: 8px !important;
    transition: background-color 0.16s ease, box-shadow 0.16s ease;
}

[data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    background-color: var(--tm-elegant-blue-hover) !important;
    border-color: var(--tm-elegant-blue-hover) !important;
    box-shadow: 0 3px 10px rgba(49, 91, 145, 0.24) !important;
}

[data-testid="stBaseButton-secondary"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid rgba(49, 91, 145, 0.55) !important;
    color: var(--tm-elegant-blue) !important;
    font-weight: 500 !important;
    border-radius: 8px !important;
}

[data-testid="stBaseButton-secondary"]:hover {
    background-color: rgba(49, 91, 145, 0.07) !important;
    border-color: var(--tm-elegant-blue) !important;
    color: var(--tm-elegant-blue-hover) !important;
}

/* Segmented Controls (Symbol & Timeframe Selectors): Elegant Blue Active */
[data-testid="stBaseButton-segmented_control"] {
    background-color: #F8F9FA !important;
    border-color: var(--tm-border-neutral) !important;
    color: var(--tm-main-text) !important;
    font-weight: 600 !important;
}

[data-testid="stBaseButton-segmented_control"]:hover {
    border-color: var(--tm-elegant-blue) !important;
    color: var(--tm-elegant-blue) !important;
}

[data-testid="stBaseButton-segmented_controlActive"] {
    background-color: var(--tm-elegant-blue) !important;
    border-color: var(--tm-elegant-blue) !important;
    color: var(--tm-pearl-white) !important;
    font-weight: 700 !important;
    box-shadow: 0 2px 6px rgba(49, 91, 145, 0.22) !important;
}

/* Simulated Market Overview Card, Disclaimer & Telemetry Strip */
.tm-market-disclaimer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.6rem;
    background: linear-gradient(90deg, rgba(229, 211, 161, 0.24) 0%, rgba(255, 255, 255, 0.96) 100%);
    border: 1px solid var(--tm-champagne-gold);
    border-left: 3.5px solid var(--tm-royal-gold);
    border-radius: 9px;
    padding: 0.5rem 0.85rem;
    margin-bottom: 0.75rem;
}

.tm-market-disclaimer-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    font-size: 0.73rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    color: var(--tm-main-text);
}

.tm-market-disclaimer-note {
    font-size: 0.77rem;
    color: rgba(37, 48, 68, 0.76);
}

.tm-market-stats-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.55rem;
    margin: 0.35rem 0 0.55rem 0;
}

.tm-market-stat-chip {
    background: #F8F9FA;
    border: 1px solid var(--tm-border-neutral);
    border-radius: 8px;
    padding: 0.38rem 0.72rem;
    font-size: 0.79rem;
    font-variant-numeric: tabular-nums;
}

.tm-market-stat-chip-gold {
    background: linear-gradient(180deg, #FFFFFF 0%, #FFFCF4 100%);
    border: 1px solid var(--tm-royal-gold);
}

.tm-market-stat-label {
    font-size: 0.68rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: rgba(37, 48, 68, 0.64);
    display: block;
}

.tm-market-stat-val {
    font-weight: 700;
    color: var(--tm-main-text);
}

/* Alerts: Spanish Red for Errors, Royal Green for Success, Gold/Blue for Guidance */
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
    background-color: rgba(170, 36, 56, 0.08) !important;
    border: 1px solid rgba(170, 36, 56, 0.32) !important;
    border-left: 4px solid var(--tm-spanish-red) !important;
    color: var(--tm-spanish-red) !important;
    border-radius: 10px !important;
}

[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) * {
    color: var(--tm-spanish-red) !important;
}

[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
    background-color: rgba(20, 90, 66, 0.08) !important;
    border: 1px solid rgba(20, 90, 66, 0.30) !important;
    border-left: 4px solid var(--tm-royal-green) !important;
    color: var(--tm-royal-green) !important;
    border-radius: 10px !important;
}

[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) * {
    color: var(--tm-royal-green) !important;
}

[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {
    background-color: rgba(49, 91, 145, 0.07) !important;
    border: 1px solid rgba(49, 91, 145, 0.24) !important;
    border-left: 4px solid var(--tm-elegant-blue) !important;
    color: var(--tm-main-text) !important;
    border-radius: 10px !important;
}

[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {
    background-color: rgba(229, 211, 161, 0.22) !important;
    border: 1px solid var(--tm-royal-gold) !important;
    border-left: 4px solid var(--tm-royal-gold) !important;
    color: var(--tm-main-text) !important;
    border-radius: 10px !important;
}

/* AI Assistant Chat & Memory Insight Highlights */
.tm-guidance-card {
    display: flex;
    align-items: flex-start;
    gap: 0.75rem;
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-champagne-gold);
    border-left: 4px solid var(--tm-royal-green);
    border-radius: 10px;
    padding: 0.85rem 1.05rem;
    margin-bottom: 0.85rem;
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.04);
}

.tm-guidance-text {
    font-size: 0.90rem;
    color: var(--tm-main-text);
    line-height: 1.5;
}

[data-testid="stChatMessage"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-radius: 12px !important;
    padding: 0.95rem 1.15rem !important;
    margin-bottom: 0.65rem !important;
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.04) !important;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {
    border: 1px solid var(--tm-champagne-gold) !important;
    border-left: 3.5px solid var(--tm-royal-green) !important;
    background: linear-gradient(180deg, #FFFFFF 0%, #FFFCF4 100%) !important;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    border-left: 3.5px solid var(--tm-elegant-blue) !important;
}

[data-testid="stExpander"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-champagne-gold) !important;
    border-radius: 10px !important;
    overflow: hidden;
}

[data-testid="stExpander"] summary {
    background-color: rgba(229, 211, 161, 0.14) !important;
    color: var(--tm-main-text) !important;
    font-weight: 600 !important;
}

[data-testid="stExpanderDetails"] {
    background-color: var(--tm-pearl-white) !important;
}

.tm-memory-highlight-banner {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: var(--tm-royal-green);
    margin: 0.15rem 0 0.55rem 0;
}

.tm-memory-insight-card {
    background: linear-gradient(90deg, rgba(229, 211, 161, 0.22) 0%, rgba(255, 255, 255, 0.96) 100%);
    border: 1px solid var(--tm-champagne-gold);
    border-left: 3.5px solid var(--tm-royal-gold);
    border-radius: 9px;
    padding: 0.68rem 0.9rem;
    margin-bottom: 0.5rem;
}

.tm-memory-insight-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.28rem;
}

.tm-memory-insight-label {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: #9A7828;
}

.tm-memory-type-pill {
    font-size: 0.66rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--tm-royal-green);
    background: rgba(20, 90, 66, 0.09);
    border: 1px solid rgba(20, 90, 66, 0.22);
    border-radius: 999px;
    padding: 0.08rem 0.48rem;
}

.tm-memory-insight-text {
    font-size: 0.87rem;
    line-height: 1.5;
    color: var(--tm-main-text);
}

/* Chat Input Bar */
[data-testid="stBottom"] {
    background-color: var(--tm-light-grey) !important;
    border-top: 1px solid rgba(198, 160, 74, 0.26);
}

[data-testid="stChatInput"] > div {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 10px rgba(37, 48, 68, 0.06) !important;
}

[data-testid="stChatInput"] > div:focus-within {
    border-color: var(--tm-elegant-blue) !important;
    box-shadow: 0 0 0 2px rgba(49, 91, 145, 0.16) !important;
}

[data-testid="stChatInputSubmitButton"] {
    background-color: var(--tm-elegant-blue) !important;
    color: var(--tm-pearl-white) !important;
    border-radius: 8px !important;
}

[data-testid="stChatInputSubmitButton"]:hover {
    background-color: var(--tm-elegant-blue-hover) !important;
}

/* DataFrame Card Styling */
[data-testid="stDataFrame"] {
    border-radius: 8px;
    overflow: hidden;
}

/* Footer Institutional Disclaimer */
.tm-disclaimer-footer {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid var(--tm-border-neutral);
    border-left: 3px solid var(--tm-royal-gold);
    border-radius: 9px;
    padding: 0.62rem 0.95rem;
    margin-top: 0.6rem;
    font-size: 0.80rem;
    color: rgba(37, 48, 68, 0.78);
}
</style>
"""


def apply_royal_heritage_theme() -> None:
    """Inject the Royal Heritage Fintech stylesheet for consistent cross-page rendering."""
    st.markdown(_THEME_CSS, unsafe_allow_html=True)


def render_sidebar_branding() -> None:
    """Render the Royal Green and Gold heritage crest and wordmark in the sidebar."""
    logo_svg = get_logo_svg(size=42, variant="sidebar")
    st.sidebar.markdown(
        f"""
        <div class="tm-sidebar-brand">
            <div class="tm-sidebar-logo-wrap">{logo_svg}</div>
            <div>
                <div class="tm-sidebar-brand-eyebrow">Royal Heritage Fintech</div>
                <div class="tm-sidebar-brand-title">
                    TradeMind <span class="tm-sidebar-version">PA 3.0</span>
                </div>
                <div class="tm-sidebar-subtitle">Your Personal Trading Intelligence</div>
            </div>
        </div>
        <div class="tm-sidebar-gold-rule"></div>
        <div class="tm-sidebar-nav-label">
            <span class="tm-sidebar-nav-dot"></span>
            <span>Navigation</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_creed() -> None:
    """Render the subtle gold-trimmed Trading Creed panel in the sidebar."""
    creed_icon = get_gold_icon_svg("creed", size=15)
    st.sidebar.markdown(
        f"""
        <div class="tm-sidebar-gold-rule"></div>
        <div class="tm-sidebar-creed">
            <div class="tm-sidebar-creed-head">
                {creed_icon}
                <span>Trading Creed</span>
            </div>
            <div class="tm-sidebar-creed-body">
                Remember your decisions.<br/>
                Learn from your experiences.<br/>
                Challenge recurring mistakes.
            </div>
        </div>
        <div class="tm-sidebar-foot">
            Simulated Intelligence &bull; Hindsight &amp; Gemini
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str, badge_label: str) -> None:
    """Render a consistent Pearl White & Royal Green page header with gold accent lines."""
    logo_svg = get_logo_svg(size=40, variant="header")
    safe_title = html.escape(title)
    safe_subtitle = html.escape(subtitle)
    safe_badge = html.escape(badge_label)
    st.markdown(
        f"""
        <div class="tm-hero-banner">
            <div class="tm-hero-top">
                <div class="tm-hero-brand-row">
                    <div>{logo_svg}</div>
                    <div>
                        <div class="tm-hero-eyebrow">TradeMind PA 3.0 &bull; Royal Heritage Edition</div>
                        <h1 class="tm-hero-title">{safe_title}</h1>
                        <div class="tm-hero-subtitle">{safe_subtitle}</div>
                    </div>
                </div>
                <div class="tm-hero-badge">
                    <span class="tm-hero-badge-dot"></span>
                    <span>{safe_badge}</span>
                </div>
            </div>
            <div class="tm-hero-gold-line"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_gold_divider() -> None:
    """Render a restrained gold gradient divider with a centered diamond ornament."""
    st.markdown(
        '<div class="tm-gold-divider"><span class="tm-gold-divider-diamond"></span></div>',
        unsafe_allow_html=True,
    )


def render_section_header(title: str, icon_name: str, subtitle: str | None = None) -> None:
    """Render a section heading paired with a small gold icon accent and hairline underline."""
    icon_svg = get_gold_icon_svg(icon_name, size=18)
    safe_title = html.escape(title)
    subtitle_html = (
        f'<span class="tm-section-subtitle">{html.escape(subtitle)}</span>'
        if subtitle
        else ""
    )
    st.markdown(
        f"""
        <div class="tm-section-header">
            <div class="tm-section-left">
                <span class="tm-section-icon">{icon_svg}</span>
                <h2 class="tm-section-title">{safe_title}</h2>
            </div>
            {subtitle_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_premium_card_tag(label: str) -> None:
    """Render a subtle gold micro-tag inside selected premium metric cards."""
    icon_svg = get_gold_icon_svg("assistant", size=12)
    st.markdown(
        f'<div class="tm-premium-tag">{icon_svg}<span>{html.escape(label)}</span></div>',
        unsafe_allow_html=True,
    )


def render_memory_insight_card(index: int, text: str, memory_type: str = "memory") -> None:
    """Render an AI memory insight card highlighted with Royal Gold and Soft Champagne Gold."""
    icon_svg = get_gold_icon_svg("memory", size=14)
    safe_text = html.escape(text)
    safe_type = html.escape(str(memory_type or "memory").replace("_", " "))
    st.markdown(
        f"""
        <div class="tm-memory-insight-card">
            <div class="tm-memory-insight-meta">
                <span class="tm-memory-insight-label">
                    {icon_svg}
                    <span>Memory Insight #{index}</span>
                </span>
                <span class="tm-memory-type-pill">{safe_type}</span>
            </div>
            <div class="tm-memory-insight-text">{safe_text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_disclaimer_footer(text: str) -> None:
    """Render a subtle institutional educational disclaimer footer."""
    icon_svg = get_gold_icon_svg("shield", size=16)
    st.markdown(
        f'<div class="tm-disclaimer-footer">{icon_svg}<span>{html.escape(text)}</span></div>',
        unsafe_allow_html=True,
    )


def get_journal_column_config() -> dict:
    """Return consistent Streamlit column formatting for journal tables across pages."""
    return {
        "date": st.column_config.TextColumn("Date"),
        "symbol": st.column_config.TextColumn("Symbol"),
        "trade_type": st.column_config.TextColumn("Side"),
        "entry_price": st.column_config.NumberColumn("Entry", format="%.2f"),
        "exit_price": st.column_config.NumberColumn("Exit", format="%.2f"),
        "quantity": st.column_config.NumberColumn("Qty", format="%d"),
        "profit_loss": st.column_config.NumberColumn("Simulated P/L", format="%.2f"),
        "strategy": st.column_config.TextColumn("Strategy"),
        "risk_rule": st.column_config.TextColumn("Risk Rule"),
        "notes": st.column_config.TextColumn("Reflection Notes"),
    }
