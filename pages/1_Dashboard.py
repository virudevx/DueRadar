"""Dashboard page — Neo-Fintech KPI bento row, ranked buyer ledger, and bar chart."""

import html

import altair as alt
import pandas as pd
import streamlit as st

from engine.constants import RATE_MULTIPLIER, format_inr
from engine.models import EngineResult, Settings
from services.loader import (
    apply_csv_to_state,
    load_sample_csv,
    sync_buyer_contacts_from_invoices,
)
from services.ui import (
    banner_html,
    exposure_pill_html,
    format_styled_exposure_cell,
    format_styled_stage_cell,
    render_footer,
    stage_pill_html,
    status_chips_html,
)

st.title("Recovery Dashboard")

result: EngineResult | None = st.session_state.get("result")
settings: Settings = st.session_state["settings"]

if result is None or not result.buyers:
    st.markdown(
        banner_html(
            "No invoices loaded yet. Upload a CSV file or load the 18-invoice sample dataset to view your recovery ledger.",
            kind="info",
        ),
        unsafe_allow_html=True,
    )
    col1, col2 = st.columns(2, gap="medium")
    with col1:
        with st.container(border=True):
            uploaded = st.file_uploader(
                "Upload invoices CSV",
                type=["csv"],
                key="dashboard_uploader",
            )
            if uploaded is not None:
                loaded = apply_csv_to_state(st.session_state, uploaded.getvalue(), uploaded.name)
                if loaded:
                    st.rerun()
                summary = st.session_state.get("upload_summary") or {}
                if summary.get("error"):
                    st.markdown(banner_html(summary["error"], kind="error"), unsafe_allow_html=True)
                elif summary.get("rejected"):
                    st.markdown(
                        banner_html(
                            f"{summary.get('imported', 0)} rows imported, {summary.get('rejected', 0)} rejected",
                            kind="warning",
                        ),
                        unsafe_allow_html=True,
                    )
    with col2:
        with st.container(border=True):
            st.markdown("**Try with sample dataset**")
            st.caption("18 realistic invoices across 6 buyers for Patil Precision Works")
            if st.button("Load sample data →", type="primary", use_container_width=True):
                invoices, rejections, summary = load_sample_csv()
                st.session_state["invoices"] = invoices
                st.session_state["upload_rejections"] = rejections
                st.session_state["upload_summary"] = summary
                st.session_state["data_source"] = "sample"
                st.session_state["selected_buyer"] = None
                sync_buyer_contacts_from_invoices(st.session_state, invoices)
                st.rerun()

    render_footer()
    st.stop()

effective_rate_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
st.markdown(
    status_chips_html(
        [
            (f"Supplier: {settings.supplier_name} ({settings.supplier_classification})", False),
            (f"As-of date {result.as_of_date.isoformat()}", False),
            (f"Bank rate {settings.bank_rate * 100:.2f}% (assumption)", False),
        ]
    ),
    unsafe_allow_html=True,
)

totals = result.totals
overdue_pct = (
    (totals["overdue"] / totals["outstanding"] * 100.0)
    if totals["outstanding"] > 0
    else 0.0
)
alert_dot = (
    '<span style="width:10px;height:10px;border-radius:9999px;background:#E11D48;display:inline-block;"></span>'
    if totals["exposed_buyers"] > 0
    else ""
)
alert_card_cls = "dr-card-alert" if totals["exposed_buyers"] > 0 else "dr-card-dark"

st.markdown(
    f"""
    <section class="dr-kpi-grid-dash">
        <article class="dr-card-hero dr-kpi-span-2">
            <div class="dr-kpi-label">Total outstanding (₹)</div>
            <div class="dr-kpi-value">{html.escape(format_inr(totals["outstanding"]))}</div>
            <div class="dr-kpi-sub">{totals["invoice_count"]} invoices across {totals["buyer_count"]} buyers</div>
        </article>
        <article class="dr-card-crimson">
            <div class="dr-kpi-label">Overdue outstanding (₹)</div>
            <div class="dr-kpi-value">{html.escape(format_inr(totals["overdue"]))}</div>
            <div class="dr-kpi-sub">{overdue_pct:.0f}% past 45d due</div>
        </article>
        <article class="dr-card-dark">
            <div class="dr-kpi-label">Statutory interest (₹)</div>
            <div class="dr-kpi-value">{html.escape(format_inr(totals["interest"]))}</div>
            <div class="dr-kpi-sub">accrued at 3 × bank rate ({effective_rate_pct:.2f}% p.a. assumption)</div>
        </article>
        <article class="{alert_card_cls}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <span class="dr-kpi-label">43B(h) buyers</span>
                {alert_dot}
            </div>
            <div class="dr-kpi-value">{totals["exposed_buyers"]}</div>
            <div class="dr-kpi-sub">Buyers with 43B(h) tax exposure at risk</div>
        </article>
    </section>
    """,
    unsafe_allow_html=True,
)

with st.expander("Engine assumptions & notices", expanded=False):
    for warning in result.warnings:
        st.write(f"- {warning}")

hdr_left, hdr_right = st.columns([3, 1])
with hdr_left:
    st.subheader("Buyer recovery ledger (ranked by priority)")
with hdr_right:
    st.markdown(
        '<div style="text-align:right;color:#9AA4B5;font-size:0.78rem;padding-top:0.85rem;">Sorted by priority score desc</div>',
        unsafe_allow_html=True,
    )

# Mobile stacked buyer cards (shown at <= 767px width via CSS)
mobile_cards_html: list[str] = ['<div class="dr-mobile-only">']
for idx, b in enumerate(result.buyers, start=1):
    border_style = "rgba(225,29,72,0.45)" if b.highest_stage >= 4 else "#232A3B"
    exp_word = "Yes" if b.exposure_active else "No"
    mobile_cards_html.append(
        f"""
        <div style="background:#131824;border:1px solid {border_style};border-radius:16px;padding:1rem;display:flex;flex-direction:column;gap:8px;">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                <span style="font-weight:700;font-size:0.95rem;color:#F5F7FA;">#{idx} {html.escape(b.buyer_name)}</span>
                {stage_pill_html(b.highest_stage, b.highest_stage_label)}
            </div>
            <div style="font-size:1.25rem;font-weight:800;color:#F5F7FA;font-variant-numeric:tabular-nums;">{html.escape(format_inr(b.outstanding))}</div>
            <div style="font-size:0.8rem;color:#9AA4B5;">{b.oldest_overdue_days}d overdue · Interest {html.escape(format_inr(b.interest_total))} · 43B(h) {exp_word}</div>
            <div style="font-size:0.82rem;color:#E2E8F0;">{html.escape(b.action_title)}</div>
        </div>
        """
    )
mobile_cards_html.append("</div>")
st.markdown("".join(mobile_cards_html), unsafe_allow_html=True)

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
    use_container_width=True,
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
        if st.button("Open Buyer Detail →", type="primary", use_container_width=True):
            st.session_state["selected_buyer"] = chosen_buyer
            st.switch_page("pages/2_Buyer_Detail.py")

with st.container(border=True):
    c_title, c_sub = st.columns([3, 1])
    with c_title:
        st.subheader("Outstanding principal by buyer (₹)")
    with c_sub:
        st.markdown(
            '<div style="text-align:right;color:#9AA4B5;font-size:0.78rem;padding-top:0.65rem;">Highest exposure highlighted</div>',
            unsafe_allow_html=True,
        )

    max_outstanding = max((b.outstanding for b in result.buyers), default=0.0)
    chart_df = pd.DataFrame(
        [
            {
                "Buyer": b.buyer_name,
                "Outstanding (₹)": b.outstanding,
                "OutstandingLabel": format_inr(b.outstanding),
                "Highlight": "Top exposure" if (max_outstanding > 0 and b.outstanding == max_outstanding) else "Other buyers",
            }
            for b in result.buyers
        ]
    )
    bar_chart = (
        alt.Chart(chart_df)
        .mark_bar(cornerRadiusTopLeft=10, cornerRadiusTopRight=10, size=48)
        .encode(
            x=alt.X(
                "Buyer:N",
                sort="-y",
                axis=alt.Axis(labelColor="#9AA4B5", labelAngle=-15, title=None, tickColor="#232A3B", domainColor="#232A3B"),
            ),
            y=alt.Y(
                "Outstanding (₹):Q",
                axis=alt.Axis(labelColor="#9AA4B5", gridColor="#232A3B", title=None, domainColor="#232A3B"),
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
    st.altair_chart(bar_chart, use_container_width=True)

render_footer()
