"""Recommended next action rules per buyer with plain-English reasons."""

from datetime import date
from typing import Optional

from engine.constants import (
    APPEAL_DEPOSIT_PCT,
    MSEFC_DECISION_DAYS,
    PARTIAL_MONTH_DAYS,
    RATE_MULTIPLIER,
    RECENT_PAYMENT_SOFTEN_DAYS,
    format_inr,
)
from engine.models import BuyerResult, Settings


def _recent_payment_date(buyer_result: BuyerResult, as_of: date) -> Optional[date]:
    """Return the most recent payment date within RECENT_PAYMENT_SOFTEN_DAYS, if any."""
    recent_dates: list[date] = []
    for inv_res in buyer_result.invoices:
        inv = inv_res.invoice
        if inv.paid_amount > 0 and inv.payment_date is not None:
            days_ago = (as_of - inv.payment_date).days
            if 0 <= days_ago <= RECENT_PAYMENT_SOFTEN_DAYS:
                recent_dates.append(inv.payment_date)
    return max(recent_dates) if recent_dates else None


def effective_stage_for_buyer(buyer_result: BuyerResult, settings: Settings) -> tuple[int, Optional[date]]:
    """Compute effective buyer stage after applying any recent-payment softening."""
    recent_pay = _recent_payment_date(buyer_result, settings.as_of_date)
    base_stage = buyer_result.highest_stage
    if recent_pay is not None and base_stage > 0:
        return max(0, base_stage - 1), recent_pay
    return base_stage, recent_pay


def recommended_action(
    buyer_result: BuyerResult,
    settings: Settings,
) -> tuple[str, str, list[str]]:
    """Determine the buyer's recommended next action title, detail, and reasons."""
    reasons: list[str] = []
    effective_stage, recent_pay = effective_stage_for_buyer(buyer_result, settings)

    if recent_pay is not None and buyer_result.highest_stage > 0:
        reasons.append(
            f"Softened by one stage (from Stage {buyer_result.highest_stage} to Stage {effective_stage}) "
            f"because buyer paid on {recent_pay.isoformat()} (within the last {RECENT_PAYMENT_SOFTEN_DAYS} days)."
        )

    stage_2_plus = [
        inv for inv in buyer_result.invoices if inv.outstanding > 0 and inv.stage >= 2
    ]
    consolidate = len(stage_2_plus) >= 3
    if consolidate:
        reasons.append(
            f"{len(stage_2_plus)} open invoices are at Stage 2 or above: "
            "Consolidate into a single statement and send one firm notice."
        )

    unpaid_count = sum(1 for inv in buyer_result.invoices if inv.outstanding > 0)
    if unpaid_count == 0:
        reasons.append("All invoices for this buyer are settled.")
        return (
            "Settled — no recovery action needed",
            "All invoices for this buyer are fully paid as of the selected date.",
            reasons,
        )

    if effective_stage == 0:
        if recent_pay is not None:
            return (
                "Monitor — recent payment received",
                "Hold escalation after recent payment and monitor the remaining unpaid balance against due dates.",
                reasons,
            )
        reasons.append("No invoices have crossed the 45-day statutory window yet.")
        return (
            "Monitor — within statutory window",
            "Track upcoming 45-day statutory and 43B(h) due dates; no overdue reminder required yet.",
            reasons,
        )

    if effective_stage == 1:
        reasons.append("Highest unpaid stage is Stage 1 (1–15 days overdue).")
        detail = (
            "Send a courteous payment reminder listing unpaid invoice numbers and due dates "
            "(without quoting statutory interest at this stage)."
        )
        if consolidate:
            detail += " Consolidate into a single statement and send one firm notice."
        return ("Send gentle reminder", detail, reasons)

    if effective_stage == 2:
        reasons.append(
            f"Highest unpaid stage is Stage 2 (16–45 days overdue); statutory interest accrued "
            f"is {format_inr(buyer_result.interest_total)}."
        )
        if consolidate:
            title = "Consolidate into a single statement and send one firm notice"
            detail = (
                f"Consolidate all {len(stage_2_plus)} overdue invoices into one statement and send one firm notice "
                f"noting statutory Section 16 interest accruing ({format_inr(buyer_result.interest_total)} to date)."
            )
        else:
            title = "Send firm notice (Section 16 interest accruing)"
            detail = (
                f"Send a firm notice stating that statutory interest under Section 16 of the MSMED Act "
                f"is accruing ({format_inr(buyer_result.interest_total)} to date)."
            )
        return (title, detail, reasons)

    if effective_stage == 3:
        daily_accrual = round(
            buyer_result.outstanding * (settings.bank_rate * RATE_MULTIPLIER / 12.0) / PARTIAL_MONTH_DAYS,
            2,
        )
        reasons.append(
            f"Effective stage is Stage 3 (46–90 days overdue): accrued interest {format_inr(buyer_result.interest_total)} "
            f"(~{format_inr(daily_accrual)}/day)."
        )
        detail = (
            f"Send final notice quoting {format_inr(buyer_result.interest_total)} accrued interest "
            f"and ~{format_inr(daily_accrual)}/day ongoing accrual."
        )
        if buyer_result.exposure_active:
            fy_text = ", ".join(buyer_result.exposure_fy_labels)
            reasons.append(
                f"Buyer's Section 43B(h) deduction ({format_inr(buyer_result.exposure_amount)}) is at risk for {fy_text}."
            )
            detail += f" Highlight buyer's Section 43B(h) deduction at risk for {fy_text} if unpaid by 31 March."
        if consolidate:
            detail += " Consolidate into a single statement and send one firm notice."
        return ("Send final notice", detail, reasons)

    # Stage 4
    if settings.udyam_registered:
        reasons.append(
            "Stage 4 overdue (>90 days or unresponsive) with valid Udyam registration."
        )
        detail = (
            f"Prepare MSEFC reference on Samadhaan; expected decision within {MSEFC_DECISION_DAYS} days; "
            f"buyer must deposit {APPEAL_DEPOSIT_PCT}% of any award to appeal."
        )
        if buyer_result.exposure_active:
            fy_text = ", ".join(buyer_result.exposure_fy_labels)
            detail += f" Also cite buyer's Section 43B(h) tax deduction at risk for {fy_text}."
        if consolidate:
            detail += " Consolidate overdue invoices into one statement alongside the pre-filing notice."
        return (
            "Prepare MSEFC reference on Samadhaan",
            detail,
            reasons,
        )

    reasons.append(
        "Stage 4 overdue (>90 days or unresponsive), but supplier is not Udyam-registered."
    )
    return (
        "Register on Udyam first",
        "Register on Udyam first; MSEFC filing requires valid Udyam registration. "
        "Send a formal payment demand for principal and documented dues in the meantime.",
        reasons,
    )
