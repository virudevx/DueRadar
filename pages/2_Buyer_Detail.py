"""Buyer Detail page — invoice clocks, interest schedules, reasons, and mark-paid."""

import pandas as pd
import streamlit as st

from engine.constants import DISCLAIMER, RATE_MULTIPLIER, format_inr
from engine.documents import WHATSAPP_MAX_CHARS, msefc_case_summary, reminder_text
from engine.models import BuyerResult, EngineResult, Invoice, Settings

st.title("Buyer Detail")

result: EngineResult | None = st.session_state.get("result")
settings: Settings = st.session_state["settings"]

if result is None or not result.buyers:
    st.info("No invoices loaded yet. Go to Home or Dashboard to upload a CSV or load sample data.")
    if st.button("Go to Home"):
        st.switch_page("app.py")
    st.divider()
    st.caption(DISCLAIMER)
    st.stop()

buyer_names = [b.buyer_name for b in result.buyers]
selected = st.session_state.get("selected_buyer")
default_idx = buyer_names.index(selected) if selected in buyer_names else 0

chosen_name = st.selectbox(
    "Buyer",
    options=buyer_names,
    index=default_idx,
    key="buyer_detail_selector",
)
st.session_state["selected_buyer"] = chosen_name

buyer: BuyerResult = next(b for b in result.buyers if b.buyer_name == chosen_name)

# Buyer header and priority score breakdown
st.header(buyer.buyer_name)
if buyer.buyer_gstin:
    st.caption(f"GSTIN: `{buyer.buyer_gstin}` · As-of date: **{result.as_of_date.isoformat()}**")
else:
    st.caption(f"As-of date: **{result.as_of_date.isoformat()}**")

m1, m2, m3, m4 = st.columns(4)
with m1:
    st.metric("Priority score (0–100)", f"{buyer.priority_score:.1f}")
with m2:
    st.metric("Outstanding (₹)", format_inr(buyer.outstanding))
with m3:
    st.metric("Interest accrued (₹)", format_inr(buyer.interest_total))
with m4:
    exp_label = (
        f"Yes ({', '.join(buyer.exposure_fy_labels)})"
        if buyer.exposure_active
        else "No"
    )
    st.metric("43B(h) exposure", exp_label)

with st.container(border=True):
    st.subheader(f"Recommended next action: {buyer.action_title}")
    st.write(buyer.action_detail)
    st.markdown("**Why this priority & action (audit trail):**")
    for reason in buyer.reasons:
        st.write(f"- {reason}")

st.subheader("Invoices & statutory clocks")
has_assumed_acceptance = any(ir.acceptance_assumed for ir in buyer.invoices)
if has_assumed_acceptance:
    st.caption(
        "Note: Dates marked `(assumption)` defaulted to `invoice_date` because no separate `acceptance_date` was provided."
    )

inv_table_rows = []
for ir in buyer.invoices:
    acc_display = (
        f"{ir.acceptance_date.isoformat()} (assumption)"
        if ir.acceptance_assumed
        else ir.acceptance_date.isoformat()
    )
    inv_table_rows.append(
        {
            "Invoice no": ir.invoice.invoice_no,
            "Invoice date": ir.invoice.invoice_date.isoformat(),
            "Acceptance date": acc_display,
            "Statutory due": ir.statutory_due_date.isoformat(),
            "43B(h) due": ir.agreed_due_date.isoformat(),
            "Overdue days": ir.overdue_days,
            "Outstanding (₹)": ir.outstanding,
            "Interest accrued (₹)": ir.interest_accrued,
            "Stage": f"Stage {ir.stage} — {ir.stage_label}",
        }
    )

st.dataframe(
    pd.DataFrame(inv_table_rows),
    use_container_width=True,
    hide_index=True,
    column_config={
        "Outstanding (₹)": st.column_config.NumberColumn("Outstanding (₹)", format="₹%,.2f"),
        "Interest accrued (₹)": st.column_config.NumberColumn("Interest accrued (₹)", format="₹%,.2f"),
        "Overdue days": st.column_config.NumberColumn("Overdue days", format="%d"),
    },
)

st.subheader("Month-by-month interest schedules & 43B(h) details")
annual_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
for ir in buyer.invoices:
    label = (
        f"{ir.invoice.invoice_no} — Outstanding {format_inr(ir.outstanding)} | "
        f"Interest {format_inr(ir.interest_accrued)} | Stage {ir.stage} ({ir.stage_label})"
    )
    with st.expander(label, expanded=False):
        if ir.exposure.exposed:
            st.warning(
                f"Buyer's deduction at risk for {ir.exposure.fy_label} if unpaid by 31 Mar "
                f"({format_inr(ir.exposure.amount)})."
            )
        else:
            st.info(ir.exposure.reasons[0] if ir.exposure.reasons else "No 43B(h) exposure.")

        if ir.interest_schedule:
            st.caption(
                f"Compounded monthly at {annual_pct:.2f}% p.a. "
                f"(3 × {settings.bank_rate * 100:.2f}% bank rate assumption); "
                "30-day partial-month convention."
            )
            sched_df = pd.DataFrame(ir.interest_schedule)
            st.dataframe(
                sched_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "opening": st.column_config.NumberColumn("Opening (₹)", format="₹%,.2f"),
                    "rate": st.column_config.NumberColumn("Period rate", format="%.5f"),
                    "interest": st.column_config.NumberColumn("Interest (₹)", format="₹%,.2f"),
                    "closing": st.column_config.NumberColumn("Closing (₹)", format="₹%,.2f"),
                },
            )
        else:
            st.write("No statutory interest accrued as of the selected date.")

        st.markdown("**Invoice audit reasons:**")
        for r in ir.reasons:
            st.write(f"- {r}")

st.subheader("Mark payment received")
open_invoices = [ir for ir in buyer.invoices if ir.outstanding > 0]
if not open_invoices:
    st.success("All invoices for this buyer are already marked as paid.")
else:
    inv_map = {ir.invoice.invoice_no: ir for ir in open_invoices}
    with st.form("mark_payment_form"):
        sel_inv_no = st.selectbox("Invoice", options=list(inv_map.keys()))
        chosen_ir = inv_map[sel_inv_no]
        pay_amount = st.number_input(
            f"Payment received (₹) — remaining balance {format_inr(chosen_ir.outstanding)}",
            min_value=0.01,
            max_value=float(chosen_ir.outstanding),
            value=float(chosen_ir.outstanding),
            step=1000.0,
            format="%.2f",
        )
        pay_date = st.date_input(
            "Payment date",
            value=max(settings.as_of_date, chosen_ir.invoice.invoice_date),
            min_value=chosen_ir.invoice.invoice_date,
        )
        submitted = st.form_submit_button("Record payment", type="primary")

    if submitted:
        updated_invoices: list[Invoice] = []
        for inv in st.session_state["invoices"]:
            if inv.buyer_name == buyer.buyer_name and inv.invoice_no == sel_inv_no:
                new_paid = min(inv.amount, round(inv.paid_amount + float(pay_amount), 2))
                updated_invoices.append(
                    inv.model_copy(
                        update={
                            "paid_amount": new_paid,
                            "payment_date": pay_date,
                        }
                    )
                )
            else:
                updated_invoices.append(inv)
        st.session_state["invoices"] = updated_invoices
        st.success(f"Recorded payment of {format_inr(pay_amount)} for {sel_inv_no} on {pay_date.isoformat()}.")
        st.rerun()

st.subheader("Generate reminder")
channel_choice = st.radio(
    "Reminder channel",
    options=["Email", "WhatsApp"],
    horizontal=True,
    key="reminder_channel_choice",
)
channel_key = "email" if channel_choice == "Email" else "whatsapp"
draft_text = reminder_text(buyer, settings, channel_key)

st.text_area(
    f"Rendered {channel_choice} reminder (generated from engine figures)",
    value=draft_text,
    height=260 if channel_key == "email" else 220,
    key=f"reminder_preview_{buyer.buyer_name}_{channel_key}_{len(draft_text)}",
)
if channel_key == "whatsapp":
    st.caption(f"Length: {len(draft_text)} / {WHATSAPP_MAX_CHARS} characters")

safe_buyer_slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in buyer.buyer_name).strip("_")
st.download_button(
    label=f"Download {channel_choice} reminder (.txt)",
    data=draft_text.encode("utf-8"),
    file_name=f"reminder_{safe_buyer_slug}_{channel_key}.txt",
    mime="text/plain",
)

st.subheader("MSEFC case summary")
summary_state_key = f"show_msefc_summary_{safe_buyer_slug}"
if st.button("Generate MSEFC case summary", type="primary"):
    st.session_state[summary_state_key] = True

if st.session_state.get(summary_state_key):
    summary_md = msefc_case_summary(buyer, settings)
    st.download_button(
        label="Download MSEFC case summary (.md)",
        data=summary_md.encode("utf-8"),
        file_name=f"msefc_summary_{safe_buyer_slug}.md",
        mime="text/markdown",
    )
    with st.container(border=True):
        st.markdown(summary_md)

st.divider()
st.caption(DISCLAIMER)
