"""Buyer recovery priority scoring (0 to 100) with plain-English reasons."""

from engine.constants import (
    OVERDUE_CAP_DAYS,
    PRIORITY_WEIGHT_EXPOSURE,
    PRIORITY_WEIGHT_INTEREST,
    PRIORITY_WEIGHT_OUTSTANDING,
    PRIORITY_WEIGHT_OVERDUE,
    format_inr,
)
from engine.models import BuyerResult


def priority(buyer_results: list[BuyerResult]) -> list[BuyerResult]:
    """Score each buyer from 0 to 100 using 40/30/20/10 weights and attach reasons."""
    if not buyer_results:
        return []

    max_outstanding = max((b.outstanding for b in buyer_results), default=0.0)
    total_interest = sum(b.interest_total for b in buyer_results)

    scored: list[BuyerResult] = []
    for buyer in buyer_results:
        out_pts = (
            PRIORITY_WEIGHT_OUTSTANDING * (buyer.outstanding / max_outstanding)
            if max_outstanding > 0
            else 0.0
        )
        capped_days = min(buyer.oldest_overdue_days, OVERDUE_CAP_DAYS)
        ov_pts = PRIORITY_WEIGHT_OVERDUE * (capped_days / OVERDUE_CAP_DAYS)
        int_pts = (
            PRIORITY_WEIGHT_INTEREST * (buyer.interest_total / total_interest)
            if total_interest > 0
            else 0.0
        )
        exp_pts = PRIORITY_WEIGHT_EXPOSURE if buyer.exposure_active else 0.0

        total_score = round(min(100.0, out_pts + ov_pts + int_pts + exp_pts), 1)
        breakdown = {
            "outstanding": round(out_pts, 1),
            "overdue": round(ov_pts, 1),
            "interest": round(int_pts, 1),
            "exposure": round(exp_pts, 1),
        }

        reasons: list[str] = []
        if max_outstanding > 0 and buyer.outstanding == max_outstanding:
            reasons.append(
                f"Largest outstanding ({format_inr(buyer.outstanding)}; "
                f"{breakdown['outstanding']}/40 pts)."
            )
        else:
            reasons.append(
                f"Outstanding {format_inr(buyer.outstanding)} "
                f"({breakdown['outstanding']}/40 pts)."
            )

        if buyer.oldest_overdue_days > 0:
            reasons.append(
                f"Oldest unpaid invoice {buyer.oldest_overdue_days} days overdue "
                f"({breakdown['overdue']}/30 pts; capped at {OVERDUE_CAP_DAYS} days)."
            )
        else:
            reasons.append("No unpaid overdue invoices (0.0/30 pts).")

        if buyer.interest_total > 0 and total_interest > 0:
            share_pct = (buyer.interest_total / total_interest) * 100.0
            reasons.append(
                f"Accrued statutory interest {format_inr(buyer.interest_total)} "
                f"({share_pct:.1f}% of total interest; {breakdown['interest']}/20 pts)."
            )
        else:
            reasons.append("No accrued statutory interest (0.0/20 pts).")

        if buyer.exposure_active:
            fy_text = ", ".join(buyer.exposure_fy_labels) if buyer.exposure_fy_labels else "current FY"
            reasons.append(
                f"Buyer's 43B(h) deduction at risk for {fy_text} (10.0/10 bonus pts)."
            )
        else:
            reasons.append("No active Section 43B(h) exposure (0.0/10 pts).")

        scored.append(
            buyer.model_copy(
                update={
                    "priority_score": total_score,
                    "score_breakdown": breakdown,
                    "reasons": reasons,
                }
            )
        )

    return scored
