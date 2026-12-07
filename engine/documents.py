"""Pure string builders for Email/WhatsApp reminders and MSEFC case summaries."""

from datetime import date, timedelta
from typing import Literal, Optional

from engine.constants import (
    APPEAL_DEPOSIT_PCT,
    DISCLAIMER,
    MSEFC_DECISION_DAYS,
    PARTIAL_MONTH_DAYS,
    RATE_MULTIPLIER,
    RECENT_PAYMENT_SOFTEN_DAYS,
    format_inr,
)
from engine.models import BuyerResult, InvoiceResult, Settings

WHATSAPP_MAX_CHARS = 900


def _effective_stage(buyer_result: BuyerResult, settings: Settings) -> int:
    """Resolve the reminder stage, respecting recent-payment softening when present."""
    has_recent_payment = any(
        inv.invoice.paid_amount > 0
        and inv.invoice.payment_date is not None
        and 0 <= (settings.as_of_date - inv.invoice.payment_date).days <= RECENT_PAYMENT_SOFTEN_DAYS
        for inv in buyer_result.invoices
    )
    if has_recent_payment and buyer_result.highest_stage > 0:
        return buyer_result.effective_stage
    if buyer_result.effective_stage > 0:
        return buyer_result.effective_stage
    return buyer_result.highest_stage


def _open_invoices(buyer_result: BuyerResult) -> list[InvoiceResult]:
    """Return invoices with unpaid principal or unpaid interest relevance."""
    open_list = [ir for ir in buyer_result.invoices if ir.outstanding > 0]
    return open_list if open_list else list(buyer_result.invoices)


def _daily_accrual(outstanding: float, bank_rate: float) -> float:
    """Compute approximate daily statutory accrual at 3 x bank_rate."""
    monthly_rate = (bank_rate * RATE_MULTIPLIER) / 12.0
    return round(outstanding * monthly_rate / PARTIAL_MONTH_DAYS, 2)


def _email_invoice_table(invoices: list[InvoiceResult], include_interest: bool) -> str:
    """Build a crisp text table of invoices for email reminders."""
    lines: list[str] = []
    if include_interest:
        lines.append("Invoice No | Invoice Date | Statutory Due | Outstanding | Section 16 Interest")
        lines.append("-" * 78)
        for ir in invoices:
            lines.append(
                f"{ir.invoice.invoice_no} | {ir.invoice.invoice_date.isoformat()} | "
                f"{ir.statutory_due_date.isoformat()} | {format_inr(ir.outstanding)} | "
                f"{format_inr(ir.interest_accrued)}"
            )
    else:
        lines.append("Invoice No | Invoice Date | Statutory Due | Outstanding")
        lines.append("-" * 58)
        for ir in invoices:
            lines.append(
                f"{ir.invoice.invoice_no} | {ir.invoice.invoice_date.isoformat()} | "
                f"{ir.statutory_due_date.isoformat()} | {format_inr(ir.outstanding)}"
            )
    return "\n".join(lines)


def _whatsapp_invoice_lines(
    invoices: list[InvoiceResult],
    include_interest: bool,
    compact_dates: bool = False,
) -> list[str]:
    """Build compact per-invoice summary lines for WhatsApp reminders."""
    lines: list[str] = []
    for ir in invoices:
        inv_dt = (
            ir.invoice.invoice_date.strftime("%d/%m")
            if compact_dates
            else ir.invoice.invoice_date.isoformat()
        )
        due_dt = (
            ir.statutory_due_date.strftime("%d/%m")
            if compact_dates
            else ir.statutory_due_date.isoformat()
        )
        if include_interest:
            lines.append(
                f"- {ir.invoice.invoice_no} ({inv_dt}, due {due_dt}): "
                f"Bal {format_inr(ir.outstanding)}, Int {format_inr(ir.interest_accrued)}"
            )
        else:
            lines.append(
                f"- {ir.invoice.invoice_no} ({inv_dt}, due {due_dt}): "
                f"Bal {format_inr(ir.outstanding)}"
            )
    return lines


def _build_email_reminder(buyer_result: BuyerResult, settings: Settings, stg: int) -> str:
    """Render full email reminder text matching the buyer's recovery stage."""
    invoices = _open_invoices(buyer_result)
    total_claim = round(buyer_result.outstanding + buyer_result.interest_total, 2)
    annual_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
    as_of_str = settings.as_of_date.isoformat()

    if stg == 0:
        subject = f"Account Summary — Upcoming Invoice Schedule ({settings.supplier_name})"
        body = (
            f"Subject: {subject}\n\n"
            f"Dear {buyer_result.buyer_name} Accounts Team,\n\n"
            f"Please find below the current statement of invoices from {settings.supplier_name} "
            f"as of {as_of_str}.\n\n"
            f"{_email_invoice_table(invoices, include_interest=False)}\n\n"
            f"Total Principal Outstanding: {format_inr(buyer_result.outstanding)}\n\n"
            f"Thank you for your continued business. Kindly schedule payment before the due dates above.\n\n"
            f"Regards,\n{settings.supplier_name}\n\n{DISCLAIMER}"
        )
        return body

    if stg == 1:
        # Stage 1: gentle — courteous nudge, NO interest mention
        subject = f"Gentle Payment Reminder — {settings.supplier_name}"
        body = (
            f"Subject: {subject}\n\n"
            f"Dear {buyer_result.buyer_name} Accounts Team,\n\n"
            f"We hope you are doing well. This is a courteous reminder regarding the following invoice(s) "
            f"from {settings.supplier_name} that have recently crossed their due date as of {as_of_str}:\n\n"
            f"{_email_invoice_table(invoices, include_interest=False)}\n\n"
            f"Total Amount Due: {format_inr(buyer_result.outstanding)}\n\n"
            f"We would appreciate it if you could share the payment remittance details at your convenience.\n\n"
            f"Warm regards,\n{settings.supplier_name}\n\n{DISCLAIMER}"
        )
        return body

    if stg == 2:
        subject = f"Firm Payment Notice — Overdue Invoices & Section 16 Interest ({settings.supplier_name})"
        body = (
            f"Subject: {subject}\n\n"
            f"Dear {buyer_result.buyer_name} Accounts Team,\n\n"
            f"Despite earlier follow-ups, the following invoices from {settings.supplier_name} remain unpaid "
            f"beyond the 45-day statutory window as of {as_of_str}:\n\n"
            f"{_email_invoice_table(invoices, include_interest=True)}\n\n"
            f"Please note that statutory compound interest under Section 16 of the MSMED Act is accruing "
            f"at {annual_pct:.2f}% p.a. (3 × {settings.bank_rate * 100:.2f}% RBI bank rate assumption). "
            f"Statutory interest accrued to date stands at {format_inr(buyer_result.interest_total)}.\n\n"
            f"Principal Outstanding: {format_inr(buyer_result.outstanding)}\n"
            f"Statutory Interest Accrued: {format_inr(buyer_result.interest_total)}\n"
            f"Total Claim as of {as_of_str}: {format_inr(total_claim)}\n\n"
            f"Kindly clear the overdue principal and accrued interest within 7 days.\n\n"
            f"Regards,\n{settings.supplier_name}\n\n{DISCLAIMER}"
        )
        return body

    if stg == 3:
        daily = _daily_accrual(buyer_result.outstanding, settings.bank_rate)
        exposure_para = ""
        if buyer_result.exposure_active:
            fy_list = ", ".join(buyer_result.exposure_fy_labels)
            exposure_para = (
                f"\nFurthermore, please note that under Section 43B(h) of the Income-tax Act, "
                f"your income-tax deduction for {format_inr(buyer_result.exposure_amount)} ({fy_list}) "
                f"is at risk if unpaid by 31 March of the relevant financial year.\n"
            )
        subject = f"FINAL NOTICE — Overdue MSME Dues & Interest ({settings.supplier_name})"
        body = (
            f"Subject: {subject}\n\n"
            f"Dear {buyer_result.buyer_name} Management & Accounts Team,\n\n"
            f"This is a final notice for seriously overdue payments owed to {settings.supplier_name} "
            f"as of {as_of_str}:\n\n"
            f"{_email_invoice_table(invoices, include_interest=True)}\n\n"
            f"Statutory interest accrued under Section 16 of the MSMED Act is "
            f"{format_inr(buyer_result.interest_total)}, with ongoing daily accrual of approximately "
            f"{format_inr(daily)}/day at {annual_pct:.2f}% p.a. (3 × {settings.bank_rate * 100:.2f}%).\n"
            f"{exposure_para}\n"
            f"Principal Outstanding: {format_inr(buyer_result.outstanding)}\n"
            f"Statutory Interest Accrued: {format_inr(buyer_result.interest_total)}\n"
            f"Total Claim as of {as_of_str}: {format_inr(total_claim)}\n\n"
            f"Please remit payment immediately to avoid escalation to the MSE Facilitation Council.\n\n"
            f"Sincerely,\n{settings.supplier_name}\n\n{DISCLAIMER}"
        )
        return body

    # Stage 4: MSEFC pre-filing notice
    exposure_para = ""
    if buyer_result.exposure_active:
        fy_list = ", ".join(buyer_result.exposure_fy_labels)
        exposure_para = (
            f"In addition, under Section 43B(h) of the Income-tax Act, your deduction of "
            f"{format_inr(buyer_result.exposure_amount)} ({fy_list}) is at risk if unpaid by 31 March.\n\n"
        )
    udyam_line = (
        f"Supplier Udyam Registration: {settings.udyam_no or 'Registered'}.\n\n"
        if settings.udyam_registered
        else "Supplier Udyam Registration: Registration required prior to Samadhaan filing.\n\n"
    )
    subject = f"PRE-FILING NOTICE (MSEFC / MSME Samadhaan) — {settings.supplier_name}"
    body = (
        f"Subject: {subject}\n\n"
        f"Dear {buyer_result.buyer_name} Management & Accounts Team,\n\n"
        f"The following invoices owed to {settings.supplier_name} remain critically overdue as of {as_of_str}:\n\n"
        f"{_email_invoice_table(invoices, include_interest=True)}\n\n"
        f"Principal Outstanding: {format_inr(buyer_result.outstanding)}\n"
        f"Section 16 Statutory Interest Accrued: {format_inr(buyer_result.interest_total)}\n"
        f"Total Claim as of {as_of_str}: {format_inr(total_claim)}\n\n"
        f"{udyam_line}"
        f"Unless full payment is received within 7 days, we intend to file a formal reference with the "
        f"MSE Facilitation Council through the MSME Samadhaan portal. Under the MSMED Act, the Council "
        f"decides references within {MSEFC_DECISION_DAYS} days, and any appeal against an award requires "
        f"a mandatory {APPEAL_DEPOSIT_PCT}% deposit of the awarded amount.\n\n"
        f"{exposure_para}"
        f"Yours faithfully,\n{settings.supplier_name}\n\n{DISCLAIMER}"
    )
    return body


def _build_whatsapp_reminder(buyer_result: BuyerResult, settings: Settings, stg: int) -> str:
    """Render concise WhatsApp reminder strictly under 900 characters."""
    invoices = _open_invoices(buyer_result)
    total_claim = round(buyer_result.outstanding + buyer_result.interest_total, 2)
    daily = _daily_accrual(buyer_result.outstanding, settings.bank_rate)
    annual_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
    as_of_str = settings.as_of_date.isoformat()

    def compose(compact_dates: bool, include_disclaimer: bool) -> str:
        include_int = stg >= 2
        inv_block = "\n".join(
            _whatsapp_invoice_lines(invoices, include_interest=include_int, compact_dates=compact_dates)
        )
        if stg == 0:
            header = f"Hi {buyer_result.buyer_name}, account update from {settings.supplier_name} (as of {as_of_str}):"
            footer = f"Total: {format_inr(buyer_result.outstanding)}. Kindly schedule payment by due dates."
        elif stg == 1:
            header = f"Hi {buyer_result.buyer_name}, gentle reminder from {settings.supplier_name} (as of {as_of_str}):"
            footer = f"Total due: {format_inr(buyer_result.outstanding)}. Please share payment update."
        elif stg == 2:
            header = f"{buyer_result.buyer_name} — Firm notice from {settings.supplier_name} ({as_of_str}):"
            footer = (
                f"Sec 16 MSMED Act statutory interest accruing: {format_inr(buyer_result.interest_total)} to date.\n"
                f"Total claim: {format_inr(total_claim)} (Prin {format_inr(buyer_result.outstanding)}). Please pay within 7 days."
            )
        elif stg == 3:
            header = f"{buyer_result.buyer_name} — FINAL NOTICE from {settings.supplier_name} ({as_of_str}):"
            exp_note = ""
            if buyer_result.exposure_active:
                fy_list = ", ".join(buyer_result.exposure_fy_labels)
                exp_note = (
                    f" Under Sec 43B(h) of the Income-tax Act, your deduction ({fy_list}) "
                    f"is at risk if unpaid by 31 March."
                )
            footer = (
                f"Sec 16 interest: {format_inr(buyer_result.interest_total)} (+{format_inr(daily)}/day at {annual_pct:.2f}%)."
                f"{exp_note}\n"
                f"Total claim: {format_inr(total_claim)}. Please settle urgently."
            )
        else:
            header = f"{buyer_result.buyer_name} — MSEFC PRE-FILING NOTICE from {settings.supplier_name} ({as_of_str}):"
            exp_note = ""
            if buyer_result.exposure_active:
                fy_list = ", ".join(buyer_result.exposure_fy_labels)
                exp_note = f" Sec 43B(h) deduction ({fy_list}) at risk if unpaid by 31 Mar."
            footer = (
                f"Total claim: {format_inr(total_claim)} (Prin {format_inr(buyer_result.outstanding)}, "
                f"Int {format_inr(buyer_result.interest_total)}).\n"
                f"If unpaid in 7 days, we will file with the MSE Facilitation Council on MSME Samadhaan "
                f"(decides within {MSEFC_DECISION_DAYS} days; appeal requires {APPEAL_DEPOSIT_PCT}% deposit).{exp_note}"
            )

        parts = [header, inv_block, footer]
        if include_disclaimer:
            parts.append("Info only, not legal/tax advice; verify with a CA.")
        return "\n".join(parts)

    candidate = compose(compact_dates=False, include_disclaimer=True)
    if len(candidate) < WHATSAPP_MAX_CHARS:
        return candidate

    candidate = compose(compact_dates=True, include_disclaimer=True)
    if len(candidate) < WHATSAPP_MAX_CHARS:
        return candidate

    candidate = compose(compact_dates=True, include_disclaimer=False)
    if len(candidate) < WHATSAPP_MAX_CHARS:
        return candidate

    return compact_whatsapp_reminder(buyer_result, settings)


def compact_whatsapp_reminder(buyer_result: BuyerResult, settings: Settings) -> str:
    """Build a compact (<900 char) WhatsApp summary without cutting amounts or sentences."""
    stg = _effective_stage(buyer_result, settings)
    invoices = sorted(
        _open_invoices(buyer_result),
        key=lambda ir: (-ir.overdue_days, -ir.outstanding, ir.invoice.invoice_no),
    )
    total_claim = round(buyer_result.outstanding + buyer_result.interest_total, 2)
    as_of_str = settings.as_of_date.isoformat()

    if stg == 0:
        header = f"Hi {buyer_result.buyer_name}, update from {settings.supplier_name} ({as_of_str}):"
        footer = f"Principal: {format_inr(buyer_result.outstanding)}. Please schedule payment by due dates."
    elif stg == 1:
        header = f"Hi {buyer_result.buyer_name}, gentle reminder from {settings.supplier_name} ({as_of_str}):"
        footer = f"Total due: {format_inr(buyer_result.outstanding)}. Please share remittance details."
    elif stg == 2:
        header = f"{buyer_result.buyer_name} — Firm notice from {settings.supplier_name} ({as_of_str}):"
        footer = (
            f"Sec 16 interest accruing: {format_inr(buyer_result.interest_total)}. "
            f"Total claim: {format_inr(total_claim)} (Prin {format_inr(buyer_result.outstanding)}). Pay within 7 days."
        )
    elif stg == 3:
        header = f"{buyer_result.buyer_name} — FINAL NOTICE from {settings.supplier_name} ({as_of_str}):"
        exp_note = (
            f" Sec 43B(h) ({', '.join(buyer_result.exposure_fy_labels)}) at risk if unpaid by 31 Mar."
            if buyer_result.exposure_active
            else ""
        )
        footer = (
            f"Prin {format_inr(buyer_result.outstanding)}, Sec 16 Int {format_inr(buyer_result.interest_total)}, "
            f"Total claim {format_inr(total_claim)}.{exp_note} Settle urgently."
        )
    else:
        header = f"{buyer_result.buyer_name} — MSEFC PRE-FILING NOTICE from {settings.supplier_name} ({as_of_str}):"
        footer = (
            f"Prin {format_inr(buyer_result.outstanding)}, Int {format_inr(buyer_result.interest_total)}, "
            f"Total {format_inr(total_claim)}. If unpaid in 7 days, we will file with MSEFC on MSME Samadhaan "
            f"({MSEFC_DECISION_DAYS}d decision; {APPEAL_DEPOSIT_PCT}% appeal deposit)."
        )

    disclaimer_short = "Info only, not legal/tax advice."
    include_int = stg >= 2

    # Try adding top key invoices one by one while staying strictly < 900 chars.
    for max_items in range(min(len(invoices), 4), 0, -1):
        shown = invoices[:max_items]
        extra = len(invoices) - max_items
        inv_lines = _whatsapp_invoice_lines(shown, include_interest=include_int, compact_dates=True)
        if extra > 0:
            inv_lines.append(f"+ {extra} more invoice(s) (see downloadable statement).")
        candidate = "\n".join([header, *inv_lines, footer, disclaimer_short])
        if len(candidate) < WHATSAPP_MAX_CHARS:
            return candidate

    summary_line = f"{len(invoices)} open invoice(s) listed in full statement."
    candidate = "\n".join([header, summary_line, footer, disclaimer_short])
    if len(candidate) < WHATSAPP_MAX_CHARS:
        return candidate
    return "\n".join([header, summary_line, footer])


def compact_email_reminder(buyer_result: BuyerResult, settings: Settings) -> str:
    """Build a compact email draft (<7,000 URL chars) preserving totals, key invoices, and deadline."""
    stg = _effective_stage(buyer_result, settings)
    invoices = sorted(
        _open_invoices(buyer_result),
        key=lambda ir: (-ir.overdue_days, -ir.outstanding, ir.invoice.invoice_no),
    )
    total_claim = round(buyer_result.outstanding + buyer_result.interest_total, 2)
    as_of_str = settings.as_of_date.isoformat()
    key_invs = invoices[:5]
    remaining = len(invoices) - len(key_invs)

    lines = [
        f"Dear {buyer_result.buyer_name} Accounts Team,",
        "",
        f"Summary of overdue/open dues to {settings.supplier_name} as of {as_of_str} ({len(invoices)} invoice(s)):",
    ]
    for ir in key_invs:
        if stg >= 2:
            lines.append(
                f"- {ir.invoice.invoice_no} (Due {ir.statutory_due_date.isoformat()}): "
                f"Principal {format_inr(ir.outstanding)}, Interest {format_inr(ir.interest_accrued)}"
            )
        else:
            lines.append(
                f"- {ir.invoice.invoice_no} (Due {ir.statutory_due_date.isoformat()}): "
                f"Principal {format_inr(ir.outstanding)}"
            )
    if remaining > 0:
        lines.append(f"... plus {remaining} additional invoice(s) in the downloadable full statement.")

    lines.append("")
    lines.append(f"Total Principal Outstanding: {format_inr(buyer_result.outstanding)}")
    if stg >= 2:
        lines.append(f"Section 16 Statutory Interest Accrued: {format_inr(buyer_result.interest_total)}")
        lines.append(f"Total Claim: {format_inr(total_claim)}")

    if stg == 0:
        lines.append("Action: Kindly schedule payment ahead of the statutory due dates above.")
    elif stg == 1:
        lines.append("Action: Gentle reminder — please share remittance details at your earliest convenience.")
    elif stg == 2:
        lines.append("Action: Please clear overdue principal and Section 16 statutory interest within 7 days.")
    elif stg == 3:
        exp_note = (
            f" Under Section 43B(h), deduction for {', '.join(buyer_result.exposure_fy_labels)} is at risk if unpaid by 31 March."
            if buyer_result.exposure_active
            else ""
        )
        lines.append(f"Action: Final notice — please settle immediately.{exp_note}")
    else:
        lines.append(
            f"Action: Pre-filing notice — unless paid within 7 days, we will file with the MSE Facilitation Council "
            f"via MSME Samadhaan ({MSEFC_DECISION_DAYS}-day decision; {APPEAL_DEPOSIT_PCT}% appeal deposit)."
        )

    lines.extend(["", f"Regards,\n{settings.supplier_name}", "", DISCLAIMER])
    return "\n".join(lines)


def reminder_subject(buyer_result: BuyerResult, settings: Settings) -> str:
    """Generate a deterministic email subject line from the buyer's recovery stage."""
    stg = _effective_stage(buyer_result, settings)
    open_invs = _open_invoices(buyer_result)
    count = len(open_invs)
    total_claim = round(buyer_result.outstanding + buyer_result.interest_total, 2)

    if stg == 0:
        return "No email action recommended"

    if stg == 1:
        if count > 3:
            return (
                f"Payment reminder: {count} outstanding invoices worth "
                f"{format_inr(buyer_result.outstanding)}"
            )
        inv_list = ", ".join(ir.invoice.invoice_no for ir in open_invs)
        return f"Payment reminder: Invoice {inv_list}"

    if stg == 2:
        if count > 3:
            return (
                f"Payment follow-up: {count} outstanding invoices worth "
                f"{format_inr(buyer_result.outstanding)}"
            )
        return f"Payment follow-up: Outstanding invoices worth {format_inr(buyer_result.outstanding)}"

    if stg == 3:
        if count > 3:
            return (
                f"Final payment reminder: {count} invoices "
                f"({format_inr(total_claim)} total claim)"
            )
        return f"Final payment reminder: {format_inr(total_claim)} outstanding"

    if count > 3:
        return (
            f"Pre-filing notice: {count} invoices ({format_inr(buyer_result.outstanding)}) "
            f"due to {settings.supplier_name}"
        )
    return f"Pre-filing notice: Outstanding payment due to {settings.supplier_name}"


def reminder_text(
    buyer_result: BuyerResult,
    settings: Settings,
    channel: Literal["email", "whatsapp"],
) -> str:
    """Build an email or WhatsApp reminder strictly from engine figures."""
    chan = channel.strip().lower()
    if chan not in {"email", "whatsapp"}:
        raise ValueError(f"Unsupported channel '{channel}'; expected 'email' or 'whatsapp'")

    stg = _effective_stage(buyer_result, settings)
    if chan == "email":
        return _build_email_reminder(buyer_result, settings, stg)
    return _build_whatsapp_reminder(buyer_result, settings, stg)


def _interest_window_str(ir: InvoiceResult, as_of: date) -> str:
    """Describe the Section 16 interest accrual window for an invoice."""
    if ir.interest_accrued <= 0 or not ir.interest_schedule:
        return "Not applicable"
    start = ir.statutory_due_date + timedelta(days=1)
    if ir.outstanding == 0 and ir.invoice.payment_date is not None:
        end = min(as_of, ir.invoice.payment_date)
    else:
        end = as_of
    return f"{start.isoformat()} to {end.isoformat()}"


def msefc_case_summary(buyer_result: BuyerResult, settings: Settings) -> str:
    """Generate an MSEFC-ready Markdown case summary strictly from engine results."""
    as_of_str = settings.as_of_date.isoformat()
    annual_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
    total_invoiced = round(sum(ir.invoice.amount for ir in buyer_result.invoices), 2)
    total_paid = round(sum(ir.effective_paid_amount for ir in buyer_result.invoices), 2)
    total_claim = round(buyer_result.outstanding + buyer_result.interest_total, 2)

    udyam_status = "Yes" if settings.udyam_registered else "No"
    udyam_num = settings.udyam_no or "Not provided"
    supplier_role = "Trader" if settings.supplier_is_trader else "Manufacturer / Service Provider"
    buyer_gstin = buyer_result.buyer_gstin or "Not provided"

    schedule_lines = [
        "| Invoice No | Invoice Date | Acceptance Date | Statutory Due (45d) | Overdue Days | Invoice Amount | Paid | Principal Outstanding |",
        "|---|---|---|---|---:|---:|---:|---:|",
    ]
    for ir in buyer_result.invoices:
        acc_str = (
            f"{ir.acceptance_date.isoformat()} (assumed)"
            if ir.acceptance_assumed
            else ir.acceptance_date.isoformat()
        )
        schedule_lines.append(
            f"| {ir.invoice.invoice_no} | {ir.invoice.invoice_date.isoformat()} | {acc_str} | "
            f"{ir.statutory_due_date.isoformat()} | {ir.overdue_days} | "
            f"{format_inr(ir.invoice.amount)} | {format_inr(ir.effective_paid_amount)} | "
            f"{format_inr(ir.outstanding)} |"
        )

    int_lines = [
        "| Invoice No | Window | Annual Rate | Method | Interest Accrued |",
        "|---|---|---:|---|---:|",
    ]
    for ir in buyer_result.invoices:
        int_lines.append(
            f"| {ir.invoice.invoice_no} | {_interest_window_str(ir, settings.as_of_date)} | "
            f"{annual_pct:.2f}% | Compound monthly rests (30-day partial) | "
            f"{format_inr(ir.interest_accrued)} |"
        )

    open_invs = [ir for ir in buyer_result.invoices if ir.outstanding > 0]
    oldest_due: Optional[date] = (
        min((ir.statutory_due_date for ir in open_invs), default=None)
    )
    facts_sentences = [
        f"1. Between {min(ir.invoice.invoice_date for ir in buyer_result.invoices).isoformat()} and "
        f"{max(ir.invoice.invoice_date for ir in buyer_result.invoices).isoformat()}, Claimant "
        f"**{settings.supplier_name}** supplied goods/services to Respondent **{buyer_result.buyer_name}** "
        f"under {len(buyer_result.invoices)} invoice(s) totaling {format_inr(total_invoiced)}.",
        f"2. Payments received and credited to date total {format_inr(total_paid)}, leaving an unpaid "
        f"principal balance of {format_inr(buyer_result.outstanding)} as of {as_of_str}.",
    ]
    if oldest_due is not None and buyer_result.oldest_overdue_days > 0:
        facts_sentences.append(
            f"3. Under Section 15 of the MSMED Act, the oldest unpaid statutory due date was "
            f"{oldest_due.isoformat()}, making the dues {buyer_result.oldest_overdue_days} day(s) overdue "
            f"as of {as_of_str}."
        )
    else:
        facts_sentences.append(
            f"3. None of the open invoices have crossed their 45-day statutory due date as of {as_of_str}."
        )
    facts_sentences.append(
        f"4. Under Section 16 of the MSMED Act (at {annual_pct:.2f}% p.a., i.e. {RATE_MULTIPLIER} × "
        f"{settings.bank_rate * 100:.2f}% RBI bank rate assumption, compounded with monthly rests), "
        f"statutory interest accrued stands at {format_inr(buyer_result.interest_total)}, bringing the "
        f"total claim to {format_inr(total_claim)}."
    )
    if buyer_result.exposure_active:
        facts_sentences.append(
            f"5. Because Claimant is an Udyam-registered {settings.supplier_classification} enterprise "
            f"(non-trader), unpaid amounts of {format_inr(buyer_result.exposure_amount)} past the agreed "
            f"Section 43B(h) deadline expose Respondent to income-tax disallowance for "
            f"{', '.join(buyer_result.exposure_fy_labels)} if unpaid by 31 March."
        )

    sections = [
        "Prepared with DuesRadar; informational only, verify before filing.",
        "",
        f"# MSEFC Case Summary — {buyer_result.buyer_name}",
        f"**As-of Date:** {as_of_str}",
        "",
        "## 1. Parties",
        f"- **Claimant (Supplier):** {settings.supplier_name}",
        f"- **Respondent (Buyer):** {buyer_result.buyer_name}",
        f"- **Respondent GSTIN:** {buyer_gstin}",
        "",
        "## 2. Supplier Udyam Details",
        f"- **Udyam Registered:** {udyam_status}",
        f"- **Udyam Number:** {udyam_num}",
        f"- **Enterprise Classification:** {settings.supplier_classification} ({supplier_role})",
        "",
        "## 3. Invoice Schedule",
        *schedule_lines,
        "",
        "## 4. Principal Outstanding",
        f"**Total Principal Outstanding:** {format_inr(buyer_result.outstanding)}",
        "",
        "## 5. Interest Computation Table (Section 16 MSMED Act)",
        f"Rate basis: {RATE_MULTIPLIER} × RBI bank rate assumption ({settings.bank_rate * 100:.2f}% p.a.) = "
        f"**{annual_pct:.2f}% p.a.** compounded with monthly rests (30-day partial-month convention).",
        "",
        *int_lines,
        "",
        "## 6. Total Claim",
        f"- **Principal Outstanding:** {format_inr(buyer_result.outstanding)}",
        f"- **Statutory Interest Accrued:** {format_inr(buyer_result.interest_total)}",
        f"- **Total Claim Amount:** **{format_inr(total_claim)}**",
        f"- **Statutory Context:** MSEFC decides references within {MSEFC_DECISION_DAYS} days; "
        f"an appeal requires {APPEAL_DEPOSIT_PCT}% deposit of the award.",
        "",
        "## 7. Statement of Facts",
        *facts_sentences,
        "",
        "## 8. Checklist of Documents to Attach",
        "- [ ] Copies of all unpaid / part-paid tax invoices listed in the schedule",
        "- [ ] Purchase orders or written credit agreements (if executed)",
        "- [ ] Proof of delivery and acceptance (signed delivery challans, GRN, lorry receipts, or confirmation emails)",
        "- [ ] Copy of valid Udyam Registration Certificate",
        "- [ ] Customer ledger extract and bank statements showing part-payments / non-payment",
        "- [ ] Copies of written payment reminders and follow-up correspondence",
        "",
        "---",
        f"*{DISCLAIMER}*",
    ]
    return "\n".join(sections)
