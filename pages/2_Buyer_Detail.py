"""Buyer Detail page — Neo-Fintech KPIs, action card, schedules, Gmail/WhatsApp, and MSEFC summary."""

import html
import math
import re

import pandas as pd
import streamlit as st

from engine.constants import RATE_MULTIPLIER, format_inr
from engine.documents import (
    WHATSAPP_MAX_CHARS,
    compact_email_reminder,
    compact_whatsapp_reminder,
    msefc_case_summary,
    reminder_subject,
    reminder_text,
)
from engine.models import BuyerResult, EngineResult, Invoice, Settings
from services.deep_links import (
    GMAIL_MAX_URL_LENGTH,
    build_gmail_compose_url,
    build_whatsapp_url,
    normalise_whatsapp_number,
    validate_email,
    validate_external_draft,
)
from services.ui import (
    banner_html,
    format_styled_stage_cell,
    priority_ring_card_html,
    reason_pill_color,
    render_footer,
    stage_pill_html,
)

SCHEDULES_PAGE_SIZE = 12


def _render_buyer_header_and_kpis(buyer: BuyerResult, as_of_iso: str) -> None:
    """Render buyer heading, GSTIN caption, and 4-card KPI grid."""
    gstin_str = f"GSTIN: {buyer.buyer_gstin} · " if buyer.buyer_gstin else ""
    st.html(
        f'<div style="margin-bottom:0.5rem;">'
        f'<h2 style="margin:0;font-size:1.75rem;font-weight:800;color:#F5F7FA;">{html.escape(buyer.buyer_name)}</h2>'
        f'<div class="dr-mono" style="font-size:0.82rem;color:#9AA4B5;margin-top:0.2rem;">'
        f"{html.escape(gstin_str)}As-of date: {html.escape(as_of_iso)}</div></div>"
    )

    exp_label = f"Yes ({', '.join(buyer.exposure_fy_labels)})" if buyer.exposure_active else "No"
    exp_card_cls = "dr-card-crimson" if buyer.exposure_active else "dr-card-dark"

    st.html(
        f'<section class="dr-kpi-grid-4">'
        f"{priority_ring_card_html(buyer.priority_score)}"
        f'<article class="dr-card-dark">'
        f'<div class="dr-kpi-label">Outstanding (₹)</div>'
        f'<div class="dr-kpi-value">{html.escape(format_inr(buyer.outstanding))}</div></article>'
        f'<article class="dr-card-dark">'
        f'<div class="dr-kpi-label">Interest accrued (₹)</div>'
        f'<div class="dr-kpi-value">{html.escape(format_inr(buyer.interest_total))}</div></article>'
        f'<article class="{exp_card_cls}">'
        f'<div class="dr-kpi-label">43B(h) exposure</div>'
        f'<div class="dr-kpi-value" style="font-size:1.25rem;">{html.escape(exp_label)}</div></article>'
        f"</section>"
    )


def _render_recommended_action(buyer: BuyerResult) -> None:
    """Render the featured Recommended Next Action card with point-weight badges."""
    action_cls = "dr-action-card" if (buyer.highest_stage >= 3 or buyer.exposure_active) else "dr-action-card-calm"
    reason_items_html: list[str] = []
    for reason in buyer.reasons:
        pill_match = re.search(r"\(([^)]*(?:pts|bonus)[^)]*)\)", reason, flags=re.IGNORECASE)
        pill_html = ""
        if pill_match:
            bg, fg = reason_pill_color(reason)
            pill_html = (
                f'<span class="dr-pill" style="background:{bg};color:{fg};">'
                f"{html.escape(pill_match.group(1))}</span>"
            )
        reason_items_html.append(
            f'<div class="dr-reason-row"><span>• {html.escape(reason)}</span>{pill_html}</div>'
        )

    st.html(
        f'<section class="{action_cls}">'
        f'<div style="font-size:0.72rem;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#FECDD3;">Recommended next action</div>'
        f'<h3 style="margin:0.25rem 0 0.45rem 0;font-size:1.45rem;font-weight:800;color:#F5F7FA;">{html.escape(buyer.action_title)}</h3>'
        f'<p style="font-size:0.95rem;color:#E2E8F0;line-height:1.5;max-width:54rem;margin:0 0 1rem 0;">{html.escape(buyer.action_detail)}</p>'
        f'<div style="border-top:1px solid rgba(255,255,255,0.12);padding-top:0.85rem;">'
        f'<div style="font-size:0.92rem;font-weight:700;color:#F5F7FA;margin-bottom:0.4rem;">Why this priority &amp; action (audit trail):</div>'
        f"{''.join(reason_items_html)}"
        f"</div></section>"
    )


def _render_invoices_table(buyer: BuyerResult) -> None:
    """Render mobile invoice cards and sortable statutory-clocks dataframe."""
    st.subheader("Invoices & statutory clocks")
    if any(ir.acceptance_assumed for ir in buyer.invoices):
        st.caption(
            "Note: Dates marked `(assumption)` defaulted to `invoice_date` because no separate `acceptance_date` was provided."
        )

    mobile_inv_html: list[str] = ['<div class="dr-mobile-only">']
    for ir in buyer.invoices:
        mobile_inv_html.append(
            f'<div style="background:#131824;border:1px solid #232A3B;border-radius:16px;padding:0.95rem;display:flex;flex-direction:column;gap:6px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">'
            f'<span class="dr-mono" style="color:#C8F31D;font-weight:600;font-size:0.85rem;">{html.escape(ir.invoice.invoice_no)}</span>'
            f"{stage_pill_html(ir.stage, ir.stage_label)}</div>"
            f'<div style="font-size:1.1rem;font-weight:700;color:#F5F7FA;font-variant-numeric:tabular-nums;">'
            f"{html.escape(format_inr(ir.outstanding))} "
            f'<span style="font-size:0.8rem;font-weight:400;color:#9AA4B5;">(+{html.escape(format_inr(ir.interest_accrued))} int.)</span></div>'
            f'<div style="font-size:0.78rem;color:#9AA4B5;">'
            f"Inv: {html.escape(ir.invoice.invoice_date.isoformat())} · Due: {html.escape(ir.statutory_due_date.isoformat())} · {ir.overdue_days}d overdue</div>"
            f"</div>"
        )
    mobile_inv_html.append("</div>")
    st.html("".join(mobile_inv_html))

    inv_table_rows = [
        {
            "Invoice no": ir.invoice.invoice_no,
            "Invoice date": ir.invoice.invoice_date.isoformat(),
            "Acceptance date": (
                f"{ir.acceptance_date.isoformat()} (assumption)"
                if ir.acceptance_assumed
                else ir.acceptance_date.isoformat()
            ),
            "Statutory due": ir.statutory_due_date.isoformat(),
            "43B(h) due": ir.agreed_due_date.isoformat(),
            "Overdue days": ir.overdue_days,
            "Outstanding (₹)": ir.outstanding,
            "Interest accrued (₹)": ir.interest_accrued,
            "Stage": f"Stage {ir.stage} — {ir.stage_label}",
        }
        for ir in buyer.invoices
    ]

    inv_df = pd.DataFrame(inv_table_rows)
    st.dataframe(
        inv_df.style.map(format_styled_stage_cell, subset=["Stage"]),
        width="stretch",
        hide_index=True,
        column_config={
            "Outstanding (₹)": st.column_config.NumberColumn("Outstanding (₹)", format="₹%,.2f"),
            "Interest accrued (₹)": st.column_config.NumberColumn("Interest accrued (₹)", format="₹%,.2f"),
            "Overdue days": st.column_config.NumberColumn("Overdue days", format="%d"),
        },
    )


def _render_interest_schedules(buyer: BuyerResult, settings: Settings, buyer_slug: str) -> None:
    """Render month-by-month Section 16 interest schedule expanders with pagination."""
    st.subheader("Month-by-month interest schedules & 43B(h) details")
    annual_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
    invoices_slice = buyer.invoices
    if len(buyer.invoices) > SCHEDULES_PAGE_SIZE:
        total_pages = math.ceil(len(buyer.invoices) / SCHEDULES_PAGE_SIZE)
        page_num = int(
            st.number_input(
                f"Invoice schedules page (1–{total_pages})",
                min_value=1,
                max_value=total_pages,
                value=1,
                step=1,
                key=f"sched_page_{buyer_slug}",
            )
        )
        start = (page_num - 1) * SCHEDULES_PAGE_SIZE
        invoices_slice = buyer.invoices[start : start + SCHEDULES_PAGE_SIZE]

    for ir in invoices_slice:
        label = (
            f"{ir.invoice.invoice_no} — Outstanding {format_inr(ir.outstanding)} | "
            f"Interest {format_inr(ir.interest_accrued)} | Stage {ir.stage} ({ir.stage_label})"
        )
        with st.expander(label, expanded=False):
            if ir.exposure.exposed:
                st.html(
                    banner_html(
                        f"Buyer's deduction at risk for {ir.exposure.fy_label} if unpaid by 31 Mar "
                        f"({format_inr(ir.exposure.amount)}).",
                        kind="warning",
                    )
                )
            else:
                st.html(
                    banner_html(
                        ir.exposure.reasons[0] if ir.exposure.reasons else "No 43B(h) exposure.",
                        kind="info",
                    )
                )

            if ir.interest_schedule:
                st.caption(
                    f"Compounded monthly at {annual_pct:.2f}% p.a. "
                    f"(3 × {settings.bank_rate * 100:.2f}% bank rate assumption); "
                    "30-day partial-month convention."
                )
                sched_df = pd.DataFrame(ir.interest_schedule)
                st.dataframe(
                    sched_df,
                    width="stretch",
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
            for reason in ir.reasons:
                st.write(f"- {reason}")


def _render_mark_payment_form(buyer: BuyerResult, settings: Settings) -> None:
    """Render the Mark payment received form and update session invoices on submit."""
    st.subheader("Mark payment received")
    with st.container(border=True):
        open_invoices = [ir for ir in buyer.invoices if ir.outstanding > 0]
        if not open_invoices:
            st.html(banner_html("All invoices for this buyer are already marked as paid.", kind="success"))
            return

        inv_map = {ir.invoice.invoice_no: ir for ir in open_invoices}
        with st.form("mark_payment_form"):
            c_inv, c_amt, c_dt = st.columns(3)
            with c_inv:
                sel_inv_no = st.selectbox("Invoice", options=list(inv_map.keys()))
                chosen_ir = inv_map[sel_inv_no]
            with c_amt:
                pay_amount = st.number_input(
                    f"Payment received (₹) — bal {format_inr(chosen_ir.outstanding)}",
                    min_value=0.01,
                    max_value=float(chosen_ir.outstanding),
                    value=float(chosen_ir.outstanding),
                    step=1000.0,
                    format="%.2f",
                )
            with c_dt:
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


def _render_copy_and_download(
    expander_title: str,
    body_label: str,
    body_text: str,
    download_label: str,
    download_bytes: bytes,
    file_name: str,
    download_key: str,
    subject_text: str | None = None,
) -> None:
    """Shared copy-to-clipboard code view and .txt download fallback expander."""
    with st.expander(expander_title):
        if subject_text is not None:
            st.caption("Subject (click copy icon on the right):")
            st.code(subject_text, language=None)
        st.caption(f"{body_label} (click copy icon on the right):")
        st.code(body_text, language=None)
        st.download_button(
            label=download_label,
            data=download_bytes,
            file_name=file_name,
            mime="text/plain",
            key=download_key,
        )


def _render_email_tab(
    buyer: BuyerResult,
    settings: Settings,
    contact_entry: dict[str, str],
    buyer_slug: str,
    email_subj_key: str,
    email_body_key: str,
) -> None:
    """Render the Email / Open in Gmail draft workflow."""
    with st.container(border=True):
        st.html('<span class="dr-paper-marker-ta"></span>')
        email_input_key = f"buyer_email_input_{buyer_slug}"
        if email_input_key not in st.session_state:
            st.session_state[email_input_key] = contact_entry.get("email", "")

        raw_email = st.text_input(
            "Buyer email address",
            key=email_input_key,
            placeholder="accounts@buyer.in",
        )
        email_ok, email_or_err = validate_email(raw_email)
        if email_ok:
            contact_entry["email"] = email_or_err
        elif not raw_email:
            contact_entry["email"] = ""
        else:
            st.error(email_or_err)

        if st.button("Regenerate draft", key=f"regen_email_{buyer_slug}"):
            st.session_state[email_subj_key] = reminder_subject(buyer, settings)
            st.session_state[email_body_key] = reminder_text(buyer, settings, "email")
            st.rerun()

        subject_val = st.text_input("Email subject", key=email_subj_key)
        email_body_val = st.text_area(
            "Email body (editable; warm-paper preview generated from engine figures)",
            key=email_body_key,
            height=260,
        )

        _render_copy_and_download(
            expander_title="Copy subject / message & download fallback",
            body_label="Email body",
            body_text=email_body_val,
            download_label="Download Email reminder (.txt)",
            download_bytes=f"Subject: {subject_val}\n\n{email_body_val}".encode("utf-8"),
            file_name=f"reminder_{buyer_slug}_email.txt",
            download_key=f"dl_email_{buyer_slug}",
            subject_text=subject_val,
        )

        email_errors = validate_external_draft("email", raw_email, subject_val, email_body_val)
        if raw_email.strip() and not subject_val.strip():
            st.error("Email subject cannot be empty.")
        if raw_email.strip() and not email_body_val.strip():
            st.error("Email body cannot be empty.")

        gmail_url = ""
        if not email_errors:
            gmail_url = build_gmail_compose_url(email_or_err, subject_val, email_body_val)
            if len(gmail_url) > GMAIL_MAX_URL_LENGTH:
                st.warning(
                    "The full email draft exceeds 7,000 URL characters for reliable browser transfer. "
                    "Open in Gmail will pass a compact summary containing all key totals and deadlines; "
                    "use Copy or Download above for the full draft."
                )
                compact_body = compact_email_reminder(buyer, settings)
                gmail_url = build_gmail_compose_url(email_or_err, subject_val, compact_body)

        reviewed_email = st.checkbox(
            "I reviewed the recipient, amounts and dates.",
            key=f"review_email_{buyer_slug}",
        )

        if not email_errors and reviewed_email and gmail_url:
            st.link_button("Open in Gmail", gmail_url, type="primary", width="stretch")
        else:
            st.button(
                "Open in Gmail",
                disabled=True,
                width="stretch",
                key=f"disabled_gmail_{buyer_slug}",
            )
        st.caption("DuesRadar opens a prefilled Gmail draft. It does not send the email.")

        with st.expander("Gmail limitations & how this works"):
            st.markdown(
                """
- You must already be signed in to Gmail in your browser (Gmail may prompt you to choose an account).
- Browser popup/link security settings govern new-tab opening; clicking **Open in Gmail** uses an explicit link button.
- Very long URLs are shortened via a compact fallback above while preserving all totals and deadlines.
- DuesRadar cannot confirm whether the email was sent and never changes invoice or reminder status automatically.
                """
            )


def _render_whatsapp_tab(
    buyer: BuyerResult,
    settings: Settings,
    contact_entry: dict[str, str],
    buyer_slug: str,
    wa_body_key: str,
) -> None:
    """Render the WhatsApp / Open in WhatsApp draft workflow."""
    with st.container(border=True):
        st.html('<span class="dr-paper-marker-ta"></span>')
        cc_options = {
            "+91 (India)": "91",
            "+1 (US / Canada)": "1",
            "+44 (UK)": "44",
            "+971 (UAE)": "971",
            "+65 (Singapore)": "65",
            "Other (include country code in number)": "",
        }
        cc_col, num_col = st.columns([1, 2])
        with cc_col:
            cc_label = st.selectbox(
                "Country code",
                options=list(cc_options.keys()),
                index=0,
                key=f"wa_cc_{buyer_slug}",
            )
            selected_cc = cc_options[cc_label]

        wa_input_key = f"buyer_wa_input_{buyer_slug}"
        if wa_input_key not in st.session_state:
            st.session_state[wa_input_key] = contact_entry.get("whatsapp", "")

        with num_col:
            raw_wa = st.text_input(
                "Buyer WhatsApp number (enter the buyer's number, not your own)",
                key=wa_input_key,
                placeholder="98765 43210",
            )

        norm_wa = ""
        if not raw_wa:
            contact_entry["whatsapp"] = ""
        elif raw_wa.strip() or "\n" in raw_wa or "\r" in raw_wa:
            try:
                norm_wa = normalise_whatsapp_number(raw_wa, country_code=selected_cc)
                contact_entry["whatsapp"] = norm_wa
                st.caption(f"Normalised number: `+{norm_wa}` (`https://wa.me/{norm_wa}`)")
            except ValueError as exc:
                st.error(str(exc))

        c_regen, c_compact = st.columns(2)
        with c_regen:
            if st.button("Regenerate message", key=f"regen_wa_{buyer_slug}", width="stretch"):
                st.session_state[wa_body_key] = reminder_text(buyer, settings, "whatsapp")
                st.rerun()
        with c_compact:
            if st.button("Use compact summary (<900 chars)", key=f"compact_wa_{buyer_slug}", width="stretch"):
                st.session_state[wa_body_key] = compact_whatsapp_reminder(buyer, settings)
                st.rerun()

        wa_body_val = st.text_area(
            "WhatsApp message (editable; warm-paper preview, target under 900 characters)",
            key=wa_body_key,
            height=220,
        )
        st.caption(f"Length: {len(wa_body_val)} / {WHATSAPP_MAX_CHARS} characters")

        if len(wa_body_val) > WHATSAPP_MAX_CHARS:
            st.warning(
                f"WhatsApp message exceeds {WHATSAPP_MAX_CHARS} characters ({len(wa_body_val)}). "
                "Click 'Use compact summary (<900 chars)' or shorten the draft before opening WhatsApp."
            )
        elif raw_wa.strip() and not wa_body_val.strip():
            st.error("WhatsApp message cannot be empty.")

        _render_copy_and_download(
            expander_title="Copy message & download fallback",
            body_label="WhatsApp message",
            body_text=wa_body_val,
            download_label="Download WhatsApp reminder (.txt)",
            download_bytes=wa_body_val.encode("utf-8"),
            file_name=f"reminder_{buyer_slug}_whatsapp.txt",
            download_key=f"dl_wa_{buyer_slug}",
        )

        wa_errors = validate_external_draft(
            "whatsapp",
            raw_wa,
            None,
            wa_body_val,
            country_code=selected_cc,
        )

        reviewed_wa = st.checkbox(
            "I reviewed the buyer's number, amounts and dates.",
            key=f"review_wa_{buyer_slug}",
        )

        if not wa_errors and norm_wa and reviewed_wa:
            wa_url = build_whatsapp_url(norm_wa, wa_body_val)
            st.link_button("Open in WhatsApp", wa_url, type="primary", width="stretch")
        else:
            st.button(
                "Open in WhatsApp",
                disabled=True,
                width="stretch",
                key=f"disabled_wa_{buyer_slug}",
            )
        st.caption("DuesRadar opens a prefilled WhatsApp message. It does not send it.")

        with st.expander("WhatsApp limitations & how this works"):
            st.markdown(
                """
- The number must belong to an active WhatsApp account; DuesRadar cannot verify registration on WhatsApp.
- WhatsApp Web or desktop may prompt you to sign in or link a device before displaying the chat.
- DuesRadar cannot confirm whether a message was sent, delivered, or read; opening this deep link does not use the WhatsApp Business API.
- If WhatsApp fails to open on your device, copy or download the message above and paste it manually.
                """
            )


def _render_msefc_summary(buyer: BuyerResult, settings: Settings, buyer_slug: str) -> None:
    """Render the Warm Paper MSEFC case summary generator and .md download."""
    st.subheader("MSEFC case summary")
    summary_state_key = f"show_msefc_summary_{buyer_slug}"
    b_gen, b_dl = st.columns([1, 1])
    with b_gen:
        if st.button("Generate MSEFC case summary", type="primary", width="stretch"):
            st.session_state[summary_state_key] = True

    if st.session_state.get(summary_state_key):
        summary_md = msefc_case_summary(buyer, settings)
        with b_dl:
            st.download_button(
                label="Download MSEFC case summary (.md)",
                data=summary_md.encode("utf-8"),
                file_name=f"msefc_summary_{buyer_slug}.md",
                mime="text/markdown",
                width="stretch",
            )
        with st.container(border=True):
            st.html('<span class="dr-paper-marker"></span>')
            st.markdown(summary_md)


hdr_left, hdr_right = st.columns([2, 1], vertical_alignment="center")
with hdr_left:
    st.title("Buyer Detail")

result: EngineResult | None = st.session_state.get("result")
settings: Settings = st.session_state["settings"]

if result is None or not result.buyers:
    st.html(
        banner_html(
            "No invoices loaded yet. Go to Home or Dashboard to upload a CSV or load sample data.",
            kind="info",
        )
    )
    if st.button("Go to Home", type="primary"):
        st.switch_page("app.py")
    render_footer()
    st.stop()

buyer_names = [b.buyer_name for b in result.buyers]
selected = st.session_state.get("selected_buyer")
default_idx = buyer_names.index(selected) if selected in buyer_names else 0

with hdr_right:
    chosen_name = st.selectbox(
        "Switch buyer",
        options=buyer_names,
        index=default_idx,
        key="buyer_detail_selector",
        label_visibility="collapsed",
    )
st.session_state["selected_buyer"] = chosen_name

buyer: BuyerResult = next(b for b in result.buyers if b.buyer_name == chosen_name)
safe_buyer_slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in buyer.buyer_name).strip("_")

_render_buyer_header_and_kpis(buyer, result.as_of_date.isoformat())
_render_recommended_action(buyer)
_render_invoices_table(buyer)
_render_interest_schedules(buyer, settings, safe_buyer_slug)
_render_mark_payment_form(buyer, settings)

st.subheader("Send the reminder")
buyer_contacts = st.session_state.setdefault("buyer_contacts", {})
contact_entry = buyer_contacts.setdefault(
    buyer.buyer_name,
    {"email": buyer.buyer_email or "", "whatsapp": buyer.buyer_whatsapp or ""},
)
if not contact_entry.get("email") and buyer.buyer_email:
    contact_entry["email"] = buyer.buyer_email
if not contact_entry.get("whatsapp") and buyer.buyer_whatsapp:
    contact_entry["whatsapp"] = buyer.buyer_whatsapp

engine_sig = st.session_state.get("_engine_hash") or "init"
draft_sig_key = f"draft_sig_{safe_buyer_slug}"
email_subj_key = f"email_subj_{safe_buyer_slug}"
email_body_key = f"email_body_{safe_buyer_slug}"
wa_body_key = f"wa_body_{safe_buyer_slug}"

if st.session_state.get(draft_sig_key) != engine_sig:
    st.session_state[email_subj_key] = reminder_subject(buyer, settings)
    st.session_state[email_body_key] = reminder_text(buyer, settings, "email")
    st.session_state[wa_body_key] = reminder_text(buyer, settings, "whatsapp")
    st.session_state[draft_sig_key] = engine_sig

tab_email, tab_wa = st.tabs(["Email", "WhatsApp"])
with tab_email:
    _render_email_tab(buyer, settings, contact_entry, safe_buyer_slug, email_subj_key, email_body_key)
with tab_wa:
    _render_whatsapp_tab(buyer, settings, contact_entry, safe_buyer_slug, wa_body_key)

_render_msefc_summary(buyer, settings, safe_buyer_slug)
render_footer()
