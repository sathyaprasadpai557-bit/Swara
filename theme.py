"""Shared design system, Veena branding, icons, and responsive CSS for SwaraSadhana.

Combines three core design concepts:
- Nada Studio: Precision vocal recording and acoustic analysis workspace
- Raga Journey: Guided Carnatic learning paths and milestone tracking
- Swara Practice: Vocal controls alongside live pitch contour and accuracy analysis
"""

import base64
import html
from pathlib import Path
import streamlit as st

ASSETS_DIR = Path(__file__).parent / "assets"
EMBLEM_SVG_PATH = ASSETS_DIR / "swarasadhana_emblem.svg"

PALETTE = {
    "bg_primary": "#100B20",       # Deep midnight purple
    "bg_secondary": "#19132D",     # Dark indigo
    "card": "#241A3B",             # Rich purple card
    "card_hover": "#2D2148",       # Elevated card surface
    "border": "#3E2F5E",           # Subtle purple-indigo border
    "border_gold": "rgba(233, 180, 76, 0.36)",
    "gold": "#E9B44C",             # Antique gold
    "violet": "#A66CFF",           # Secondary accent violet
    "amber": "#FFB547",            # Warm amber highlight
    "ivory": "#F7F1E8",            # Warm ivory main text
    "lavender": "#B8AECF",         # Muted lavender secondary text
    "cyan": "#20D9F2",             # Pitch curve accent
    "green": "#4ADE80",            # Positive accuracy accent
    "red": "#F87171",              # Deviation / error accent
}


@st.cache_data
def get_veena_logo_b64() -> str:
    """Load the independent Veena-inspired SVG emblem as a base64 string."""
    if EMBLEM_SVG_PATH.is_file():
        return base64.b64encode(EMBLEM_SVG_PATH.read_bytes()).decode("utf-8")
    fallback = (
        b'<svg width="100" height="100" viewBox="0 0 100 100" fill="none" '
        b'xmlns="http://www.w3.org/2000/svg">'
        b'<circle cx="50" cy="50" r="45" fill="#19132D" stroke="#E9B44C" stroke-width="3"/>'
        b'<circle cx="50" cy="64" r="14" fill="#241A3B" stroke="#E9B44C" stroke-width="2"/>'
        b'<line x1="50" y1="18" x2="50" y2="76" stroke="#FFB547" stroke-width="2.5"/></svg>'
    )
    return base64.b64encode(fallback).decode("utf-8")


ICONS = {
    "dashboard": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>',
    "practice": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/><line x1="8" y1="22" x2="16" y2="22"/></svg>',
    "analysis": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v18h18"/><path d="M7 15l4-5 4 3 5-7"/></svg>',
    "journey": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/></svg>',
    "lessons": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>',
    "progress": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
    "resources": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>',
    "history": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
    "profile": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    "coach": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8h6.1l-4.9 3.6 1.9 5.8-5-3.6-5 3.6 1.9-5.8-4.9-3.6h6.1z"/></svg>',
}


GLOBAL_STUDIO_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,600;0,700;1,500&family=Playfair+Display:ital,wght@0,600;0,700;0,800;1,500&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
    --ss-bg-primary: #100B20;
    --ss-bg-secondary: #19132D;
    --ss-card: #241A3B;
    --ss-border: #3E2F5E;
    --ss-gold: #E9B44C;
    --ss-violet: #A66CFF;
    --ss-amber: #FFB547;
    --ss-ivory: #F7F1E8;
    --ss-lavender: #B8AECF;
    --ss-cyan: #20D9F2;
    --ss-green: #4ADE80;
}

/* Base Canvas */
html, body, [data-testid="stAppViewContainer"], .stApp {
    background: radial-gradient(circle at 18% 12%, rgba(166, 108, 255, 0.14) 0%, rgba(16, 11, 32, 0) 48%),
                radial-gradient(circle at 85% 88%, rgba(233, 180, 76, 0.08) 0%, rgba(16, 11, 32, 0) 44%),
                #100B20 !important;
    background-color: #100B20 !important;
    color: #F7F1E8 !important;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
}

[data-testid="stHeader"] {
    background: transparent !important;
}

[data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"] {
    max-width: 1240px !important;
    padding-top: 1.4rem !important;
    padding-bottom: 4.5rem !important;
    padding-left: 1.8rem !important;
    padding-right: 1.8rem !important;
}

/* Headings & Text Hierarchy */
h1, h2, h3, h4, h5, h6 {
    font-family: 'Playfair Display', Georgia, serif !important;
    color: #F7F1E8 !important;
    font-weight: 700 !important;
    letter-spacing: -0.01em !important;
}

p, li, span, div {
    color: inherit;
}

/* Sidebar Styling (#19132D) */
[data-testid="stSidebar"] {
    background: #19132D !important;
    background-color: #19132D !important;
    border-right: 1px solid #3E2F5E !important;
}
[data-testid="stSidebar"] > div:first-child {
    background: #19132D !important;
    padding-top: 1rem !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] button {
    justify-content: flex-start !important;
    text-align: left !important;
    border-radius: 11px !important;
    padding: 0.55rem 0.9rem !important;
    font-size: 0.90rem !important;
    margin-bottom: 2px !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] button p {
    text-align: left !important;
}

/* Inputs, Selectboxes, TextAreas */
[data-testid="stSelectbox"] label,
[data-testid="stTextInput"] label,
[data-testid="stCheckbox"] label,
[data-testid="stRadio"] > label,
[data-testid="stSelectbox"] label p,
[data-testid="stTextInput"] label p {
    color: #F7F1E8 !important;
    font-size: 0.85rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.02em !important;
}

[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
    background: #19132D !important;
    border: 1px solid #3E2F5E !important;
    border-radius: 10px !important;
    color: #F7F1E8 !important;
}
[data-testid="stSelectbox"] div[data-baseweb="select"] svg {
    fill: #E9B44C !important;
}

[data-testid="stTextInputRootElement"],
div[data-baseweb="input"],
div[data-baseweb="base-input"] {
    background: #19132D !important;
    border: 1px solid #3E2F5E !important;
    border-radius: 10px !important;
}
[data-testid="stTextInputField"],
div[data-testid="stTextInput"] input {
    background: #19132D !important;
    color: #F7F1E8 !important;
    border: none !important;
}
[data-testid="stTextInputField"]::placeholder,
div[data-testid="stTextInput"] input::placeholder {
    color: #B8AECF !important;
    opacity: 0.85 !important;
}
[data-testid="stTextInputRootElement"]:focus-within,
div[data-baseweb="input"]:focus-within {
    border-color: #E9B44C !important;
    box-shadow: 0 0 0 2px rgba(233, 180, 76, 0.22) !important;
}

/* Buttons */
button[data-testid="stBaseButton-primary"],
div[data-testid="stFormSubmitButton"] > button {
    background: linear-gradient(135deg, #FFB547 0%, #E9B44C 55%, #C9912B 100%) !important;
    color: #100B20 !important;
    font-weight: 700 !important;
    border: 1px solid rgba(255, 224, 153, 0.45) !important;
    border-radius: 11px !important;
    box-shadow: 0 4px 14px rgba(233, 180, 76, 0.24) !important;
    transition: transform 0.18s ease, box-shadow 0.18s ease, filter 0.18s ease !important;
}
button[data-testid="stBaseButton-primary"] p,
div[data-testid="stFormSubmitButton"] > button p {
    color: #100B20 !important;
    font-weight: 700 !important;
}
button[data-testid="stBaseButton-primary"]:hover,
div[data-testid="stFormSubmitButton"] > button:hover {
    transform: translateY(-1px) !important;
    filter: brightness(1.05) !important;
    box-shadow: 0 6px 20px rgba(233, 180, 76, 0.36) !important;
}

button[data-testid="stBaseButton-secondary"] {
    background: #241A3B !important;
    color: #F7F1E8 !important;
    border: 1px solid #3E2F5E !important;
    border-radius: 11px !important;
    font-weight: 600 !important;
    transition: border-color 0.18s ease, background 0.18s ease, color 0.18s ease !important;
}
button[data-testid="stBaseButton-secondary"] p {
    color: #F7F1E8 !important;
    font-weight: 600 !important;
}
button[data-testid="stBaseButton-secondary"]:hover {
    background: #2D2148 !important;
    border-color: #E9B44C !important;
    color: #FFB547 !important;
}
button[data-testid="stBaseButton-secondary"]:hover p {
    color: #FFB547 !important;
}

/* Studio Cards & Metrics */
.ss-card {
    background: #241A3B;
    border: 1px solid #3E2F5E;
    border-radius: 16px;
    padding: 20px 22px;
    box-shadow: 0 10px 26px rgba(6, 4, 16, 0.42);
}
.ss-card-indigo {
    background: #19132D;
    border: 1px solid #3E2F5E;
    border-radius: 16px;
    padding: 18px 20px;
}

.metric-card {
    background: #241A3B;
    border: 1px solid #3E2F5E;
    border-radius: 14px;
    padding: 16px 14px;
    text-align: center;
    box-shadow: 0 6px 18px rgba(6, 4, 16, 0.35);
    transition: border-color 0.2s ease, transform 0.2s ease;
}
.metric-card:hover {
    border-color: rgba(233, 180, 76, 0.55);
    transform: translateY(-2px);
}
.metric-label {
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #E9B44C;
    font-weight: 700;
    margin-bottom: 5px;
}
.metric-val {
    font-size: 1.55rem;
    font-weight: 800;
    line-height: 1.15;
    color: #F7F1E8;
    margin-bottom: 3px;
}
.metric-sub {
    font-size: 0.74rem;
    color: #B8AECF;
}

/* Expanders & Tabs */
[data-testid="stExpander"] {
    background: #19132D !important;
    border: 1px solid #3E2F5E !important;
    border-radius: 14px !important;
}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary p {
    color: #F7F1E8 !important;
    font-weight: 600 !important;
}
[data-testid="stTabs"] button[role="tab"] {
    color: #B8AECF !important;
    font-weight: 600 !important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
    color: #E9B44C !important;
    border-bottom-color: #E9B44C !important;
}

/* File Uploader */
[data-testid="stFileUploaderDropzone"] {
    background: #19132D !important;
    border: 1.5px dashed #3E2F5E !important;
    border-radius: 14px !important;
    color: #F7F1E8 !important;
}

/* Streamlit Metrics */
[data-testid="stMetric"] {
    background: #241A3B;
    border: 1px solid #3E2F5E;
    border-radius: 14px;
    padding: 14px 16px;
}
[data-testid="stMetricLabel"] {
    color: #E9B44C !important;
    font-size: 0.78rem !important;
    text-transform: uppercase !important;
    letter-spacing: 0.06em !important;
    font-weight: 700 !important;
}
[data-testid="stMetricValue"] {
    color: #F7F1E8 !important;
    font-weight: 800 !important;
}
[data-testid="stMetricCaption"] {
    color: #B8AECF !important;
}

/* Practice Recording & Results Containers */
.record-card {
    background: #19132D;
    border: 1px solid #3E2F5E;
    border-radius: 18px;
    padding: 20px 18px;
    margin-bottom: 20px;
    box-shadow: 0 12px 30px rgba(6, 4, 16, 0.45);
}
.results-card {
    background: #19132D;
    border: 1px solid rgba(233, 180, 76, 0.35);
    border-radius: 18px;
    padding: 22px;
    margin-top: 16px;
    margin-bottom: 24px;
}
.hero-score-box {
    text-align: center;
    padding: 22px;
    border-radius: 16px;
    background: #241A3B;
    border: 1px solid rgba(233, 180, 76, 0.4);
    margin-bottom: 18px;
}
.score-number {
    font-size: 3rem;
    font-weight: 800;
    color: #F7F1E8;
    line-height: 1.1;
    margin: 6px 0;
}
.score-label {
    font-size: 0.84rem;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    color: #E9B44C;
    font-weight: 700;
}
.badge-tag {
    display: inline-block;
    padding: 4px 14px;
    border-radius: 20px;
    font-size: 0.85rem;
    font-weight: 700;
    margin-top: 6px;
}
.badge-intune {
    background: #192E2B;
    color: #4ADE80;
    border: 1px solid #4ADE80;
}
.badge-sharp {
    background: #2E2417;
    color: #FFB547;
    border: 1px solid #FFB547;
}
.badge-flat {
    background: #1B243E;
    color: #20D9F2;
    border: 1px solid #20D9F2;
}
.warning-alert {
    background: #2D1B22;
    border: 1px solid rgba(248, 113, 113, 0.45);
    border-left: 4px solid #F87171;
    border-radius: 12px;
    padding: 14px 18px;
    color: #F7F1E8;
    font-size: 0.95rem;
    margin: 14px 0;
}
.feedback-alert {
    background: #241A3B;
    border: 1px solid #3E2F5E;
    border-left: 4px solid #E9B44C;
    border-radius: 12px;
    padding: 14px 18px;
    color: #F7F1E8;
    font-size: 0.95rem;
    line-height: 1.55;
    margin: 16px 0;
}
.divider-text {
    display: flex;
    align-items: center;
    text-align: center;
    color: #B8AECF;
    font-size: 0.84rem;
    margin: 16px 0 12px 0;
}
.divider-text::before, .divider-text::after {
    content: "";
    flex: 1;
    border-bottom: 1px solid #3E2F5E;
}
.divider-text:not(:empty)::before { margin-right: 0.75em; }
.divider-text:not(:empty)::after { margin-left: 0.75em; }

/* Modal Dialog Dark Styling - SwaraSadhana Midnight Purple */
[data-testid="stDialog"] {
    background: rgba(8, 5, 18, 0.84) !important;
}
[data-testid="stDialog"] > div {
    background: #100B20 !important;
    background-color: #100B20 !important;
    border: 1.5px solid rgba(233, 180, 76, 0.42) !important;
    border-radius: 20px !important;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.9) !important;
    color: #F7F1E8 !important;
}
[data-testid="stDialog"] [role="dialog"],
[data-testid="stDialog"] section[role="dialog"],
[data-testid="stDialog"] div[role="dialog"] {
    background: #100B20 !important;
    background-color: #100B20 !important;
    color: #F7F1E8 !important;
    max-height: 88vh !important;
    overflow-y: auto !important;
    overflow-x: hidden !important;
    padding: 24px 26px !important;
}
[data-testid="stDialog"] [role="dialog"] h2,
[data-testid="stDialog"] [role="dialog"] h2 p,
[data-testid="stDialog"] [role="dialog"] h2 span {
    color: #F7F1E8 !important;
    font-family: 'Playfair Display', Georgia, serif !important;
    font-weight: 700 !important;
    margin: 0 !important;
}
[data-testid="stDialog"] [role="dialog"] h2 {
    border-bottom: 1px solid #3E2F5E !important;
    padding-bottom: 12px !important;
    margin-bottom: 16px !important;
    font-size: 1.6rem !important;
}
[data-testid="stDialog"] [role="dialog"] button[aria-label="Close"] {
    color: #E9B44C !important;
    background: #241A3B !important;
    border: 1px solid #3E2F5E !important;
    border-radius: 50% !important;
}

/* Mobile Bottom Navigation Container (hidden on desktop, fixed bottom bar on <= 768px) */
.st-key-mobile_bottom_nav,
.st-key-mobile_more_nav {
    display: none !important;
}

/* Responsive Tablet & Mobile / Android Layout */
@media (max-width: 900px) {
    [data-testid="stMainBlockContainer"],
    [data-testid="stAppViewBlockContainer"] {
        padding-left: 1rem !important;
        padding-right: 1rem !important;
        padding-top: 0.9rem !important;
    }
}

@media (max-width: 768px) {
    [data-testid="stMainBlockContainer"],
    [data-testid="stAppViewBlockContainer"] {
        padding-bottom: 5.5rem !important;
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
        overflow-x: hidden !important;
    }
    .st-key-mobile_more_nav {
        display: block !important;
        margin-bottom: 12px !important;
    }
    .st-key-mobile_more_nav > div[data-testid="stHorizontalBlock"] {
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 6px !important;
    }
    .st-key-mobile_more_nav [data-testid="stColumn"] {
        min-width: 0 !important;
        flex: 1 1 0 !important;
    }
    .st-key-mobile_more_nav [data-testid="stButton"] button {
        padding: 4px 4px !important;
        min-height: 36px !important;
        font-size: 0.74rem !important;
    }
    .st-key-mobile_more_nav [data-testid="stButton"] button p {
        font-size: 0.74rem !important;
        white-space: nowrap !important;
    }
    .st-key-mobile_bottom_nav {
        display: block !important;
        position: fixed !important;
        left: 0 !important;
        right: 0 !important;
        bottom: 0 !important;
        z-index: 999 !important;
        background: #19132D !important;
        border-top: 1px solid #3E2F5E !important;
        padding: 6px 8px calc(6px + env(safe-area-inset-bottom, 0px)) 8px !important;
        box-shadow: 0 -8px 24px rgba(6, 4, 16, 0.75) !important;
    }
    .st-key-mobile_bottom_nav > div[data-testid="stHorizontalBlock"] {
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 4px !important;
    }
    .st-key-mobile_bottom_nav [data-testid="stColumn"] {
        min-width: 0 !important;
        flex: 1 1 0 !important;
    }
    .st-key-mobile_bottom_nav [data-testid="stButton"] button {
        min-height: 44px !important;
        padding: 4px 2px !important;
        font-size: 0.70rem !important;
        border-radius: 10px !important;
    }
    .st-key-mobile_bottom_nav [data-testid="stButton"] button p {
        font-size: 0.70rem !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    }
    [data-testid="stDialog"] > div {
        width: 95vw !important;
        max-width: 95vw !important;
    }
    [data-testid="stDialog"] [role="dialog"] {
        padding: 16px 14px !important;
        max-height: 90vh !important;
    }
}
</style>
"""


def render_brand_lockup(compact: bool = False) -> str:
    """Return HTML markup for the independent Veena logo + SwaraSadhana lockup."""
    logo_b64 = get_veena_logo_b64()
    size = 42 if compact else 48
    title_size = "1.12rem" if compact else "1.28rem"
    return (
        f'<div style="display:flex;align-items:center;gap:12px;">'
        f'<img src="data:image/svg+xml;base64,{logo_b64}" alt="SwaraSadhana Veena Emblem" '
        f'style="width:{size}px;height:{size}px;border-radius:12px;flex-shrink:0;"/>'
        f'<div style="display:flex;flex-direction:column;">'
        f'<div style="font-family:\'Playfair Display\',Georgia,serif;font-size:{title_size};font-weight:800;'
        f'color:#F7F1E8;line-height:1.1;letter-spacing:-0.01em;">Swara<span style="color:#E9B44C;">Sadhana</span></div>'
        f'<div style="font-size:0.75rem;color:#B8AECF;letter-spacing:0.06em;font-weight:600;margin-top:2px;">'
        f'स्वर साधना • Carnatic AI Studio</div>'
        f'</div></div>'
    )


def render_page_header(title: str, subtitle: str, icon_key: str = "practice", badge: str = "") -> None:
    """Render a consistent studio page header across all SwaraSadhana pages."""
    icon_svg = ICONS.get(icon_key, ICONS["practice"])
    badge_html = (
        f'<span style="background:#241A3B;color:#E9B44C;border:1px solid rgba(233,180,76,0.4);'
        f'font-size:0.74rem;font-weight:700;padding:4px 12px;border-radius:999px;letter-spacing:0.05em;'
        f'text-transform:uppercase;white-space:nowrap;">{html.escape(badge)}</span>'
        if badge
        else ""
    )
    st.markdown(
        f"""
        <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;
                    margin-bottom:20px;padding-bottom:14px;border-bottom:1px solid #3E2F5E;">
            <div style="display:flex;align-items:center;gap:14px;">
                <div style="width:44px;height:44px;border-radius:12px;background:#241A3B;border:1px solid #3E2F5E;
                            display:flex;align-items:center;justify-content:center;color:#E9B44C;flex-shrink:0;">
                    {icon_svg}
                </div>
                <div>
                    <h2 style="font-size:1.75rem;color:#F7F1E8;margin:0 0 3px 0;font-weight:800;line-height:1.15;">
                        {html.escape(title)}
                    </h2>
                    <p style="color:#B8AECF;font-size:0.94rem;margin:0;line-height:1.4;">
                        {html.escape(subtitle)}
                    </p>
                </div>
            </div>
            {badge_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
