"""Dashboard page — headline KPIs, ranked buyer ledger, and outstanding chart."""

import pandas as pd
import streamlit as st

from engine.constants import DISCLAIMER, RATE_MULTIPLIER, format_inr
from engine.models import EngineResult, Settings
from services.loader import (
    apply_csv_to_state,
    load_sample_csv,
    sync_buyer_contacts_from_invoices,
)

st.title("Recovery Dashboard")

result: EngineResult | None = st.session_state.get("result")
settings: Settings = st.session_state["settings"]

if result is None or not result.buyers:
    st.info(
        "No invoices loaded yet. Upload a CSV file or load the 18-invoice sample dataset to view your recovery ledger."
    )
    col1, col2 = st.columns(2)
    with col1:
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
                st.error(summary["error"])
            elif summary.get("rejected"):
                st.warning(f"{summary.get('imported', 0)} rows imported, {summary.get('rejected', 0)} rejected")
    with col2:
        st.write("")
        st.write("")
        if st.button("Load sample data", type="primary", use_container_width=True):
            invoices, rejections, summary = load_sample_csv()
            st.session_state["invoices"] = invoices
            st.session_state["upload_rejections"] = rejections
            st.session_state["upload_summary"] = summary
            st.session_state["data_source"] = "sample"
            st.session_state["selected_buyer"] = None
            sync_buyer_contacts_from_invoices(st.session_state, invoices)
            st.rerun()

    st.divider()
    st.caption(DISCLAIMER)
    st.stop()

effective_rate_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
st.caption(
    f"Supplier: **{settings.supplier_name}** ({settings.supplier_classification}) · "
    f"As-of date: **{result.as_of_date.isoformat()}** · "
    f"Bank rate: **{settings.bank_rate * 100:.2f}%** (assumption)"
)

totals = result.totals
c1, c2, c3, c4 = st.columns(4, gap="small")
with c1:
    st.metric(
        label="Total outstanding (₹)",
        value=format_inr(totals["outstanding"]),
    )
with c2:
    st.metric(
        label="Overdue outstanding (₹)",
        value=format_inr(totals["overdue"]),
    )
with c3:
    st.metric(
        label="Statutory interest (₹)",
        value=format_inr(totals["interest"]),
    )
    st.caption(f"accrued at 3 × bank rate ({effective_rate_pct:.2f}% p.a. assumption)")
with c4:
    st.metric(
        label="43B(h) buyers (count)",
        value=f"{totals['exposed_buyers']}",
    )
    st.caption("Buyers with 43B(h) tax exposure at risk")

with st.expander("Engine assumptions & notices", expanded=False):
    for warning in result.warnings:
        st.write(f"- {warning}")

st.subheader("Buyer recovery ledger (ranked by priority)")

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

st.dataframe(
    ledger_df,
    use_container_width=True,
    hide_index=True,
    column_config={
        "Outstanding (₹)": st.column_config.NumberColumn("Outstanding (₹)", format="₹%,.2f"),
        "Interest accrued (₹)": st.column_config.NumberColumn("Interest accrued (₹)", format="₹%,.2f"),
        "Invoices": st.column_config.NumberColumn("Invoices", format="%d"),
        "Oldest overdue (days)": st.column_config.NumberColumn("Oldest overdue (days)", format="%d"),
    },
)

st.subheader("Inspect a buyer")
buyer_names = [b.buyer_name for b in result.buyers]
default_index = 0
if st.session_state.get("selected_buyer") in buyer_names:
    default_index = buyer_names.index(st.session_state["selected_buyer"])

sel_col, btn_col = st.columns([3, 1])
with sel_col:
    chosen_buyer = st.selectbox(
        "Select buyer for invoice-level breakdown, reminders, and MSEFC summary",
        options=buyer_names,
        index=default_index,
    )
with btn_col:
    st.write("")
    st.write("")
    if st.button("Open Buyer Detail", type="primary", use_container_width=True):
        st.session_state["selected_buyer"] = chosen_buyer
        st.switch_page("pages/2_Buyer_Detail.py")

st.subheader("Outstanding principal by buyer (₹)")
chart_df = pd.DataFrame(
    {
        "Buyer": [b.buyer_name for b in result.buyers],
        "Outstanding (₹)": [b.outstanding for b in result.buyers],
    }
).set_index("Buyer")
st.bar_chart(chart_df, color="#1F4E79")

st.divider()
st.caption(DISCLAIMER)
