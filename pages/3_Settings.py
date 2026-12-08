"""Settings page — Neo-Fintech calculation parameters and supplier profile."""

from datetime import date

import streamlit as st

from engine.constants import DEFAULT_BANK_RATE, RATE_MULTIPLIER
from engine.models import Settings
from services.state import init_and_sync_state
from services.ui import render_footer

init_and_sync_state()

hdr_left, hdr_right = st.columns([3, 1], vertical_alignment="center")
with hdr_left:
    st.title("Settings & Supplier Profile")
    st.html(
        '<p style="color:#9AA4B5;margin-top:-0.35rem;">'
        "Adjust calculation parameters or supplier details. Every ledger figure and recommendation updates immediately."
        "</p>"
    )
with hdr_right:
    st.html(
        '<div style="display:flex;justify-content:flex-end;">'
        '<span class="dr-pill" style="background:#243004;color:#E0FF66;border:1px solid rgba(200,243,29,0.4);padding:6px 14px;">'
        "✓ Recalculated live</span></div>"
    )

current: Settings = st.session_state["settings"]

col1, col2 = st.columns(2, gap="large")

with col1:
    with st.container(border=True):
        st.header("Calculation parameters")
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
        effective_pct = bank_rate_pct * RATE_MULTIPLIER
        st.html(
            f'<div style="background:#1A2030;border:1px solid #232A3B;border-radius:14px;padding:0.9rem 1rem;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;margin-top:0.35rem;">'
            f'<span style="font-size:0.85rem;color:#9AA4B5;">'
            f'Assumption. Confirm the current bank rate on <span class="dr-mono" style="color:#F5F7FA;">rbi.org.in</span>. Effective statutory interest rate = 3 × {bank_rate_pct:.2f}% ='
            f"</span>"
            f'<span class="dr-pill" style="background:#C8F31D;color:#0A0D14;font-weight:800;font-size:0.88rem;padding:5px 12px;">'
            f"{effective_pct:.2f}% p.a.</span></div>"
        )

with col2:
    with st.container(border=True):
        st.header("Supplier profile (Udyam / 43B(h) eligibility)")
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
    init_and_sync_state()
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
    init_and_sync_state()
    st.rerun()

render_footer()
