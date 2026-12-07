"""Settings page — as-of date, RBI bank rate assumption, and supplier profile."""

from datetime import date
import streamlit as st

from engine.constants import DEFAULT_BANK_RATE, DISCLAIMER, RATE_MULTIPLIER
from engine.models import Settings

st.title("Settings & Supplier Profile")
st.write("Adjust calculation parameters or supplier details. Every ledger figure and recommendation updates immediately.")

current: Settings = st.session_state["settings"]

col1, col2 = st.columns(2)

with col1:
    st.subheader("Calculation parameters")
    as_of_date = st.date_input(
        "As-of date",
        value=current.as_of_date,
        help="All overdue days, interest accruals, 43B(h) flags, and actions are computed as of this date.",
    )
    bank_rate_pct = st.number_input(
        "RBI Bank Rate (% p.a.) (assumption)",
        min_value=0.0,
        max_value=25.0,
        value=round(current.bank_rate * 100.0, 2),
        step=0.25,
        format="%.2f",
        help="Statutory Section 16 interest is compounded monthly at 3 × RBI bank rate.",
    )
    st.caption(
        f"Assumption. Confirm the current bank rate on rbi.org.in. "
        f"Effective statutory interest rate = **3 × {bank_rate_pct:.2f}% = {bank_rate_pct * RATE_MULTIPLIER:.2f}% p.a.**"
    )

with col2:
    st.subheader("Supplier profile (Udyam / 43B(h) eligibility)")
    supplier_name = st.text_input(
        "Supplier name",
        value=current.supplier_name,
    )
    classifications = ["Micro", "Small", "Medium"]
    supplier_classification = st.selectbox(
        "Udyam enterprise classification",
        options=classifications,
        index=classifications.index(current.supplier_classification),
        help="Section 43B(h) applies only to Micro and Small enterprises, not Medium enterprises.",
    )
    supplier_is_trader = st.checkbox(
        "Supplier is a trader (wholesale / retail)",
        value=current.supplier_is_trader,
        help="Section 43B(h) applies to manufacturers and service providers only, not traders.",
    )
    udyam_registered = st.checkbox(
        "Supplier holds valid Udyam registration",
        value=current.udyam_registered,
        help="MSEFC filing on Samadhaan and Section 43B(h) require valid Udyam registration.",
    )
    udyam_no = st.text_input(
        "Udyam registration number (optional)",
        value=current.udyam_no or "",
    )

new_name = " ".join(supplier_name.strip().split()) or current.supplier_name
updated_settings = Settings(
    as_of_date=as_of_date,
    bank_rate=round(bank_rate_pct / 100.0, 6),
    supplier_name=new_name,
    supplier_classification=supplier_classification,  # type: ignore[arg-type]
    supplier_is_trader=supplier_is_trader,
    udyam_registered=udyam_registered,
    udyam_no=udyam_no.strip() or None,
)

if updated_settings != current:
    st.session_state["settings"] = updated_settings
    st.rerun()

if st.button("Reset to sample defaults"):
    profile = st.session_state.get("profile", {})
    st.session_state["settings"] = Settings(
        as_of_date=date(2026, 12, 8),
        bank_rate=DEFAULT_BANK_RATE,
        supplier_name=profile.get("supplier_name", "Patil Precision Works"),
        supplier_classification=profile.get("classification", "Small"),
        supplier_is_trader=bool(profile.get("is_trader", False)),
        udyam_registered=bool(profile.get("udyam_registered", True)),
        udyam_no=profile.get("udyam_no", "UDYAM-MH-00-0000000"),
    )
    st.rerun()

st.divider()
st.caption(DISCLAIMER)
