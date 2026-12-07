"""Section 43B(h) buyer tax-deduction exposure evaluation."""

from datetime import date
from typing import Optional

from engine.clock import agreed_due_date, fy_end_after, fy_label
from engine.constants import format_inr
from engine.models import ExposureResult, Invoice, Settings


def exposure(
    invoice: Invoice,
    settings: Settings,
    as_of: date,
    agreed_due: Optional[date] = None,
    outstanding: Optional[float] = None,
) -> ExposureResult:
    """Evaluate buyer Section 43B(h) tax-deduction exposure for an invoice."""
    due = agreed_due if agreed_due is not None else agreed_due_date(invoice)
    fy_end = fy_end_after(due)
    fy_name = fy_label(fy_end)

    if outstanding is None:
        effective_paid = (
            invoice.paid_amount
            if (invoice.payment_date is None or as_of >= invoice.payment_date)
            else 0.0
        )
        unpaid = round(max(0.0, invoice.amount - effective_paid), 2)
    else:
        unpaid = round(max(0.0, outstanding), 2)

    reasons: list[str] = []

    if settings.supplier_classification not in {"Micro", "Small"}:
        reasons.append(
            f"Section 43B(h) does not apply because supplier is classified as "
            f"{settings.supplier_classification} (covers Micro and Small only)."
        )
        return ExposureResult(
            exposed=False,
            amount=0.0,
            fy_label=fy_name,
            fy_end_date=fy_end,
            reasons=reasons,
        )

    if settings.supplier_is_trader:
        reasons.append(
            "Section 43B(h) does not apply to traders (covers manufacturers and service providers)."
        )
        return ExposureResult(
            exposed=False,
            amount=0.0,
            fy_label=fy_name,
            fy_end_date=fy_end,
            reasons=reasons,
        )

    if not settings.udyam_registered:
        reasons.append(
            "Section 43B(h) exposure requires valid Udyam registration."
        )
        return ExposureResult(
            exposed=False,
            amount=0.0,
            fy_label=fy_name,
            fy_end_date=fy_end,
            reasons=reasons,
        )

    if unpaid <= 0:
        reasons.append("Invoice has no unpaid balance; no Section 43B(h) deduction at risk.")
        return ExposureResult(
            exposed=False,
            amount=0.0,
            fy_label=fy_name,
            fy_end_date=fy_end,
            reasons=reasons,
        )

    if as_of <= due:
        reasons.append(
            f"As-of date ({as_of.isoformat()}) is on or before the 43B(h) deadline ({due.isoformat()}); "
            "not yet past agreed window."
        )
        return ExposureResult(
            exposed=False,
            amount=0.0,
            fy_label=fy_name,
            fy_end_date=fy_end,
            reasons=reasons,
        )

    reasons.append(
        f"Buyer's deduction at risk for {fy_name} if unpaid by 31 Mar {fy_end.year} "
        f"({format_inr(unpaid)} unpaid past 43B(h) deadline {due.isoformat()})."
    )
    return ExposureResult(
        exposed=True,
        amount=unpaid,
        fy_label=fy_name,
        fy_end_date=fy_end,
        reasons=reasons,
    )
