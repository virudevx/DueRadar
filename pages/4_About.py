"""About DuesRadar — Neo-Fintech stat tiles, legal basis, data handling, and disclaimer."""

import html

import streamlit as st

from engine.constants import (
    APPEAL_DEPOSIT_PCT,
    DAYS_NO_AGREEMENT,
    DAYS_STATUTORY,
    DEFAULT_BANK_RATE,
    DISCLAIMER,
    MSEFC_DECISION_DAYS,
    PARTIAL_MONTH_DAYS,
    RATE_MULTIPLIER,
)
from services.ui import banner_html, render_footer, stage_pill_html

st.title("About DuesRadar")
st.markdown(
    '<p style="color:#9AA4B5;font-size:1rem;max-width:52rem;margin-top:-0.35rem;">'
    "DuesRadar is a deterministic delayed-payment recovery copilot for Indian micro and small suppliers. "
    "Every calculation, priority score, action recommendation, and draft notice is driven by auditable rules."
    "</p>",
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <section class="dr-kpi-grid-4">
        <article class="dr-card-periwinkle">
            <div style="font-size:0.72rem;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#111111;opacity:0.85;">Payment window</div>
            <div style="margin-top:0.5rem;">
                <div style="font-size:2.4rem;font-weight:800;line-height:1;color:#111111;">{DAYS_STATUTORY} days</div>
                <div style="font-size:0.84rem;margin-top:0.45rem;color:#111111;">Statutory payment window (Sections 15/16 MSMED Act 2006)</div>
            </div>
        </article>
        <article class="dr-card-hero">
            <div class="dr-kpi-label">Interest rate</div>
            <div style="margin-top:0.5rem;">
                <div class="dr-kpi-value" style="margin:0;">{RATE_MULTIPLIER}×</div>
                <div class="dr-kpi-sub" style="margin-top:0.45rem;">RBI bank rate compound interest, monthly rests (Section 16)</div>
            </div>
        </article>
        <article class="dr-card-dark">
            <div class="dr-kpi-label">Resolution</div>
            <div style="margin-top:0.5rem;">
                <div class="dr-kpi-value" style="font-size:2.4rem;margin:0;">{MSEFC_DECISION_DAYS} days</div>
                <div class="dr-kpi-sub" style="margin-top:0.45rem;">MSEFC decision timeline (Sections 18 &amp; 19)</div>
            </div>
        </article>
        <article class="dr-card-crimson">
            <div class="dr-kpi-label">Appeal rule</div>
            <div style="margin-top:0.5rem;">
                <div class="dr-kpi-value" style="font-size:2.4rem;margin:0;">{APPEAL_DEPOSIT_PCT}%</div>
                <div class="dr-kpi-sub" style="margin-top:0.45rem;">Mandatory appeal deposit required from buyer</div>
            </div>
        </article>
    </section>
    """,
    unsafe_allow_html=True,
)

with st.expander("1. Legal basis & statutory constants", expanded=True):
    st.markdown(
        f"""
- **Statutory 45-day payment window (Section 15 / 16, MSMED Act 2006):** Payment becomes overdue after **{DAYS_STATUTORY} days** from the date of acceptance (or deemed acceptance) of goods or services *(Source: MSME Samadhaan portal)*.
- **Compound interest with monthly rests (Section 16, MSMED Act 2006):** Buyers owe compound interest with monthly rests at **{RATE_MULTIPLIER} × RBI bank rate** starting from the day after the statutory due date. The default RBI bank rate in Settings is **{DEFAULT_BANK_RATE * 100:.2f}% p.a.** (**{DEFAULT_BANK_RATE * RATE_MULTIPLIER * 100:.2f}% p.a.** statutory rate), labelled as an assumption — always confirm the current rate on `rbi.org.in`.
- **Section 43B(h) tax-deduction rule (Income-tax Act):** Applies only to **Micro and Small manufacturers and service providers with valid Udyam registration** (not Medium enterprises or traders). The buyer's payment deadline is the agreed credit period capped at **{DAYS_STATUTORY} days** when a written agreement exists, or **{DAYS_NO_AGREEMENT} days** when there is no written agreement. If unpaid past that deadline and still unpaid on **31 March**, the buyer's expense deduction is disallowed in the accrual year and allowed only in the year actually paid (without "pay before ITR due date" relief). From 1 April 2026, this payment-basis rule sits in **Section 37 of the Income-tax Act, 2025** with substance unchanged.
- **MSEFC reference & appeal deposit (Sections 18 & 19, MSMED Act 2006):** Any Micro or Small enterprise with valid Udyam registration can file a delayed-payment reference with its State's MSE Facilitation Council via the **MSME Samadhaan** portal. The Council must decide within **{MSEFC_DECISION_DAYS} days**, and a buyer appealing an MSEFC award must deposit **{APPEAL_DEPOSIT_PCT}%** of the award amount.
        """
    )

with st.expander("2. Calculation method & documented assumptions", expanded=True):
    st.markdown(
        f"""
1. **Acceptance date fallback:** When `acceptance_date` is blank, DuesRadar assumes `acceptance_date = invoice_date` and labels the invoice with `(assumption)`.
2. **Interest convention:** Annual rate `r = {RATE_MULTIPLIER} × bank_rate`; monthly rate `m = r / 12`. Interest runs from `statutory_due_date + 1 day` through `min(as_of_date, payment_date)` inclusive. Full monthly rests are 30-day blocks (`total_days // {PARTIAL_MONTH_DAYS}`, capped at 60 months), compounding `balance = principal × (1 + m)^n`. Remaining days `d` accrue simple interest `balance × m × d / {PARTIAL_MONTH_DAYS}`. Intermediate balances remain unrounded; final totals are rounded to 2 decimals.
3. **Partial payments:** When a partial payment is recorded on `payment_date` after the statutory due date, interest runs on full invoice amount through `payment_date` and on the remaining principal from `payment_date + 1 day` to `as_of_date`. Full payment stops further interest accrual from `payment_date`.
4. **Buyer priority score (0–100):** `40%` normalised outstanding (`buyer / max buyer`), `30%` oldest overdue days (capped at 180), `20%` share of total accrued interest, plus `10` bonus points if Section 43B(h) exposure is active.
5. **Recommended-action rules:** Consolidates into one statement when `>= 3` invoices are at Stage `>= 2`; recommends MSEFC Samadhaan filing when Stage 4 and Udyam-registered (or `"Register on Udyam first"` otherwise); softens by one stage if the buyer made any payment within the last 30 days.
        """
    )
    st.markdown(
        f"""
        <div style="display:flex;flex-wrap:wrap;gap:8px;padding-top:0.5rem;border-top:1px solid #232A3B;">
            {stage_pill_html(0, "Not due (0 days)")}
            {stage_pill_html(1, "Just due (1–15 days)")}
            {stage_pill_html(2, "Overdue (16–45 days)")}
            {stage_pill_html(3, "Seriously overdue (46–90 days)")}
            {stage_pill_html(4, "Escalate (>= 91 days or unresponsive)")}
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown(
    banner_html(
        "Uploaded invoice CSV files, contact details, and payment updates live only in your browser session memory. "
        "Nothing is written to disk, stored in a database, or transmitted to third-party servers.",
        kind="info",
        title="3. Data handling & privacy",
    ),
    unsafe_allow_html=True,
)

st.markdown(
    banner_html(
        DISCLAIMER,
        kind="warning",
        title="4. Disclaimer",
    ),
    unsafe_allow_html=True,
)

render_footer()
