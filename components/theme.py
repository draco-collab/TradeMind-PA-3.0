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
    "warm_ivory": "#F5F2EB",
    "ivory_surface": "#FAF8F3",
    "sidebar_ivory": "#F1EFE8",
}

_GOLD_ICON_PATHS = {
    "overview": (
        '<rect x="3" y="12" width="4" height="8" rx="1" fill="#E5D3A1" fill-opacity="0.35" stroke="#C6A04A" stroke-width="1.75"/>'
        '<rect x="10" y="7" width="4" height="13" rx="1" fill="#E5D3A1" fill-opacity="0.45" stroke="#C6A04A" stroke-width="1.75"/>'
        '<rect x="17" y="4" width="4" height="16" rx="1" fill="#C6A04A" fill-opacity="0.22" stroke="#C6A04A" stroke-width="1.75"/>'
    ),
    "curve": (
        '<path d="M3 17L8.5 11.5L13 14.5L21 6.5" stroke="#145A42" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M16 6.5H21V11.5" stroke="#145A42" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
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
        '<path d="M5 4.5C5 3.67 5.67 3 6.5 3H18.5C19.05 3 19.5 3.45 19.5 4V20C19.5 20.55 19.05 21 18.5 21H6.5C5.67 21 5 20.33 5 19.5V4.5Z" fill="#E5D3A1" fill-opacity="0.22" stroke="#145A42" stroke-width="1.7"/>'
        '<path d="M8.5 3V21" stroke="#C6A04A" stroke-width="1.5"/>'
        '<path d="M12 8H16.5M12 12H16.5M12 16H15" stroke="#145A42" stroke-width="1.6" stroke-linecap="round"/>'
    ),
    "record": (
        '<path d="M12 20H20" stroke="#C6A04A" stroke-width="1.75" stroke-linecap="round"/>'
        '<path d="M15.5 4.5L19.5 8.5L9.5 18.5L4.5 19.5L5.5 14.5L15.5 4.5Z" fill="#E5D3A1" fill-opacity="0.3" stroke="#145A42" stroke-width="1.7" stroke-linejoin="round"/>'
        '<path d="M13.5 6.5L17.5 10.5" stroke="#C6A04A" stroke-width="1.5"/>'
    ),
    "assistant": (
        '<path d="M12 2.75L14.3 8.7L20.25 11L14.3 13.3L12 19.25L9.7 13.3L3.75 11L9.7 8.7L12 2.75Z" fill="#E5D3A1" fill-opacity="0.35" stroke="#C6A04A" stroke-width="1.65" stroke-linejoin="round"/>'
        '<circle cx="18.5" cy="18.5" r="1.5" fill="#145A42"/>'
    ),
    "memory": (
        '<path d="M12 3L20 7.5V16.5L12 21L4 16.5V7.5L12 3Z" fill="#E5D3A1" fill-opacity="0.28" stroke="#145A42" stroke-width="1.7" stroke-linejoin="round"/>'
        '<path d="M12 8L15.5 12L12 16L8.5 12L12 8Z" fill="#C6A04A" fill-opacity="0.45" stroke="#C6A04A" stroke-width="1.35" stroke-linejoin="round"/>'
    ),
    "creed": (
        '<path d="M12 3L14.6 9.4L21 12L14.6 14.6L12 21L9.4 14.6L3 12L9.4 9.4L12 3Z" fill="#E5D3A1" fill-opacity="0.35" stroke="#C6A04A" stroke-width="1.5" stroke-linejoin="round"/>'
    ),
    "shield": (
        '<path d="M12 3L19 6V11.5C19 16 15.9 19.8 12 21C8.1 19.8 5 16 5 11.5V6L12 3Z" fill="#E5D3A1" fill-opacity="0.25" stroke="#145A42" stroke-width="1.6" stroke-linejoin="round"/>'
        '<path d="M12 8V12.5M12 15.5H12.01" stroke="#C6A04A" stroke-width="1.75" stroke-linecap="round"/>'
    ),
    "market": (
        '<path d="M7 4V20" stroke="#145A42" stroke-width="1.6" stroke-linecap="round"/>'
        '<rect x="4.75" y="8" width="4.5" height="7" rx="1" fill="#E5D3A1" fill-opacity="0.45" stroke="#145A42" stroke-width="1.5"/>'
        '<path d="M17 4V20" stroke="#C6A04A" stroke-width="1.6" stroke-linecap="round"/>'
        '<rect x="14.75" y="6.5" width="4.5" height="8.5" rx="1" fill="#C6A04A" fill-opacity="0.28" stroke="#C6A04A" stroke-width="1.5"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="6.5" fill="#E5D3A1" fill-opacity="0.25" stroke="#145A42" stroke-width="1.75"/>'
        '<path d="M16 16L20.5 20.5" stroke="#C6A04A" stroke-width="1.9" stroke-linecap="round"/>'
    ),
    "review": (
        '<rect x="5" y="4" width="14" height="17" rx="2" fill="#E5D3A1" fill-opacity="0.22" stroke="#145A42" stroke-width="1.7"/>'
        '<path d="M9 3.5H15V6.5H9V3.5Z" fill="#FFFFFF" stroke="#C6A04A" stroke-width="1.5"/>'
        '<path d="M8.5 11.5L10.8 13.8L15.5 9.2" stroke="#145A42" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M8.5 17H15.5" stroke="#C6A04A" stroke-width="1.5" stroke-linecap="round"/>'
    ),
}


def get_logo_svg(size: int = 40, variant: str = "sidebar") -> str:
    """Return a refined Ivory Royal Heritage Fintech SVG crest with subtle gold detailing."""
    shield_fill = "#145A42"
    outer_stroke = "#C6A04A" if variant == "sidebar" else "#C6A04A"
    inner_stroke = "#E5D3A1"
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 48 48" fill="none" '
        'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<rect x="2" y="2" width="44" height="44" rx="11" fill="{shield_fill}" '
        f'stroke="{outer_stroke}" stroke-width="1.6"/>'
        f'<rect x="5.5" y="5.5" width="37" height="37" rx="8" '
        f'stroke="{inner_stroke}" stroke-opacity="0.45" stroke-width="0.9"/>'
        '<path d="M12 34H36" stroke="#C6A04A" stroke-width="1.5" stroke-linecap="round"/>'
        '<path d="M14 17H34" stroke="#E5D3A1" stroke-width="1.35" stroke-linecap="round"/>'
        '<rect x="16" y="20" width="3" height="11" rx="0.8" fill="#E5D3A1"/>'
        '<rect x="22.5" y="18.5" width="3" height="12.5" rx="0.8" fill="#FFFFFF"/>'
        '<rect x="29" y="20" width="3" height="11" rx="0.8" fill="#E5D3A1"/>'
        '<path d="M24 10L33.5 14.5H14.5L24 10Z" fill="#C6A04A" fill-opacity="0.92"/>'
        "</svg>"
    )


def get_gold_icon_svg(icon_name: str, size: int = 18) -> str:
    """Return a clean architectural SVG icon styled with Royal Green & Royal Gold."""
    paths = _GOLD_ICON_PATHS.get(icon_name, _GOLD_ICON_PATHS["overview"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">{paths}</svg>'
    )


_THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Playfair+Display:wght@500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

:root {
    --tm-royal-green: #145A42;
    --tm-royal-green-deep: #0E3F2E;
    --tm-royal-green-soft: rgba(20, 90, 66, 0.08);
    --tm-royal-gold: #C6A04A;
    --tm-champagne-gold: #E5D3A1;
    --tm-spanish-red: #AA2438;
    --tm-spanish-red-deep: #801A29;
    --tm-elegant-blue: #315B91;
    --tm-elegant-blue-hover: #24456E;
    --tm-light-grey: #E9ECEF;
    --tm-pearl-white: #FFFFFF;
    --tm-warm-ivory: #F5F2EB;
    --tm-ivory-card: #FAF8F3;
    --tm-sidebar-bg: #EFECE3;
    --tm-main-text: #253044;
    --tm-muted-text: rgba(37, 48, 68, 0.68);
    --tm-border-neutral: #DCD7CA;
    --tm-border-subtle: #E6E2D8;
    --tm-font-serif: 'Playfair Display', Georgia, 'Times New Roman', serif;
    --tm-font-sans: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    --tm-font-mono: 'JetBrains Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', monospace;
}

/* Collapse style container cleanly */
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] > [data-testid="stMarkdownContainer"] > style:only-child),
[data-testid="stMarkdown"]:has(> [data-testid="stMarkdownContainer"] > style:only-child) {
    display: none !important;
    margin: 0 !important;
    padding: 0 !important;
    height: 0 !important;
}

/* Base Ivory Royal Canvas & Single Document-Level Page Scrolling */
html {
    background-color: var(--tm-warm-ivory) !important;
    color: var(--tm-main-text) !important;
    font-family: var(--tm-font-sans) !important;
    height: auto !important;
    min-height: 100% !important;
    overflow-y: auto !important;
    overflow-x: clip !important;
}

body {
    background-color: var(--tm-warm-ivory) !important;
    color: var(--tm-main-text) !important;
    font-family: var(--tm-font-sans) !important;
    height: auto !important;
    min-height: 100vh !important;
    max-height: none !important;
    overflow: visible !important;
}

#root,
#root > div,
.stApp,
[data-testid="stApp"],
[data-testid="stAppViewContainer"] {
    background-color: var(--tm-warm-ivory) !important;
    color: var(--tm-main-text) !important;
    font-family: var(--tm-font-sans) !important;
    position: relative !important;
    inset: auto !important;
    height: auto !important;
    min-height: 100vh !important;
    max-height: none !important;
    overflow: visible !important;
}

[data-testid="stAppViewContainer"] > div,
[data-testid="stMain"] {
    background-color: var(--tm-warm-ivory) !important;
    height: auto !important;
    min-height: 100vh !important;
    max-height: none !important;
    overflow: visible !important;
}

[data-testid="stMainBlockContainer"],
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"],
[data-testid="stMainBlockContainer"] [data-testid="stLayoutWrapper"],
[data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"],
[data-testid="stMainBlockContainer"] [data-testid="stColumn"],
[class*="st-key-memory_"],
[class*="st-key-decision_"],
[class*="st-key-journal_"],
[class*="st-key-chart_"] {
    height: auto !important;
    max-height: none !important;
    overflow: visible !important;
}

[class*="st-key-memory_panel_behavioural_prompts"] [data-testid="stBaseButton-secondary"] p {
    white-space: normal !important;
    line-height: 1.32 !important;
    text-align: center !important;
}

code, pre, .tm-mono {
    font-family: var(--tm-font-mono) !important;
}

[data-testid="stHeader"] {
    background-color: rgba(245, 242, 235, 0.90) !important;
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--tm-border-neutral) !important;
    position: sticky !important;
    top: 0 !important;
    z-index: 90 !important;
    pointer-events: none !important;
}

[data-testid="stHeader"] button,
[data-testid="stHeader"] a,
[data-testid="stHeader"] [data-testid="stToolbar"] {
    pointer-events: auto !important;
}

[data-testid="stMainBlockContainer"] {
    padding-top: 1.5rem !important;
    padding-bottom: 2.75rem !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
    max-width: 1320px !important;
}

@media (min-width: 769px) {
    [data-testid="stSidebar"] {
        align-self: stretch !important;
        height: auto !important;
        max-height: none !important;
        overflow: visible !important;
    }

    [data-testid="stSidebar"]:not([aria-expanded="false"]) [data-testid="stSidebarContent"] {
        position: sticky !important;
        top: 0 !important;
        height: 100vh !important;
        max-height: 100vh !important;
        overflow-y: auto !important;
    }
}

/* Sidebar: Warm Ivory Shell + Active Page in Solid Royal Green (#145A42) */
[data-testid="stSidebar"] {
    background-color: var(--tm-sidebar-bg) !important;
    border-right: 1px solid var(--tm-border-neutral) !important;
}

[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label {
    color: var(--tm-main-text);
}

[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg,
[data-testid="stExpandSidebarButton"] svg {
    fill: var(--tm-main-text);
}

[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {
    gap: 0.36rem;
}

[data-testid="stSidebar"] label[data-testid="stRadioOption"],
[data-testid="stSidebar"] label[data-baseweb="radio"] {
    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 10px !important;
    padding: 0.56rem 0.85rem !important;
    margin: 0 !important;
    cursor: pointer !important;
    transition: background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

/* Hide default circular radio glyph cleanly across Streamlit versions */
[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]),
[data-testid="stSidebar"] label[data-baseweb="radio"] > div:first-child {
    display: none !important;
}

[data-testid="stSidebar"] label[data-testid="stRadioOption"] p,
[data-testid="stSidebar"] label[data-baseweb="radio"] p {
    display: inline-flex !important;
    align-items: center !important;
    gap: 0.62rem !important;
    font-size: 0.90rem !important;
    font-weight: 500 !important;
    color: var(--tm-main-text) !important;
    margin: 0 !important;
}

[data-testid="stSidebar"] label[data-testid="stRadioOption"] p::before,
[data-testid="stSidebar"] label[data-baseweb="radio"] p::before {
    content: "";
    width: 17px;
    height: 17px;
    flex-shrink: 0;
    background-size: contain;
    background-repeat: no-repeat;
    background-position: center;
    opacity: 0.88;
}

/* Crisp SVG icons matching Stitch Sidebar items (Dashboard, Journal, Assistant, Memory, Decision Review) */
[data-testid="stSidebar"] [role="radiogroup"] > *:nth-child(1) p::before,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input[value="0"]) p::before {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23253044' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='7' height='9' rx='1.5'/%3E%3Crect x='14' y='3' width='7' height='5' rx='1.5'/%3E%3Crect x='14' y='12' width='7' height='9' rx='1.5'/%3E%3Crect x='3' y='16' width='7' height='5' rx='1.5'/%3E%3C/svg%3E");
}
[data-testid="stSidebar"] [role="radiogroup"] > *:nth-child(2) p::before,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input[value="1"]) p::before {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23253044' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 20h9'/%3E%3Cpath d='M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z'/%3E%3C/svg%3E");
}
[data-testid="stSidebar"] [role="radiogroup"] > *:nth-child(3) p::before,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input[value="2"]) p::before {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23253044' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z'/%3E%3C/svg%3E");
}
[data-testid="stSidebar"] [role="radiogroup"] > *:nth-child(4) p::before,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input[value="3"]) p::before {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23253044' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M9 18h6'/%3E%3Cpath d='M10 22h4'/%3E%3Cpath d='M15.09 14c.18-.98.65-1.74 1.41-2.5A4.65 4.65 0 0 0 18 8 6 6 0 0 0 6 8c0 1 .23 2.23 1.5 3.5A4.61 4.61 0 0 1 8.91 14'/%3E%3C/svg%3E");
}
[data-testid="stSidebar"] [role="radiogroup"] > *:nth-child(5) p::before,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input[value="4"]) p::before {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23253044' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='18' height='18' rx='2'/%3E%3Cpath d='m9 12 2 2 4-4'/%3E%3C/svg%3E");
}

[data-testid="stSidebar"] label[data-testid="stRadioOption"]:hover,
[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
    background: rgba(20, 90, 66, 0.08) !important;
    border-color: rgba(198, 160, 74, 0.42) !important;
}

/* Active Sidebar Link: Solid Royal Green (#145A42) with Gold Trim & White Text */
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"],
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input:checked),
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) {
    background-color: var(--tm-royal-green) !important;
    border: 1px solid var(--tm-royal-green-deep) !important;
    box-shadow: inset 3px 0 0 0 var(--tm-royal-gold), 0 4px 12px rgba(20, 90, 66, 0.18) !important;
}

[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] p,
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] span,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input:checked) p,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input:checked) span,
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) p,
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) span {
    color: var(--tm-pearl-white) !important;
    font-weight: 600 !important;
}

[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] p::before,
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:has(input:checked) p::before,
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) p::before {
    filter: brightness(0) invert(1);
    opacity: 1;
}

/* Sidebar Brand Lockup matching Stitch */
.tm-sidebar-brand {
    display: flex;
    align-items: center;
    gap: 0.78rem;
    padding: 0.35rem 0.15rem 0.35rem 0.15rem;
}

.tm-sidebar-logo-wrap {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    filter: drop-shadow(0 2px 5px rgba(20, 90, 66, 0.18));
}

.tm-sidebar-brand-title {
    font-family: var(--tm-font-serif);
    font-size: 1.24rem;
    font-weight: 700;
    line-height: 1.15;
    color: var(--tm-main-text) !important;
}

.tm-sidebar-version {
    font-family: var(--tm-font-sans);
    font-size: 0.67rem;
    font-weight: 700;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    color: var(--tm-royal-green) !important;
    margin-top: 0.12rem;
}

.tm-sidebar-gold-rule {
    height: 1px;
    width: 100%;
    margin: 0.85rem 0;
    background: linear-gradient(90deg, rgba(198, 160, 74, 0.75) 0%, rgba(220, 215, 202, 0.7) 100%);
}

.tm-sidebar-nav-label {
    display: flex;
    align-items: center;
    gap: 0.42rem;
    font-size: 0.67rem;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: rgba(37, 48, 68, 0.56) !important;
    margin-bottom: 0.42rem;
    padding-left: 0.25rem;
}

.tm-sidebar-nav-dot {
    width: 5px;
    height: 5px;
    transform: rotate(45deg);
    background-color: var(--tm-royal-gold);
    display: inline-block;
}

.tm-sidebar-creed {
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid var(--tm-border-neutral);
    border-left: 3px solid var(--tm-royal-green);
    border-radius: 10px;
    padding: 0.8rem 0.9rem;
}

.tm-sidebar-creed-head {
    display: flex;
    align-items: center;
    gap: 0.42rem;
    font-size: 0.66rem;
    font-weight: 700;
    letter-spacing: 0.11em;
    text-transform: uppercase;
    color: var(--tm-royal-green) !important;
    margin-bottom: 0.35rem;
}

.tm-sidebar-creed-body {
    font-size: 0.78rem;
    line-height: 1.48;
    color: var(--tm-muted-text) !important;
}

.tm-sidebar-foot {
    margin-top: 0.75rem;
    font-size: 0.69rem;
    color: rgba(37, 48, 68, 0.56) !important;
    letter-spacing: 0.02em;
    padding-left: 0.2rem;
}

/* Ivory Royal Top Page Header Banner */
.tm-hero-banner {
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-top: 3px solid var(--tm-royal-green);
    border-radius: 14px;
    padding: 1.25rem 1.55rem 1.15rem 1.55rem;
    box-shadow: 0 2px 10px rgba(37, 48, 68, 0.04);
    margin-bottom: 0.45rem;
}

.tm-hero-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 1rem;
    flex-wrap: wrap;
}

.tm-hero-brand-row {
    display: flex;
    align-items: flex-start;
    gap: 1rem;
}

.tm-hero-meta-row {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-bottom: 0.35rem;
}

.tm-hero-eyebrow {
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    color: var(--tm-royal-green);
}

.tm-hero-title {
    font-family: var(--tm-font-serif) !important;
    font-size: clamp(1.55rem, 2.5vw, 2.15rem);
    font-weight: 700;
    line-height: 1.14;
    color: var(--tm-main-text);
    margin: 0;
    letter-spacing: -0.01em;
}

.tm-hero-subtitle {
    font-size: 0.92rem;
    color: var(--tm-muted-text);
    margin-top: 0.28rem;
    line-height: 1.48;
}

.tm-hero-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.38rem;
    padding: 0.28rem 0.72rem;
    border-radius: 999px;
    border: 1px solid var(--tm-champagne-gold);
    background: rgba(229, 211, 161, 0.30);
    color: #7A5C17;
    font-size: 0.70rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
}

.tm-hero-badge-dot {
    width: 6px;
    height: 6px;
    border-radius: 999px;
    background: var(--tm-royal-gold);
}

.tm-hero-session-pill {
    display: inline-flex;
    align-items: center;
    font-size: 0.73rem;
    font-weight: 600;
    color: var(--tm-muted-text);
    font-family: var(--tm-font-mono);
}

.tm-hero-gold-line {
    height: 1px;
    margin-top: 0.95rem;
    background: linear-gradient(90deg, var(--tm-royal-gold) 0%, var(--tm-champagne-gold) 42%, rgba(220, 215, 202, 0.2) 100%);
}

/* Gold Section Dividers & Serif Section Headings */
.tm-gold-divider {
    position: relative;
    height: 1px;
    margin: 0.95rem 0 0.85rem 0;
    background: linear-gradient(
        90deg,
        rgba(220, 215, 202, 0.15) 0%,
        var(--tm-champagne-gold) 22%,
        var(--tm-royal-gold) 50%,
        var(--tm-champagne-gold) 78%,
        rgba(220, 215, 202, 0.15) 100%
    );
}

.tm-gold-divider-diamond {
    position: absolute;
    left: 50%;
    top: 50%;
    width: 7px;
    height: 7px;
    background: var(--tm-royal-gold);
    border: 1.5px solid var(--tm-warm-ivory);
    transform: translate(-50%, -50%) rotate(45deg);
}

.tm-section-header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.75rem;
    padding-bottom: 0.48rem;
    margin-bottom: 0.85rem;
    border-bottom: 1px solid var(--tm-border-neutral);
    background-image: linear-gradient(90deg, var(--tm-royal-gold) 0%, var(--tm-champagne-gold) 24%, transparent 52%);
    background-position: bottom left;
    background-size: 100% 1.5px;
    background-repeat: no-repeat;
}

.tm-section-left {
    display: flex;
    align-items: center;
    gap: 0.62rem;
}

.tm-section-icon {
    width: 29px;
    height: 29px;
    border-radius: 8px;
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-champagne-gold);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.tm-section-title {
    font-family: var(--tm-font-serif) !important;
    font-size: 1.24rem;
    font-weight: 700;
    color: var(--tm-main-text);
    letter-spacing: -0.01em;
    margin: 0;
}

.tm-section-subtitle {
    font-size: 0.80rem;
    color: var(--tm-muted-text);
}

/* KPI Cards: Serif Numerical Hierarchy on Pearl White / Gold Rim */
[class*="st-key-metric_card_"],
[class*="st-key-journal_pnl_card_"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-radius: 13px !important;
    padding: 0.95rem 1.1rem !important;
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.035) !important;
    transition: box-shadow 0.18s ease, border-color 0.18s ease;
}

[class*="st-key-metric_card_win_rate_gold"],
[class*="st-key-metric_card_total_pnl_gold"],
[class*="st-key-metric_card_memory_status_gold"],
[class*="st-key-metric_card_memory_count_gold"],
[class*="st-key-journal_pnl_card_gold"] {
    background: linear-gradient(180deg, #FFFFFF 0%, #FCF9F0 100%) !important;
    border: 1.25px solid var(--tm-royal-gold) !important;
    box-shadow: inset 0 2.5px 0 0 var(--tm-champagne-gold), 0 4px 12px rgba(198, 160, 74, 0.10) !important;
}

.tm-premium-tag {
    display: inline-flex;
    align-items: center;
    gap: 0.34rem;
    font-size: 0.65rem;
    font-weight: 700;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    color: #9A7828;
    margin-bottom: 0.14rem;
}

[data-testid="stMetric"] {
    background: transparent !important;
    padding: 0 !important;
}

[data-testid="stMetricLabel"] p {
    color: rgba(37, 48, 68, 0.66) !important;
    font-size: 0.76rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.07em !important;
}

[data-testid="stMetricValue"],
[data-testid="stMetricValue"] [data-testid="stMarkdownContainer"],
[data-testid="stMetricValue"] p {
    font-family: var(--tm-font-serif) !important;
    color: var(--tm-main-text) !important;
    font-size: clamp(1.38rem, 2.1vw, 1.85rem) !important;
    font-weight: 700 !important;
    font-variant-numeric: tabular-nums !important;
    line-height: 1.18 !important;
}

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

.tm-kpi-subcaption {
    font-size: 0.75rem;
    color: var(--tm-muted-text);
    margin-top: 0.18rem;
}

/* Reusable KPI & Card Helpers */
.tm-kpi-card {
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-radius: 13px;
    padding: 0.95rem 1.1rem;
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.035);
    min-height: 100%;
    height: auto;
}

.tm-kpi-card-gold {
    background: linear-gradient(180deg, #FFFFFF 0%, #FCF9F0 100%);
    border: 1.25px solid var(--tm-royal-gold);
    box-shadow: inset 0 2.5px 0 0 var(--tm-champagne-gold), 0 4px 12px rgba(198, 160, 74, 0.10);
}

.tm-kpi-label {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: rgba(37, 48, 68, 0.65);
    margin-bottom: 0.35rem;
}

.tm-kpi-value {
    font-family: var(--tm-font-serif);
    font-size: clamp(1.38rem, 2.1vw, 1.85rem);
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.18;
    color: var(--tm-main-text);
}

.tm-kpi-value-pos { color: var(--tm-royal-green); }
.tm-kpi-value-neg { color: var(--tm-spanish-red); }
.tm-kpi-value-gold { color: #9A7828; }

.tm-highlight-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    margin-top: 0.85rem;
    margin-bottom: 0.2rem;
}

.tm-highlight-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-radius: 999px;
    padding: 0.34rem 0.88rem;
    font-size: 0.80rem;
    color: var(--tm-main-text);
    font-variant-numeric: tabular-nums;
}

.tm-highlight-label {
    color: var(--tm-muted-text);
    font-weight: 600;
}

.tm-val-pos { color: var(--tm-royal-green); font-weight: 700; }
.tm-val-neg { color: var(--tm-spanish-red); font-weight: 700; }
.tm-val-neutral { color: var(--tm-main-text); font-weight: 700; }

/* Unified Card Containers across All Five Pages */
[class*="st-key-chart_"],
[class*="st-key-recent_journal_card"],
[class*="st-key-journal_history_card"],
[class*="st-key-journal_sync_panel"],
[class*="st-key-journal_last_memory_card"],
[class*="st-key-memory_panel_"],
[class*="st-key-memory_timeline_panel"],
[class*="st-key-assistant_ai_provider_card"],
[class*="st-key-assistant_state_ref_panel"],
[class*="st-key-decision_card_"],
[class*="st-key-decision_analysis_panel"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-top: 2px solid var(--tm-champagne-gold) !important;
    border-radius: 13px !important;
    padding: 1.15rem 1.35rem !important;
    margin-bottom: 0.8rem !important;
    box-shadow: 0 2px 10px rgba(37, 48, 68, 0.04) !important;
}

[class*="st-key-decision_card_overall_gold"] {
    background: linear-gradient(180deg, #FFFFFF 0%, #FCF9F0 100%) !important;
    border: 1.25px solid var(--tm-royal-gold) !important;
    border-top: 3px solid var(--tm-royal-gold) !important;
    box-shadow: 0 4px 14px rgba(198, 160, 74, 0.11) !important;
}

[class*="st-key-decision_card_risk"] {
    border-left: 3.5px solid var(--tm-royal-green) !important;
}

[class*="st-key-decision_card_patterns"] {
    border-left: 3.5px solid var(--tm-elegant-blue) !important;
}

[class*="st-key-decision_card_missing"] {
    border-left: 3.5px solid var(--tm-royal-gold) !important;
}

[class*="st-key-chart_market_overview_card"] {
    padding: 1.25rem 1.45rem 1.15rem 1.45rem !important;
}

[data-testid="stPlotlyChart"],
[data-testid="stPlotlyChart"] > div {
    width: 100% !important;
    max-width: 100% !important;
}

[data-testid="stForm"],
[class*="st-key-decision_plan_card"],
[class*="st-key-decision_step_card_"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-top: 2.5px solid var(--tm-royal-green) !important;
    border-radius: 13px !important;
    padding: 1.3rem 1.45rem !important;
    margin-bottom: 0.9rem !important;
    box-shadow: 0 2px 10px rgba(37, 48, 68, 0.04) !important;
}

/* Status & Evidence Badge Matrix */
.tm-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.34rem;
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    border-radius: 999px;
    padding: 0.18rem 0.62rem;
    white-space: nowrap;
}

.tm-badge-dot {
    width: 6px;
    height: 6px;
    border-radius: 999px;
    background: currentColor;
}

.tm-badge-evidence {
    color: var(--tm-royal-green);
    background: rgba(20, 90, 66, 0.09);
    border: 1px solid rgba(20, 90, 66, 0.25);
}

.tm-badge-ai {
    color: #82621A;
    background: rgba(229, 211, 161, 0.38);
    border: 1px solid var(--tm-royal-gold);
}

.tm-badge-synced {
    color: var(--tm-royal-green);
    background: rgba(20, 90, 66, 0.10);
    border: 1px solid rgba(20, 90, 66, 0.30);
}

.tm-badge-pending {
    color: #7D5D18;
    background: rgba(229, 211, 161, 0.34);
    border: 1px solid rgba(198, 160, 74, 0.65);
}

.tm-badge-error {
    color: var(--tm-pearl-white);
    background: var(--tm-spanish-red);
    border: 1px solid var(--tm-spanish-red-deep);
}

.tm-badge-info {
    color: var(--tm-elegant-blue);
    background: rgba(49, 91, 145, 0.09);
    border: 1px solid rgba(49, 91, 145, 0.26);
}

/* Calculation & Step Headers */
.tm-calc-assumptions {
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-border-neutral);
    border-left: 3px solid var(--tm-royal-gold);
    border-radius: 8px;
    padding: 0.52rem 0.85rem;
    margin-top: 0.35rem;
    font-size: 0.77rem;
    line-height: 1.45;
    color: var(--tm-muted-text);
}

.tm-step-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: var(--tm-royal-green);
    background: rgba(20, 90, 66, 0.08);
    border: 1px solid rgba(20, 90, 66, 0.22);
    border-radius: 999px;
    padding: 0.16rem 0.6rem;
    margin-bottom: 0.32rem;
}

.tm-step-title-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-bottom: 0.75rem;
    padding-bottom: 0.45rem;
    border-bottom: 1px solid var(--tm-border-subtle);
}

.tm-step-heading {
    display: inline-flex;
    align-items: center;
    gap: 0.62rem;
    font-family: var(--tm-font-serif) !important;
    font-size: 1.12rem;
    font-weight: 700;
    color: var(--tm-main-text);
    margin: 0;
}

.tm-step-heading svg {
    flex-shrink: 0;
    margin-right: 0.3rem;
}

.tm-step-hint {
    font-size: 0.78rem;
    color: var(--tm-muted-text);
}

/* Upload Boxes */
[class*="st-key-decision_upload_box_"] {
    background-color: var(--tm-ivory-card) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-top: 2px solid var(--tm-champagne-gold) !important;
    border-radius: 10px !important;
    padding: 0.9rem 1rem !important;
}

[data-testid="stFileUploaderDropzone"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1.5px dashed rgba(198, 160, 74, 0.65) !important;
    border-radius: 9px !important;
}

[data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--tm-royal-green) !important;
    background-color: rgba(20, 90, 66, 0.03) !important;
}

/* Form Controls */
[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"] > div {
    background-color: var(--tm-ivory-card) !important;
    border-color: #CEC9BA !important;
    border-radius: 8px !important;
    color: var(--tm-main-text) !important;
    min-height: 2.45rem;
}

[data-baseweb="input"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"] > div:focus-within {
    border-color: var(--tm-royal-green) !important;
    box-shadow: 0 0 0 2px rgba(20, 90, 66, 0.14) !important;
    background-color: var(--tm-pearl-white) !important;
}

/* Button Matrix (Primary = Royal Green + Gold Rim, Secondary = Pearl White + Champagne Hover, Danger = Spanish Red) */
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"] {
    background-color: var(--tm-royal-green) !important;
    border: 1px solid rgba(198, 160, 74, 0.55) !important;
    color: var(--tm-pearl-white) !important;
    font-weight: 600 !important;
    border-radius: 8px !important;
    transition: background-color 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
}

[data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    background-color: var(--tm-royal-green-deep) !important;
    border-color: var(--tm-royal-gold) !important;
    box-shadow: 0 3px 10px rgba(20, 90, 66, 0.22) !important;
}

[data-testid="stBaseButton-primary"]:active,
[data-testid="stBaseButton-primaryFormSubmit"]:active {
    background-color: #092E21 !important;
    transform: translateY(0.5px);
}

[data-testid="stBaseButton-primary"]:disabled,
[data-testid="stBaseButton-primaryFormSubmit"]:disabled {
    background-color: var(--tm-light-grey) !important;
    border-color: #CFD4DA !important;
    color: rgba(37, 48, 68, 0.45) !important;
    box-shadow: none !important;
}

[data-testid="stBaseButton-secondary"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    color: var(--tm-main-text) !important;
    font-weight: 600 !important;
    border-radius: 8px !important;
    transition: background-color 0.15s ease, border-color 0.15s ease;
}

[data-testid="stBaseButton-secondary"]:hover {
    background-color: rgba(229, 211, 161, 0.34) !important;
    border-color: var(--tm-royal-gold) !important;
    color: var(--tm-main-text) !important;
}

[data-testid="stBaseButton-secondary"]:disabled {
    background-color: var(--tm-ivory-card) !important;
    color: rgba(37, 48, 68, 0.42) !important;
    border-color: #E2DFD7 !important;
}

/* Scoped Danger / Destructive Action Buttons */
[class*="st-key-tm_btn_danger"] [data-testid="stBaseButton-secondary"],
[class*="st-key-decision_review_clear_btn"] [data-testid="stBaseButton-secondary"],
[class*="st-key-memory_centre_clear_insights"] [data-testid="stBaseButton-secondary"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid rgba(170, 36, 56, 0.42) !important;
    color: var(--tm-spanish-red) !important;
}

[class*="st-key-tm_btn_danger"] [data-testid="stBaseButton-secondary"]:hover,
[class*="st-key-decision_review_clear_btn"] [data-testid="stBaseButton-secondary"]:hover,
[class*="st-key-memory_centre_clear_insights"] [data-testid="stBaseButton-secondary"]:hover {
    background-color: var(--tm-spanish-red) !important;
    border-color: var(--tm-spanish-red-deep) !important;
    color: var(--tm-pearl-white) !important;
}

/* Segmented Controls & Mindset Pills */
[data-testid="stBaseButton-segmented_control"],
[data-testid="stButtonGroup"] button[kind="segmented_control"] {
    background-color: var(--tm-ivory-card) !important;
    border-color: var(--tm-border-neutral) !important;
    color: var(--tm-main-text) !important;
    font-weight: 600 !important;
}

[data-testid="stBaseButton-segmented_control"]:hover,
[data-testid="stButtonGroup"] button[kind="segmented_control"]:hover {
    border-color: var(--tm-royal-green) !important;
    color: var(--tm-royal-green) !important;
}

[data-testid="stBaseButton-segmented_controlActive"],
[data-testid="stButtonGroup"] button[kind="segmented_controlActive"],
[data-testid="stButtonGroup"] button[aria-checked="true"],
[data-testid="stButtonGroup"] button[aria-pressed="true"] {
    background-color: var(--tm-royal-green) !important;
    border-color: var(--tm-royal-green-deep) !important;
    color: var(--tm-pearl-white) !important;
    font-weight: 700 !important;
    box-shadow: 0 2px 6px rgba(20, 90, 66, 0.20) !important;
}

[data-testid="stBaseButton-segmented_controlActive"] *,
[data-testid="stButtonGroup"] button[aria-checked="true"] *,
[data-testid="stButtonGroup"] button[aria-pressed="true"] * {
    color: var(--tm-pearl-white) !important;
}

[data-testid="stBaseButton-pills"],
[data-testid="stButtonGroup"] button[kind="pills"] {
    background-color: var(--tm-ivory-card) !important;
    border-color: var(--tm-border-neutral) !important;
    color: var(--tm-main-text) !important;
    font-weight: 500 !important;
    border-radius: 999px !important;
}

[data-testid="stBaseButton-pills"]:hover,
[data-testid="stButtonGroup"] button[kind="pills"]:hover {
    border-color: var(--tm-royal-gold) !important;
    color: var(--tm-royal-green) !important;
}

[data-testid="stBaseButton-pillsActive"],
[data-testid="stButtonGroup"] button[kind="pillsActive"] {
    background-color: var(--tm-royal-green) !important;
    border-color: var(--tm-royal-green) !important;
    color: var(--tm-pearl-white) !important;
    font-weight: 600 !important;
    border-radius: 999px !important;
    box-shadow: 0 2px 6px rgba(20, 90, 66, 0.18) !important;
}

[data-testid="stBaseButton-pillsActive"] * {
    color: var(--tm-pearl-white) !important;
}

/* Market Overview Banner & Telemetry Strip */
.tm-market-disclaimer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.65rem;
    background: linear-gradient(90deg, rgba(229, 211, 161, 0.28) 0%, rgba(255, 255, 255, 0.96) 100%);
    border: 1px solid var(--tm-champagne-gold);
    border-left: 3.5px solid var(--tm-royal-gold);
    border-radius: 9px;
    padding: 0.60rem 0.95rem;
    margin-bottom: 1rem;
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
    font-size: 0.78rem;
    color: var(--tm-muted-text);
}

.tm-market-stats-row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(128px, 1fr));
    gap: 0.72rem;
    margin: 0.9rem 0 1.15rem 0;
}

.tm-calc-grid-2x2 {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.65rem;
    margin: 0.75rem 0 0.75rem 0;
}

.tm-decision-summary-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.65rem;
    margin: 0.65rem 0 0.9rem 0;
}

.tm-calc-card {
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-border-neutral);
    border-radius: 10px;
    padding: 0.68rem 0.9rem;
    font-variant-numeric: tabular-nums;
}

.tm-calc-card-gold {
    background: linear-gradient(180deg, #FFFFFF 0%, #FCF9F0 100%);
    border: 1.2px solid var(--tm-royal-gold);
}

.tm-market-stat-chip {
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-border-neutral);
    border-radius: 9px;
    padding: 0.54rem 0.85rem;
    font-size: 0.82rem;
    font-variant-numeric: tabular-nums;
}

.tm-market-stat-chip-gold {
    background: linear-gradient(180deg, #FFFFFF 0%, #FCF9F0 100%);
    border: 1px solid var(--tm-royal-gold);
}

.tm-market-stat-label {
    font-size: 0.67rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: rgba(37, 48, 68, 0.62);
    display: block;
    margin-bottom: 0.14rem;
}

.tm-market-stat-val {
    font-weight: 700;
    color: var(--tm-main-text);
}

/* Alerts & Notifications */
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
    background-color: rgba(170, 36, 56, 0.07) !important;
    border: 1px solid rgba(170, 36, 56, 0.28) !important;
    border-left: 4px solid var(--tm-spanish-red) !important;
    color: var(--tm-spanish-red) !important;
    border-radius: 10px !important;
}

[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) * {
    color: var(--tm-spanish-red) !important;
}

[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
    background-color: rgba(20, 90, 66, 0.07) !important;
    border: 1px solid rgba(20, 90, 66, 0.28) !important;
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
    background-color: rgba(229, 211, 161, 0.28) !important;
    border: 1px solid var(--tm-royal-gold) !important;
    border-left: 4px solid var(--tm-royal-gold) !important;
    color: var(--tm-main-text) !important;
    border-radius: 10px !important;
}

.tm-notice-box {
    border-radius: 10px;
    padding: 0.68rem 0.9rem;
    font-size: 0.83rem;
    line-height: 1.48;
    margin-bottom: 0.6rem;
}

.tm-notice-success {
    background: rgba(20, 90, 66, 0.08);
    border: 1px solid rgba(20, 90, 66, 0.28);
    border-left: 4px solid var(--tm-royal-green);
    color: var(--tm-royal-green);
}

.tm-notice-error {
    background: rgba(170, 36, 56, 0.07);
    border: 1px solid rgba(170, 36, 56, 0.28);
    border-left: 4px solid var(--tm-spanish-red);
    color: var(--tm-spanish-red);
}

.tm-notice-warning {
    background: rgba(229, 211, 161, 0.30);
    border: 1px solid var(--tm-royal-gold);
    border-left: 4px solid var(--tm-royal-gold);
    color: var(--tm-main-text);
}

.tm-notice-info {
    background: rgba(49, 91, 145, 0.07);
    border: 1px solid rgba(49, 91, 145, 0.24);
    border-left: 4px solid var(--tm-elegant-blue);
    color: var(--tm-main-text);
}

/* Guidance & Assistant Chat */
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
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.035);
}

.tm-guidance-text {
    font-size: 0.89rem;
    color: var(--tm-main-text);
    line-height: 1.5;
}

[data-testid="stChatMessage"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-radius: 13px !important;
    padding: 0.95rem 1.15rem !important;
    margin-bottom: 0.65rem !important;
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.035) !important;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {
    border: 1px solid var(--tm-champagne-gold) !important;
    border-left: 3.5px solid var(--tm-royal-gold) !important;
    background: linear-gradient(180deg, #FFFFFF 0%, #FCF9F0 100%) !important;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    background: #145A42 !important;
    border: 1px solid var(--tm-royal-green-deep) !important;
    color: var(--tm-pearl-white) !important;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) p,
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) span {
    color: var(--tm-pearl-white) !important;
}

[data-testid="stExpander"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-radius: 10px !important;
    overflow: visible !important;
}

[data-testid="stExpander"] summary {
    background-color: var(--tm-ivory-card) !important;
    color: var(--tm-main-text) !important;
    font-weight: 600 !important;
}

[data-testid="stExpanderDetails"] {
    background-color: var(--tm-pearl-white) !important;
}

/* Evidence Cards, Memory Insight Cards, Workflow & Timeline */
.tm-memory-highlight-banner {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--tm-royal-green);
    margin: 0.15rem 0 0.55rem 0;
}

.tm-memory-insight-card {
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-champagne-gold);
    border-left: 3.5px solid var(--tm-royal-gold);
    border-radius: 10px;
    padding: 0.72rem 0.95rem;
    margin-bottom: 0.55rem;
}

.tm-memory-insight-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-bottom: 0.3rem;
}

.tm-memory-insight-label {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #82621A;
}

.tm-memory-type-pill {
    font-size: 0.65rem;
    font-weight: 700;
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
    line-height: 1.52;
    color: var(--tm-main-text);
}

.tm-memory-status-strip {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.65rem;
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-left: 4px solid var(--tm-royal-green);
    border-radius: 10px;
    padding: 0.62rem 0.95rem;
    margin: 0.65rem 0 0.25rem 0;
}

.tm-memory-status-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.42rem;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    padding: 0.20rem 0.62rem;
    border-radius: 999px;
}

.tm-memory-status-ok {
    color: var(--tm-royal-green);
    background: rgba(20, 90, 66, 0.09);
    border: 1px solid rgba(20, 90, 66, 0.28);
}

.tm-memory-status-err {
    color: var(--tm-spanish-red);
    background: rgba(170, 36, 56, 0.09);
    border: 1px solid rgba(170, 36, 56, 0.28);
}

.tm-memory-status-dot {
    width: 7px;
    height: 7px;
    border-radius: 999px;
    background: currentColor;
}

.tm-memory-bank-meta {
    font-size: 0.79rem;
    color: var(--tm-muted-text);
}

.tm-role-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.5rem;
    padding-bottom: 0.52rem;
    margin-bottom: 0.65rem;
    border-bottom: 1px solid var(--tm-border-subtle);
}

.tm-role-badge-ai {
    display: inline-flex;
    align-items: center;
    gap: 0.36rem;
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #82621A;
    background: rgba(229, 211, 161, 0.36);
    border: 1px solid var(--tm-royal-gold);
    border-radius: 999px;
    padding: 0.20rem 0.65rem;
}

.tm-role-badge-evidence {
    display: inline-flex;
    align-items: center;
    gap: 0.36rem;
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--tm-royal-green);
    background: rgba(20, 90, 66, 0.09);
    border: 1px solid rgba(20, 90, 66, 0.25);
    border-radius: 999px;
    padding: 0.20rem 0.65rem;
}

.tm-role-badge-missing {
    display: inline-flex;
    align-items: center;
    gap: 0.36rem;
    font-size: 0.69rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #7D5D18;
    background: rgba(229, 211, 161, 0.30);
    border: 1px solid var(--tm-royal-gold);
    border-radius: 999px;
    padding: 0.20rem 0.65rem;
}

.tm-role-caption {
    font-size: 0.76rem;
    color: var(--tm-muted-text);
}

[class*="st-key-memory_unified_insight_card_"] {
    background-color: var(--tm-pearl-white) !important;
    border: 1px solid var(--tm-border-neutral) !important;
    border-top: 2.5px solid var(--tm-royal-gold) !important;
    border-radius: 13px !important;
    padding: 1.2rem 1.35rem !important;
    margin-bottom: 0.9rem !important;
    box-shadow: 0 2px 10px rgba(37, 48, 68, 0.04) !important;
}

.tm-insight-card-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.6rem;
    margin-bottom: 0.65rem;
}

.tm-insight-title-group {
    display: flex;
    align-items: center;
    gap: 0.55rem;
}

.tm-insight-title {
    font-family: var(--tm-font-serif) !important;
    font-size: 1.18rem;
    font-weight: 700;
    color: var(--tm-main-text);
    margin: 0;
}

.tm-insight-prompt-sub {
    font-size: 0.79rem;
    color: var(--tm-muted-text);
    margin: 0 0 0.75rem 0;
}

.tm-ai-interpretation-label {
    font-size: 0.71rem;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: var(--tm-elegant-blue);
    margin-bottom: 0.35rem;
}

[class*="st-key-memory_ai_band_"] {
    background: #F6F8FB !important;
    border: 1px solid #DBE3EE !important;
    border-left: 3.5px solid var(--tm-elegant-blue) !important;
    border-radius: 10px !important;
    padding: 0.9rem 1.1rem !important;
}

.tm-card-gold-divider {
    height: 1px;
    margin: 0.9rem 0;
    background: linear-gradient(90deg, var(--tm-royal-gold) 0%, var(--tm-champagne-gold) 45%, var(--tm-border-subtle) 100%);
}

.tm-evidence-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.45rem;
    margin-bottom: 0.6rem;
}

.tm-evidence-item {
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-champagne-gold);
    border-left: 3px solid var(--tm-royal-green);
    border-radius: 9px;
    padding: 0.72rem 0.92rem;
    margin-bottom: 0.48rem;
}

.tm-evidence-item:last-child {
    margin-bottom: 0;
}

.tm-evidence-empty {
    background: var(--tm-ivory-card);
    border: 1px dashed var(--tm-border-neutral);
    border-left: 3px solid var(--tm-border-neutral);
    border-radius: 9px;
    padding: 0.78rem 0.95rem;
    font-size: 0.85rem;
    color: var(--tm-muted-text);
}

.tm-recorded-facts-box {
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-border-neutral);
    border-left: 3px solid var(--tm-royal-green);
    border-radius: 9px;
    padding: 0.65rem 0.9rem;
    margin-bottom: 0.65rem;
    font-size: 0.84rem;
    line-height: 1.5;
    color: var(--tm-main-text);
}

.tm-decision-section-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.5rem;
    padding-bottom: 0.5rem;
    margin-bottom: 0.65rem;
    border-bottom: 1px solid var(--tm-border-subtle);
}

.tm-decision-section-title {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    font-family: var(--tm-font-serif) !important;
    font-size: 1.06rem;
    font-weight: 700;
    color: var(--tm-main-text);
    margin: 0;
}

/* Process Cards, Sync Panels & Timeline Items */
.tm-process-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.85rem;
    margin: 0.45rem 0 0.95rem 0;
}

.tm-process-card {
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-radius: 12px;
    padding: 0.95rem 1.05rem;
    box-shadow: 0 2px 8px rgba(37, 48, 68, 0.03);
}

.tm-process-card-retain { border-top: 3px solid var(--tm-royal-green); }
.tm-process-card-recall { border-top: 3px solid var(--tm-elegant-blue); }
.tm-process-card-reflect { border-top: 3px solid var(--tm-royal-gold); }

.tm-process-title {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    font-family: var(--tm-font-serif);
    font-size: 0.98rem;
    font-weight: 700;
    color: var(--tm-main-text);
    margin-bottom: 0.35rem;
}

.tm-process-desc {
    font-size: 0.80rem;
    line-height: 1.48;
    color: var(--tm-muted-text);
}

.tm-sync-card {
    background: var(--tm-ivory-card);
    border: 1px solid var(--tm-border-neutral);
    border-radius: 10px;
    padding: 0.82rem 0.95rem;
    margin-bottom: 0.65rem;
}

.tm-sync-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.25rem;
}

.tm-sync-title {
    font-weight: 700;
    font-size: 0.88rem;
    color: var(--tm-main-text);
}

.tm-sync-meta {
    font-size: 0.78rem;
    color: var(--tm-muted-text);
    line-height: 1.45;
}

.tm-timeline-item {
    position: relative;
    padding: 0.62rem 0.78rem 0.62rem 1.1rem;
    border-left: 2px solid var(--tm-champagne-gold);
    margin-bottom: 0.55rem;
    background: var(--tm-ivory-card);
    border-radius: 0 9px 9px 0;
}

.tm-timeline-dot {
    position: absolute;
    left: -5px;
    top: 0.9rem;
    width: 8px;
    height: 8px;
    border-radius: 999px;
    background: var(--tm-royal-green);
    border: 1.5px solid var(--tm-warm-ivory);
}

.tm-timeline-meta {
    font-family: var(--tm-font-mono);
    font-size: 0.70rem;
    color: var(--tm-royal-green);
    margin-bottom: 0.18rem;
}

.tm-timeline-title {
    font-size: 0.82rem;
    font-weight: 700;
    color: var(--tm-main-text);
    margin-bottom: 0.15rem;
}

.tm-timeline-summary {
    font-size: 0.78rem;
    color: var(--tm-muted-text);
    line-height: 1.45;
}

/* Institutional Disclaimer Footer */
.tm-disclaimer-footer {
    display: flex;
    align-items: center;
    gap: 0.65rem;
    background: var(--tm-pearl-white);
    border: 1px solid var(--tm-border-neutral);
    border-left: 3.5px solid var(--tm-royal-gold);
    border-radius: 10px;
    padding: 0.75rem 1rem;
    font-size: 0.80rem;
    color: var(--tm-muted-text);
    margin-top: 0.45rem;
}

[data-testid="stButtonGroup"] > div {
    flex-wrap: wrap !important;
    gap: 0.25rem !important;
}

[data-testid="stPlotlyChart"],
.js-plotly-plot,
.plot-container {
    max-width: 100% !important;
    overflow-x: clip !important;
    overflow-y: visible !important;
}

/* Responsive Breakpoints (1120px, 960px, 640px preserved) */
@media (max-width: 1120px) {
    [data-testid="stMainBlockContainer"] {
        padding-top: 1.25rem !important;
        padding-left: 1.25rem !important;
        padding-right: 1.25rem !important;
    }

    [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        gap: 0.75rem !important;
    }

    [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        min-width: min(230px, 100%) !important;
        flex: 1 1 230px !important;
    }

    [class*="st-key-chart_dash_hero_banner"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    [class*="st-key-chart_market_overview_card"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        min-width: 100% !important;
        flex: 1 1 100% !important;
    }

    .tm-process-grid {
        grid-template-columns: 1fr;
    }

    .tm-decision-summary-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    [class*="st-key-metric_card_"],
    [class*="st-key-journal_pnl_card_"] {
        padding: 0.8rem 0.9rem !important;
    }

    [data-testid="stMetricLabel"] p {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: unset !important;
        line-height: 1.25 !important;
    }

    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] [data-testid="stMarkdownContainer"],
    [data-testid="stMetricValue"] p {
        font-size: clamp(1.18rem, 2.2vw, 1.55rem) !important;
        white-space: nowrap !important;
        overflow: visible !important;
        text-overflow: unset !important;
    }
}

@media (max-width: 960px) {
    [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        gap: 0.75rem !important;
    }

    [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        min-width: min(220px, 100%) !important;
        flex: 1 1 220px !important;
    }

    [class*="st-key-chart_market_overview_card"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        min-width: 100% !important;
        flex: 1 1 100% !important;
    }

    .tm-hero-banner {
        padding: 1rem 1.05rem 0.95rem 1rem;
    }

    .tm-hero-title {
        font-size: 1.55rem;
        line-height: 1.18;
    }
}

@media (max-width: 640px) {
    [data-testid="stMainBlockContainer"] {
        padding-top: 1rem !important;
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
    }

    [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        min-width: 100% !important;
    }

    .tm-calc-grid-2x2,
    .tm-decision-summary-grid {
        grid-template-columns: 1fr;
    }
}
</style>
"""


def apply_royal_heritage_theme() -> None:
    """Inject the Ivory Royal Heritage Fintech stylesheet for consistent cross-page rendering."""
    st.markdown(_THEME_CSS, unsafe_allow_html=True)


def render_sidebar_branding() -> None:
    """Render the clean Ivory Royal TradeMind PA 3.0 emblem in the sidebar."""
    logo_svg = get_logo_svg(size=38, variant="sidebar")
    st.sidebar.markdown(
        f"""
        <div class="tm-sidebar-brand">
            <div class="tm-sidebar-logo-wrap">{logo_svg}</div>
            <div>
                <div class="tm-sidebar-brand-title">TradeMind PA</div>
                <div class="tm-sidebar-version">Version 3.0</div>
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
    """Render the subtle Ivory Royal Trading Creed and footer note in the sidebar."""
    creed_icon = get_gold_icon_svg("creed", size=14)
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
            Educational Simulation &bull; Hindsight &amp; Gemini
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(
    title: str,
    subtitle: str,
    badge_label: str,
    *,
    session_info: str | None = None,
    eyebrow: str = "TradeMind PA 3.0 • Ivory Royal Edition",
) -> None:
    """Render a consistent Ivory Royal header with serif hierarchy and restrained gold rules."""
    logo_svg = get_logo_svg(size=38, variant="header")
    safe_title = html.escape(title)
    safe_subtitle = html.escape(subtitle)
    safe_badge = html.escape(badge_label)
    safe_eyebrow = html.escape(eyebrow)
    session_html = (
        f'<span class="tm-hero-session-pill">{html.escape(session_info)}</span>'
        if session_info
        else ""
    )
    html_block = (
        '<div class="tm-hero-banner">'
        '<div class="tm-hero-top">'
        '<div class="tm-hero-brand-row">'
        f"<div>{logo_svg}</div>"
        "<div>"
        '<div class="tm-hero-meta-row">'
        '<span class="tm-hero-badge">'
        '<span class="tm-hero-badge-dot"></span>'
        f"<span>{safe_badge}</span>"
        "</span>"
        f"{session_html}"
        "</div>"
        f'<h1 class="tm-hero-title">{safe_title}</h1>'
        f'<div class="tm-hero-subtitle">{safe_subtitle}</div>'
        "</div>"
        "</div>"
        f'<div class="tm-hero-eyebrow">{safe_eyebrow}</div>'
        "</div>"
        '<div class="tm-hero-gold-line"></div>'
        "</div>"
    )
    st.markdown(html_block, unsafe_allow_html=True)


def render_gold_divider() -> None:
    """Render a restrained gold gradient divider with centered diamond ornament."""
    st.markdown(
        '<div class="tm-gold-divider"><span class="tm-gold-divider-diamond"></span></div>',
        unsafe_allow_html=True,
    )


def render_section_header(title: str, icon_name: str, subtitle: str | None = None) -> None:
    """Render a serif section heading paired with an architectural icon and hairline gold accent."""
    icon_svg = get_gold_icon_svg(icon_name, size=17)
    safe_title = html.escape(title)
    subtitle_html = (
        f'<span class="tm-section-subtitle">{html.escape(subtitle)}</span>'
        if subtitle
        else ""
    )
    html_block = (
        '<div class="tm-section-header">'
        '<div class="tm-section-left">'
        f'<span class="tm-section-icon">{icon_svg}</span>'
        f'<h2 class="tm-section-title">{safe_title}</h2>'
        "</div>"
        f"{subtitle_html}"
        "</div>"
    )
    st.markdown(html_block, unsafe_allow_html=True)


def render_premium_card_tag(label: str) -> None:
    """Render a subtle gold micro-tag inside selected premium metric cards."""
    icon_svg = get_gold_icon_svg("assistant", size=12)
    st.markdown(
        f'<div class="tm-premium-tag">{icon_svg}<span>{html.escape(label)}</span></div>',
        unsafe_allow_html=True,
    )


def build_status_badge_html(label: str, variant: str = "evidence", *, with_dot: bool = True) -> str:
    """Build reusable badge HTML matching the Ivory Royal Component & State Matrix."""
    allowed = {"evidence", "ai", "synced", "pending", "error", "info"}
    tone = variant if variant in allowed else "evidence"
    dot_html = '<span class="tm-badge-dot"></span>' if with_dot else ""
    return (
        f'<span class="tm-badge tm-badge-{tone}">'
        f"{dot_html}<span>{html.escape(label)}</span></span>"
    )


def render_status_badge(label: str, variant: str = "evidence", *, with_dot: bool = True) -> None:
    """Render a reusable Component & State Matrix status/evidence pill."""
    st.markdown(build_status_badge_html(label, variant, with_dot=with_dot), unsafe_allow_html=True)


def render_kpi_card(
    label: str,
    value: str,
    *,
    subtitle: str | None = None,
    tone: str = "neutral",
    gold_accent: bool = False,
) -> None:
    """Render an Ivory Royal HTML KPI card with serif financial numerical hierarchy."""
    card_cls = "tm-kpi-card tm-kpi-card-gold" if gold_accent else "tm-kpi-card"
    tone_cls = (
        "tm-kpi-value-pos"
        if tone == "pos"
        else ("tm-kpi-value-neg" if tone == "neg" else ("tm-kpi-value-gold" if tone == "gold" else ""))
    )
    sub_html = f'<div class="tm-kpi-subcaption">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f'<div class="{card_cls}">'
        f'<div class="tm-kpi-label">{html.escape(label)}</div>'
        f'<div class="tm-kpi-value {tone_cls}">{html.escape(value)}</div>'
        f"{sub_html}</div>",
        unsafe_allow_html=True,
    )


def build_evidence_card_html(
    *,
    title: str,
    summary_text: str,
    document_id: str | None = None,
    timestamp: str | None = None,
    symbol: str | None = None,
    tags: list[str] | None = None,
    memory_type: str = "memory",
) -> str:
    """Build reusable provenance-grounded evidence card HTML with monospace identifiers."""
    icon_svg = get_gold_icon_svg("memory", size=14)
    chips: list[str] = []
    if document_id:
        chips.append(
            f'<span class="tm-badge tm-badge-info tm-mono" style="text-transform:none;">'
            f'Doc ID: {html.escape(document_id)}</span>'
        )
    if timestamp:
        chips.append(
            f'<span class="tm-badge tm-mono" style="color:rgba(37,48,68,0.78);'
            f'background:#F5F2EB;border:1px solid #DCD7CA;text-transform:none;">'
            f'{html.escape(str(timestamp)[:19])}</span>'
        )
    if symbol:
        chips.append(build_status_badge_html(symbol, "evidence", with_dot=False))
    for tag in (tags or [])[:4]:
        if str(tag).strip():
            chips.append(
                f'<span class="tm-badge tm-badge-ai" style="text-transform:none;">'
                f'#{html.escape(str(tag).strip())}</span>'
            )
    chips_html = (
        '<div style="display:flex;flex-wrap:wrap;gap:0.34rem;margin:0.35rem 0 0.42rem 0;">'
        + "".join(chips)
        + "</div>"
        if chips
        else ""
    )
    safe_text = html.escape(summary_text).replace("\n", "<br/>")
    return (
        f'<div class="tm-memory-insight-card">'
        f'<div class="tm-memory-insight-meta">'
        f'<span class="tm-memory-insight-label">{icon_svg}<span>{html.escape(title)}</span></span>'
        f'<span class="tm-memory-type-pill">{html.escape(str(memory_type).replace("_", " "))}</span>'
        f"</div>"
        f"{chips_html}"
        f'<div class="tm-memory-insight-text">{safe_text}</div>'
        f"</div>"
    )


def render_notification_banner(message: str, variant: str = "info") -> None:
    """Render a consistent notification box for success, warning, error, or info states."""
    allowed = {"success", "warning", "error", "info"}
    tone = variant if variant in allowed else "info"
    st.markdown(
        f'<div class="tm-notice-box tm-notice-{tone}">{html.escape(message)}</div>',
        unsafe_allow_html=True,
    )


def render_memory_insight_card(index: int, text: str, memory_type: str = "memory") -> None:
    """Render an AI memory insight card highlighted with Royal Gold and Champagne Gold."""
    html_card = build_evidence_card_html(
        title=f"Memory Insight #{index}",
        summary_text=text,
        memory_type=memory_type,
    )
    st.markdown(html_card, unsafe_allow_html=True)


def render_disclaimer_footer(text: str) -> None:
    """Render a subtle institutional educational disclaimer footer."""
    icon_svg = get_gold_icon_svg("shield", size=16)
    st.markdown(
        f'<div class="tm-disclaimer-footer">{icon_svg}<span>{html.escape(text)}</span></div>',
        unsafe_allow_html=True,
    )


def render_ollama_status_strip(status_info: dict) -> None:
    """Render an Ivory Royal connection-status bar for local Ollama readiness."""
    if status_info.get("ready"):
        pill_cls = "tm-memory-status-pill tm-memory-status-ok"
    elif status_info.get("connected"):
        pill_cls = "tm-role-badge-missing"
    else:
        pill_cls = "tm-memory-status-pill tm-memory-status-err"

    st.markdown(
        f'<div class="tm-memory-status-strip">'
        f'<span class="{pill_cls}"><span class="tm-memory-status-dot"></span>'
        f'<span>Ollama: {html.escape(status_info.get("status_label", "Unknown"))}</span></span>'
        f'<span class="tm-memory-bank-meta">{html.escape(status_info.get("detail", ""))}</span>'
        f"</div>",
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
        "quantity": st.column_config.NumberColumn("Qty", format="plain"),
        "profit_loss": st.column_config.NumberColumn("Simulated P/L", format="%.2f"),
        "strategy": st.column_config.TextColumn("Strategy"),
        "risk_rule": st.column_config.TextColumn("Risk Rule"),
        "notes": st.column_config.TextColumn("Reflection Notes"),
    }
