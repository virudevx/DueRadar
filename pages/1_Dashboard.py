"""Dashboard page — Neo-Fintech KPI bento row, ranked buyer ledger, and bar chart."""

import html
import math

import altair as alt
import pandas as pd
import streamlit as st

from engine.constants import RATE_MULTIPLIER, format_inr
from engine.models import EngineResult, Settings
from services.loader import apply_csv_to_state, rejections_to_safe_csv_bytes
from services.state import init_and_sync_state, load_sample_into_session
from services.ui import (
    banner_html,
    format_styled_exposure_cell,
    format_styled_stage_cell,
    render_footer,
    stage_pill_html,
    status_chips_html,
)

MOBILE_PAGE_SIZE = 15
CHART_MAX_BUYERS = 15

init_and_sync_state()
st.title("Recovery Dashboard")

result: EngineResult | None = st.session_state.get("result")
settings: Settings = st.session_state["settings"]

if result is None or not result.buyers:
    st.html(
        banner_html(
            "No invoices loaded yet. Upload a CSV file or load the 18-invoice sample dataset to view your recovery ledger.",
            kind="info",
        )
    )
    col1, col2 = st.columns(2, gap="medium")
    with col1:
        with st.container(border=True):
            uploaded = st.file_uploader(
                "Upload invoices CSV",
                type=["csv"],
                key=f"dashboard_uploader_{st.session_state.get('uploader_nonce', 0)}",
            )
            if uploaded is not None:
                with st.spinner("Validating CSV and running recovery engine..."):
                    loaded = apply_csv_to_state(st.session_state, uploaded.getvalue(), uploaded.name)
                    if loaded:
                        init_and_sync_state()
                        summary = st.session_state.get("upload_summary") or {}
                        if summary.get("rejected") or summary.get("warnings"):
                            st.session_state["dashboard_upload_flash"] = True
                        st.rerun()
                summary = st.session_state.get("upload_summary") or {}
                if summary.get("error"):
                    st.html(banner_html(summary["error"], kind="error"))
                elif summary.get("rejected"):
                    st.html(
                        banner_html(
                            f"{summary.get('imported', 0)} rows imported, {summary.get('rejected', 0)} rejected",
                            kind="warning",
                        )
                    )
    with col2:
        with st.container(border=True):
            st.markdown("**Try with sample dataset**")
            st.caption("18 realistic invoices across 6 buyers for Patil Precision Works")
            if st.button("Load sample data →", type="primary", width="stretch"):
                load_sample_into_session()
                st.rerun()

    render_footer()
    st.stop()

if st.session_state.pop("dashboard_upload_flash", False):
    upload_summary = st.session_state.get("upload_summary") or {}
    rejections = st.session_state.get("upload_rejections") or []
    imported = upload_summary.get("imported", 0)
    rejected = upload_summary.get("rejected", 0)
    if rejected > 0:
        st.html(banner_html(f"{imported} rows imported, {rejected} rejected", kind="warning"))
    for warn in upload_summary.get("warnings") or []:
        st.html(banner_html(warn, kind="warning"))
    if rejections:
        with st.expander(f"Rejected rows ({len(rejections)})", expanded=False):
            st.dataframe(pd.DataFrame(rejections), width="stretch", hide_index=True)
            st.download_button(
                label="Download rejection list (CSV)",
                data=rejections_to_safe_csv_bytes(rejections),
                file_name="duesradar_rejections.csv",
                mime="text/csv",
            )

effective_rate_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
st.html(
    status_chips_html(
        [
            (f"Supplier: {settings.supplier_name} ({settings.supplier_classification})", False),
            (f"As-of date {result.as_of_date.isoformat()}", False),
            (f"Bank rate {settings.bank_rate * 100:.2f}% (assumption)", False),
        ]
    )
)

totals = result.totals
overdue_pct = (totals["overdue"] / totals["outstanding"] * 100.0) if totals["outstanding"] > 0 else 0.0
alert_dot = (
    '<span style="width:10px;height:10px;border-radius:9999px;background:#E11D48;display:inline-block;"></span>'
    if totals["exposed_buyers"] > 0
    else ""
)
alert_card_cls = "dr-card-alert" if totals["exposed_buyers"] > 0 else "dr-card-dark"

st.html(
    f'<section class="dr-kpi-grid-dash">'
    f'<article class="dr-card-hero dr-kpi-span-2">'
    f'<div class="dr-kpi-label">Total outstanding (₹)</div>'
    f'<div class="dr-kpi-value">{html.escape(format_inr(totals["outstanding"]))}</div>'
    f'<div class="dr-kpi-sub">{totals["invoice_count"]} invoices across {totals["buyer_count"]} buyers</div>'
    f"</article>"
    f'<article class="dr-card-crimson">'
    f'<div class="dr-kpi-label">Overdue outstanding (₹)</div>'
    f'<div class="dr-kpi-value">{html.escape(format_inr(totals["overdue"]))}</div>'
    f'<div class="dr-kpi-sub">{overdue_pct:.0f}% past 45d due</div>'
    f"</article>"
    f'<article class="dr-card-dark">'
    f'<div class="dr-kpi-label">Statutory interest (₹)</div>'
    f'<div class="dr-kpi-value">{html.escape(format_inr(totals["interest"]))}</div>'
    f'<div class="dr-kpi-sub">accrued at 3 × bank rate ({effective_rate_pct:.2f}% p.a. assumption)</div>'
    f"</article>"
    f'<article class="{alert_card_cls}">'
    f'<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">'
    f'<span class="dr-kpi-label">43B(h) buyers</span>{alert_dot}</div>'
    f'<div class="dr-kpi-value">{totals["exposed_buyers"]}</div>'
    f'<div class="dr-kpi-sub">Buyers with 43B(h) tax exposure at risk</div>'
    f"</article></section>"
)

with st.expander("Engine assumptions & notices", expanded=False):
    for warning in result.warnings:
        st.write(f"- {warning}")

hdr_left, hdr_right = st.columns([3, 1], vertical_alignment="center")
with hdr_left:
    st.header("Buyer recovery ledger (ranked by priority)")
with hdr_right:
    st.html('<div style="text-align:right;color:#9AA4B5;font-size:0.78rem;">Sorted by priority score desc</div>')

# Mobile stacked buyer cards (paginated for large buyer lists)
total_buyers = len(result.buyers)
mobile_slice = result.buyers
mobile_offset = 0
if total_buyers > MOBILE_PAGE_SIZE:
    total_pages = math.ceil(total_buyers / MOBILE_PAGE_SIZE)
    page_num = int(
        st.number_input(
            f"Ledger mobile cards page (1–{total_pages})",
            min_value=1,
            max_value=total_pages,
            value=1,
            step=1,
            key="dashboard_mobile_page",
        )
    )
    mobile_offset = (page_num - 1) * MOBILE_PAGE_SIZE
    mobile_slice = result.buyers[mobile_offset : mobile_offset + MOBILE_PAGE_SIZE]

mobile_cards_html: list[str] = ['<div class="dr-mobile-only">']
for idx, b in enumerate(mobile_slice, start=mobile_offset + 1):
    border_style = "rgba(225,29,72,0.45)" if b.highest_stage >= 4 else "#232A3B"
    exp_word = "Yes" if b.exposure_active else "No"
    mobile_cards_html.append(
        f'<div style="background:#131824;border:1px solid {border_style};border-radius:16px;padding:1rem;display:flex;flex-direction:column;gap:8px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">'
        f'<span style="font-weight:700;font-size:0.95rem;color:#F5F7FA;">#{idx} {html.escape(b.buyer_name)}</span>'
        f"{stage_pill_html(b.highest_stage, b.highest_stage_label)}</div>"
        f'<div style="font-size:1.25rem;font-weight:800;color:#F5F7FA;font-variant-numeric:tabular-nums;">{html.escape(format_inr(b.outstanding))}</div>'
        f'<div style="font-size:0.8rem;color:#9AA4B5;">{b.oldest_overdue_days}d overdue · Interest {html.escape(format_inr(b.interest_total))} · 43B(h) {exp_word}</div>'
        f'<div style="font-size:0.82rem;color:#E2E8F0;">{html.escape(b.action_title)}</div>'
        f"</div>"
    )
mobile_cards_html.append("</div>")
st.html("".join(mobile_cards_html))

ledger_rows = [
    {
        "Buyer": b.buyer_name,
        "Outstanding (₹)": b.outstanding,
        "Invoices": len(b.invoices),
        "Oldest overdue (days)": b.oldest_overdue_days,
        "Interest accrued (₹)": b.interest_total,
        "43B(h) exposure": "Yes" if b.exposure_active else "No",
        "Stage": f"Stage {b.highest_stage} — {b.highest_stage_label}",
        "Recommended action": b.action_title,
    }
    for b in result.buyers
]
ledger_df = pd.DataFrame(ledger_rows)
styled_ledger = ledger_df.style.map(format_styled_stage_cell, subset=["Stage"]).map(
    format_styled_exposure_cell, subset=["43B(h) exposure"]
)

st.dataframe(
    styled_ledger,
    width="stretch",
    hide_index=True,
    column_config={
        "Outstanding (₹)": st.column_config.NumberColumn("Outstanding (₹)", format="₹%,.2f"),
        "Interest accrued (₹)": st.column_config.NumberColumn("Interest accrued (₹)", format="₹%,.2f"),
        "Invoices": st.column_config.NumberColumn("Invoices", format="%d"),
        "Oldest overdue (days)": st.column_config.NumberColumn("Oldest overdue (days)", format="%d"),
    },
)

with st.container(border=True):
    st.markdown("**Inspect a buyer**")
    st.caption("Select buyer for invoice-level breakdown, reminders, and MSEFC summary")
    buyer_names = [b.buyer_name for b in result.buyers]
    default_index = 0
    if st.session_state.get("selected_buyer") in buyer_names:
        default_index = buyer_names.index(st.session_state["selected_buyer"])

    sel_col, btn_col = st.columns([3, 1])
    with sel_col:
        chosen_buyer = st.selectbox(
            "Select buyer",
            options=buyer_names,
            index=default_index,
            label_visibility="collapsed",
        )
    with btn_col:
        if st.button("Open Buyer Detail →", type="primary", width="stretch"):
            st.session_state["selected_buyer"] = chosen_buyer
            st.switch_page("pages/2_Buyer_Detail.py")

with st.container(border=True):
    c_title, c_sub = st.columns([3, 1], vertical_alignment="center")
    with c_title:
        st.header("Outstanding principal by buyer (₹)")
    with c_sub:
        st.html(
            '<div style="text-align:right;color:#9AA4B5;font-size:0.78rem;">Highest exposure highlighted</div>'
        )

    chart_buyers = sorted(result.buyers, key=lambda b: -b.outstanding)[:CHART_MAX_BUYERS]
    if len(result.buyers) > CHART_MAX_BUYERS:
        st.caption(f"Showing top {CHART_MAX_BUYERS} of {len(result.buyers)} buyers by outstanding principal.")

    max_outstanding = max((b.outstanding for b in chart_buyers), default=0.0)
    chart_df = pd.DataFrame(
        [
            {
                "Buyer": b.buyer_name,
                "Outstanding (₹)": b.outstanding,
                "OutstandingLabel": format_inr(b.outstanding),
                "Highlight": (
                    "Top exposure"
                    if (max_outstanding > 0 and b.outstanding == max_outstanding)
                    else "Other buyers"
                ),
            }
            for b in chart_buyers
        ]
    )
    bar_chart = (
        alt.Chart(chart_df)
        .mark_bar(cornerRadiusTopLeft=10, cornerRadiusTopRight=10)
        .encode(
            x=alt.X(
                "Buyer:N",
                sort="-y",
                scale=alt.Scale(paddingInner=0.38, paddingOuter=0.22),
                axis=alt.Axis(
                    labelColor="#9AA4B5",
                    labelAngle=-15,
                    title=None,
                    tickColor="#232A3B",
                    domainColor="#232A3B",
                ),
            ),
            y=alt.Y(
                "Outstanding (₹):Q",
                axis=alt.Axis(
                    labelColor="#9AA4B5",
                    gridColor="#232A3B",
                    title=None,
                    domainColor="#232A3B",
                ),
            ),
            color=alt.Color(
                "Highlight:N",
                scale=alt.Scale(
                    domain=["Top exposure", "Other buyers"],
                    range=["#C8F31D", "#5B6CFF"],
                ),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("Buyer:N", title="Buyer"),
                alt.Tooltip("OutstandingLabel:N", title="Outstanding"),
            ],
        )
        .properties(height=280)
        .configure_view(strokeWidth=0, fill="#131824")
        .configure(background="#131824")
    )
    st.altair_chart(bar_chart, width="stretch")

render_footer()
