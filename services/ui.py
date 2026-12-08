"""Shared Neo-Fintech UI components, theme CSS, and escaped HTML renderers."""

import html
from typing import Any, Optional

import streamlit as st

from engine.constants import DISCLAIMER
from engine.models import Settings

STAGE_STYLES: dict[int, tuple[str, str, str]] = {
    0: ("#202738", "#9AA4B5", "#2D364D"),
    1: ("#36270B", "#FFD999", "#FFB547"),
    2: ("#3A1E0A", "#FFC299", "#FF8A3D"),
    3: ("#3B1318", "#FFB3B5", "#FF5A5F"),
    4: ("#5A0F1C", "#FECDD3", "#E11D48"),
}

GLOBAL_THEME_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Manrope:wght@400;500;600;700;800&display=swap');
:root {
    --dr-bg: #0A0D14;
    --dr-surface-low: #131824;
    --dr-surface: #1A2030;
    --dr-surface-high: #202738;
    --dr-border: #232A3B;
    --dr-text: #F5F7FA;
    --dr-muted: #9AA4B5;
    --dr-primary: #C8F31D;
    --dr-on-primary: #0A0D14;
    --dr-mint: #7EE8B0;
    --dr-secondary: #5B6CFF;
    --dr-error: #E11D48;
    --dr-paper: #F4F1EA;
    --dr-on-paper: #1A1F2B;
}
html, body, [class*="css"] {
    font-family: 'Manrope', -apple-system, BlinkMacSystemFont, sans-serif;
}
code, pre, .dr-mono {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace !important;
}
[data-testid="stAppViewContainer"] {
    background-color: #0A0D14;
    background-image:
        radial-gradient(circle at 8% 0%, rgba(200, 243, 29, 0.08) 0%, transparent 32%),
        radial-gradient(circle at 92% 0%, rgba(225, 29, 72, 0.09) 0%, transparent 34%);
    color: #F5F7FA;
}
[data-testid="stHeader"] {
    background: rgba(10, 13, 20, 0.85);
    backdrop-filter: blur(12px);
}
[data-testid="stSidebar"] {
    background-color: #131824 !important;
    border-right: 1px solid #232A3B !important;
}
[data-testid="stSidebarNav"] a {
    border-radius: 9999px !important;
    padding: 0.45rem 0.9rem !important;
    margin-bottom: 0.25rem !important;
    font-weight: 600 !important;
    transition: background-color 150ms ease-out, color 150ms ease-out;
}
[data-testid="stSidebarNav"] a[aria-current="page"] {
    background-color: #C8F31D !important;
    color: #0A0D14 !important;
}
[data-testid="stSidebarNav"] a[aria-current="page"] span {
    color: #0A0D14 !important;
    font-weight: 700 !important;
}
[data-testid="stMainBlockContainer"],
.block-container {
    max-width: 1280px;
    padding-top: 5.25rem !important;
    padding-bottom: 4rem !important;
}
h1, h2, h3, h4 {
    font-family: 'Manrope', sans-serif !important;
    letter-spacing: -0.02em;
    color: #F5F7FA !important;
}
h2 {
    font-size: 1.35rem !important;
    font-weight: 700 !important;
}
button[kind="primary"],
[data-testid="stBaseButton-primary"],
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"],
[data-testid="stLinkButton"] a {
    background-color: #C8F31D !important;
    color: #0A0D14 !important;
    border: 1px solid #C8F31D !important;
    border-radius: 9999px !important;
    font-weight: 700 !important;
    font-size: 0.9rem !important;
    padding: 0.55rem 1.25rem !important;
    transition: filter 150ms ease-out, transform 150ms ease-out !important;
}
button[kind="primary"] *,
[data-testid="stBaseButton-primary"] *,
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"] *,
[data-testid="stLinkButton"] a * {
    color: #0A0D14 !important;
}
button[kind="primary"]:hover,
[data-testid="stBaseButton-primary"]:hover,
[data-testid="stLinkButton"] a:hover {
    filter: brightness(1.06);
}
[data-testid="stBaseButton-secondary"],
[data-testid="stDownloadButton"] button {
    background-color: #202738 !important;
    color: #F5F7FA !important;
    border: 1px solid #2D364D !important;
    border-radius: 9999px !important;
    font-weight: 600 !important;
    padding: 0.5rem 1.15rem !important;
}
[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stDownloadButton"] button:hover {
    background-color: #273046 !important;
    border-color: #C8F31D !important;
}
button:disabled,
[data-testid="stBaseButton-secondary"]:disabled {
    background-color: #1A2030 !important;
    color: #8B95A7 !important;
    border-color: #232A3B !important;
    opacity: 0.78 !important;
}
button:disabled *,
[data-testid="stBaseButton-secondary"]:disabled * {
    color: #8B95A7 !important;
}
[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stDateInput"] input,
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
    background-color: #1A2030 !important;
    border: 1px solid #232A3B !important;
    border-radius: 14px !important;
    color: #F5F7FA !important;
}
[data-testid="stFileUploader"] section {
    background-color: rgba(26, 32, 48, 0.75) !important;
    border: 2px dashed #2E3850 !important;
    border-radius: 16px !important;
    padding: 1.5rem !important;
}
[data-testid="stFileUploader"] section:hover {
    border-color: #C8F31D !important;
}
[data-testid="stExpander"] {
    background-color: #131824 !important;
    border: 1px solid #232A3B !important;
    border-radius: 16px !important;
    overflow: hidden;
}
[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 18px !important;
    border-color: #232A3B !important;
    background-color: #131824 !important;
}
[data-testid="stTabs"] [role="tablist"] {
    background-color: #1A2030;
    border: 1px solid #232A3B;
    border-radius: 9999px;
    padding: 4px;
    gap: 6px;
    width: fit-content;
}
[data-testid="stTabs"] [role="tab"] {
    border-radius: 9999px !important;
    padding: 0.4rem 1.15rem !important;
    font-weight: 600 !important;
    color: #9AA4B5 !important;
    border: none !important;
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    background-color: #C8F31D !important;
    color: #0A0D14 !important;
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p {
    color: #0A0D14 !important;
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
    display: none !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.dr-paper-marker),
div[data-testid="stVerticalBlock"]:has(> .stElementContainer .dr-paper-marker) {
    background-color: #F4F1EA !important;
    color: #1A1F2B !important;
    border: 1px solid #D8D1C5 !important;
    border-radius: 16px !important;
    padding: 1.35rem !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.dr-paper-marker) *,
div[data-testid="stVerticalBlock"]:has(> .stElementContainer .dr-paper-marker) * {
    color: #1A1F2B !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.dr-paper-marker) table,
div[data-testid="stVerticalBlock"]:has(> .stElementContainer .dr-paper-marker) table {
    border-color: rgba(26, 31, 43, 0.2) !important;
}
div[data-testid="stVerticalBlock"]:has(.dr-paper-marker-ta) [data-testid="stTextArea"] textarea {
    background-color: #F4F1EA !important;
    color: #1A1F2B !important;
    border: 1px solid #D8D1C5 !important;
    border-radius: 16px !important;
    padding: 1rem !important;
    font-family: 'Manrope', sans-serif !important;
    font-size: 0.92rem !important;
    line-height: 1.55 !important;
}
.dr-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 0.35rem 0 1rem 0;
}
.dr-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: #131824;
    border: 1px solid #232A3B;
    border-radius: 9999px;
    padding: 5px 12px;
    font-size: 0.78rem;
    color: #9AA4B5;
}
.dr-chip strong {
    color: #F5F7FA;
}
.dr-chip-lime {
    background: #243004;
    border-color: rgba(200, 243, 29, 0.35);
    color: #E0FF66;
    font-weight: 600;
}
.dr-chip-lime strong {
    color: #E0FF66;
}
.dr-kpi-grid-dash {
    display: grid;
    grid-template-columns: 2fr 1fr 1fr 1fr;
    gap: 14px;
    margin: 0.75rem 0 1.25rem 0;
}
.dr-kpi-grid-4 {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin: 0.75rem 0 1.25rem 0;
}
.dr-kpi-grid-dash > article,
.dr-kpi-grid-4 > article,
.dr-kpi-grid-4 > div {
    height: 100%;
}
@media (max-width: 960px) {
    .dr-kpi-grid-dash,
    .dr-kpi-grid-4 {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .dr-kpi-span-2 {
        grid-column: span 2;
    }
}
@media (max-width: 560px) {
    .dr-kpi-grid-dash,
    .dr-kpi-grid-4 {
        grid-template-columns: minmax(0, 1fr);
    }
    .dr-kpi-span-2 {
        grid-column: span 1;
    }
}
.dr-card-hero {
    background: linear-gradient(135deg, #7EE8B0 0%, #C8F31D 60%, #C8F31D 100%);
    color: #0A0D14;
    border-radius: 20px;
    padding: 1.25rem 1.35rem;
    position: relative;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 132px;
}
.dr-card-hero .dr-kpi-label {
    color: rgba(10, 13, 20, 0.8);
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
}
.dr-card-hero .dr-kpi-value {
    color: #0A0D14;
    font-size: clamp(1.45rem, 2.05vw, 2.15rem);
    font-weight: 800;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
    margin: 0.25rem 0;
}
.dr-card-hero .dr-kpi-sub {
    color: rgba(10, 13, 20, 0.85);
    font-size: 0.84rem;
    font-weight: 600;
}
.dr-card-dark {
    background: #131824;
    border: 1px solid #232A3B;
    border-radius: 20px;
    padding: 1.15rem 1.2rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 132px;
}
.dr-card-crimson {
    background: linear-gradient(180deg, #5A0F1C 0%, #1A0A0E 100%);
    border: 1px solid rgba(225, 29, 72, 0.45);
    border-radius: 20px;
    padding: 1.15rem 1.2rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 132px;
}
.dr-card-periwinkle {
    background: #5B6CFF;
    color: #0A0D14;
    border-radius: 20px;
    padding: 1.25rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 148px;
}
.dr-card-alert {
    background: #131824;
    border: 1px solid rgba(225, 29, 72, 0.45);
    border-radius: 20px;
    padding: 1.15rem 1.2rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 132px;
}
.dr-kpi-label {
    color: #9AA4B5;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
}
.dr-card-crimson .dr-kpi-label {
    color: #FECDD3;
}
.dr-kpi-value {
    color: #F5F7FA;
    font-size: clamp(1.3rem, 1.8vw, 1.75rem);
    font-weight: 700;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
    margin: 0.25rem 0;
}
.dr-kpi-sub {
    color: #9AA4B5;
    font-size: 0.8rem;
    line-height: 1.3;
}
.dr-card-crimson .dr-kpi-sub {
    color: #FECDD3;
}
.dr-action-card {
    background: linear-gradient(135deg, #5A0F1C 0%, #1A0A0E 100%);
    border: 1px solid rgba(225, 29, 72, 0.5);
    border-radius: 22px;
    padding: 1.4rem 1.5rem;
    margin: 0.75rem 0 1.25rem 0;
}
.dr-action-card-calm {
    background: #131824;
    border: 1px solid #232A3B;
    border-radius: 22px;
    padding: 1.4rem 1.5rem;
    margin: 0.75rem 0 1.25rem 0;
}
.dr-pill {
    display: inline-flex;
    align-items: center;
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 0.75rem;
    font-weight: 600;
    white-space: nowrap;
}
.dr-reason-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 6px 0;
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    font-size: 0.88rem;
    color: #E2E8F0;
}
.dr-reason-row:last-child {
    border-bottom: none;
}
.dr-banner {
    border-radius: 14px;
    padding: 0.9rem 1.15rem;
    margin: 0.5rem 0;
    font-size: 0.9rem;
    line-height: 1.45;
}
.dr-banner-success {
    background: #0B2E22;
    border: 1px solid rgba(52, 211, 153, 0.35);
    color: #A7F3D0;
}
.dr-banner-info {
    background: #1B2252;
    border: 1px solid rgba(91, 108, 255, 0.45);
    color: #D6DBFF;
}
.dr-banner-warning {
    background: #36270B;
    border: 1px solid rgba(255, 181, 71, 0.45);
    color: #FFD999;
}
.dr-banner-error {
    background: #5A0F1C;
    border: 1px solid rgba(225, 29, 72, 0.5);
    color: #FECDD3;
}
.dr-mobile-only {
    display: none;
}
@media (max-width: 767px) {
    [data-testid="stMainBlockContainer"],
    .block-container {
        padding-top: 4.5rem !important;
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }
    .dr-mobile-only {
        display: flex;
        flex-direction: column;
        gap: 10px;
        margin-bottom: 0.75rem;
    }
}
.dr-footer {
    margin-top: 2rem;
    padding-top: 1rem;
    border-top: 1px solid #232A3B;
    text-align: center;
    font-size: 0.8rem;
    color: #9AA4B5;
}
button:focus-visible,
a:focus-visible,
input:focus-visible,
textarea:focus-visible,
select:focus-visible,
[role="tab"]:focus-visible,
summary:focus-visible {
    outline: 2px solid #C8F31D !important;
    outline-offset: 2px !important;
}
@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        transition-duration: 0.01ms !important;
        animation-duration: 0.01ms !important;
    }
}
</style>"""


def inject_theme_css() -> None:
    """Inject global Neo-Fintech Stitch theme CSS cleanly via st.html (bypasses Markdown)."""
    st.html(GLOBAL_THEME_CSS)


def render_sidebar_supplier(settings: Optional[Settings]) -> None:
    """Render the active supplier summary card at the bottom of the Streamlit sidebar."""
    if settings is None:
        return
    name = html.escape(settings.supplier_name)
    cls = html.escape(settings.supplier_classification)
    as_of = html.escape(settings.as_of_date.isoformat())
    with st.sidebar:
        st.html(
            f'<div style="margin-top:1.5rem;background:#1A2030;border:1px solid #232A3B;border-radius:16px;padding:0.9rem 1rem;">'
            f'<div style="font-size:0.68rem;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#9AA4B5;">Active supplier</div>'
            f'<div style="font-size:0.95rem;font-weight:700;color:#F5F7FA;margin-top:0.2rem;">{name}</div>'
            f'<div style="font-size:0.8rem;color:#9AA4B5;margin-top:0.15rem;">{cls} · As-of <span class="dr-mono">{as_of}</span></div>'
            f"</div>"
        )


def render_footer() -> None:
    """Render mandatory global footer disclaimer."""
    st.html(f'<footer class="dr-footer">{html.escape(DISCLAIMER)}</footer>')


def stage_pill_html(stage: int, label: str) -> str:
    """Return an escaped HTML pill badge colored by recovery stage 0..4."""
    bg, fg, border = STAGE_STYLES.get(stage, STAGE_STYLES[0])
    text = html.escape(f"Stage {stage} — {label}")
    return f'<span class="dr-pill" style="background:{bg};color:{fg};border:1px solid {border}40;">{text}</span>'


def exposure_pill_html(active: bool, text: str = "") -> str:
    """Return an escaped HTML pill badge for Section 43B(h) exposure."""
    if active:
        lbl = html.escape(text or "Yes")
        return f'<span class="dr-pill" style="background:#5A0F1C;color:#FECDD3;border:1px solid rgba(225,29,72,0.5);">{lbl}</span>'
    return '<span class="dr-pill" style="background:#202738;color:#9AA4B5;border:1px solid #2D364D;">No</span>'


def priority_ring_card_html(score: float) -> str:
    """Return Buyer Detail Priority Score KPI card with CSS conic-gradient progress ring."""
    clamped = max(0.0, min(100.0, float(score)))
    deg = clamped * 3.6
    ring_color = "#E11D48" if clamped >= 65 else ("#FFB547" if clamped >= 35 else "#C8F31D")
    return (
        f'<div class="dr-card-dark" style="flex-direction:row;align-items:center;justify-content:space-between;gap:12px;">'
        f'<div><div class="dr-kpi-label">Priority score (0–100)</div>'
        f'<div class="dr-kpi-value">{clamped:.1f}</div></div>'
        f'<div role="img" aria-label="Priority score {clamped:.1f} out of 100" '
        f'style="width:58px;height:58px;border-radius:9999px;flex-shrink:0;'
        f"background:conic-gradient({ring_color} {deg:.1f}deg, #202738 0deg);"
        f'display:flex;align-items:center;justify-content:center;">'
        f'<div style="width:44px;height:44px;border-radius:9999px;background:#131824;'
        f"display:flex;align-items:center;justify-content:center;"
        f'font-size:0.72rem;font-weight:700;color:#F5F7FA;">{clamped:.0f}%</div>'
        f"</div></div>"
    )


def banner_html(message: str, kind: str = "info", title: Optional[str] = None) -> str:
    """Return an escaped Neo-Fintech status banner (success, info, warning, error)."""
    cls = {
        "success": "dr-banner-success",
        "info": "dr-banner-info",
        "warning": "dr-banner-warning",
        "error": "dr-banner-error",
    }.get(kind, "dr-banner-info")
    title_html = f"<strong>{html.escape(title)}</strong><br>" if title else ""
    return f'<div class="dr-banner {cls}">{title_html}{html.escape(message)}</div>'


def status_chips_html(items: list[tuple[str, bool]]) -> str:
    """Return a row of rounded context chips; second tuple item marks lime highlight."""
    parts: list[str] = []
    for text, highlight in items:
        cls = "dr-chip dr-chip-lime" if highlight else "dr-chip"
        parts.append(f'<span class="{cls}">{html.escape(text)}</span>')
    return f'<div class="dr-chips">{"".join(parts)}</div>'


def reason_pill_color(reason_text: str) -> tuple[str, str]:
    """Infer subtle badge tint from a priority/action reason string."""
    low = reason_text.lower()
    if "40 pts" in low or "largest outstanding" in low:
        return "#243004", "#E0FF66"
    if "30 pts" in low or "overdue" in low:
        return "#5A0F1C", "#FECDD3"
    if "20 pts" in low or "interest" in low:
        return "#1B2252", "#D6DBFF"
    if "10 bonus" in low or "43b(h)" in low:
        return "#36270B", "#FFD999"
    return "#202738", "#F5F7FA"


def format_styled_stage_cell(val: Any) -> str:
    """Pandas Styler cell formatter for Stage strings."""
    text = str(val)
    for stg, (bg, fg, _) in STAGE_STYLES.items():
        if text.startswith(f"Stage {stg}"):
            return f"background-color: {bg}; color: {fg}; font-weight: 600;"
    return ""


def format_styled_exposure_cell(val: Any) -> str:
    """Pandas Styler cell formatter for Yes/No 43B(h) exposure cells."""
    if str(val).strip().lower().startswith("yes"):
        return "background-color: #5A0F1C; color: #FECDD3; font-weight: 600;"
    return "background-color: #202738; color: #9AA4B5;"
