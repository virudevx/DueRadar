"""Due-date, overdue-day, and financial-year clock calculations."""

from datetime import date, timedelta
from typing import Union

from engine.constants import DAYS_NO_AGREEMENT, DAYS_STATUTORY
from engine.models import Invoice


def acceptance_date_for(invoice: Invoice) -> date:
    """Return explicit acceptance_date or fall back to invoice_date."""
    return invoice.acceptance_date or invoice.invoice_date


def statutory_due_date(invoice: Invoice) -> date:
    """Return the Section 15 statutory due date (acceptance + 45 days)."""
    acc = acceptance_date_for(invoice)
    return acc + timedelta(days=DAYS_STATUTORY)


def agreed_due_date(invoice: Invoice) -> date:
    """Return the Section 43B(h) deadline: min(agreed, 45) if agreement else +15 days."""
    acc = acceptance_date_for(invoice)
    if invoice.written_agreement:
        credit_days = (
            invoice.agreed_credit_days
            if invoice.agreed_credit_days is not None
            else DAYS_STATUTORY
        )
        capped = min(credit_days, DAYS_STATUTORY)
        return acc + timedelta(days=capped)
    return acc + timedelta(days=DAYS_NO_AGREEMENT)


def overdue_days(due_or_invoice: Union[Invoice, date], as_of: date) -> int:
    """Return overdue days beyond the statutory due date (0 if not yet due)."""
    stat_due = (
        statutory_due_date(due_or_invoice)
        if isinstance(due_or_invoice, Invoice)
        else due_or_invoice
    )
    return max(0, (as_of - stat_due).days)


def fy_end_after(d: date) -> date:
    """Return the next 31 March on or after the given date."""
    if (d.month, d.day) <= (3, 31):
        return date(d.year, 3, 31)
    return date(d.year + 1, 3, 31)


def fy_label(fy_end: date) -> str:
    """Format Indian financial year label (e.g. 'FY 2026-27') from a 31 March date."""
    return f"FY {fy_end.year - 1}-{str(fy_end.year)[-2:]}"
