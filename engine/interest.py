"""Section 16 MSMED Act compound-interest calculator with monthly rests.

Convention documented for auditability:
- Interest starts on start_date (statutory_due_date + 1 day) and runs through
  end_date inclusive (min(as_of_date, payment_date)).
- Annual rate = RATE_MULTIPLIER (3) * bank_rate; monthly rate = annual / 12.
- Full monthly rests are 30-day blocks (total_days // PARTIAL_MONTH_DAYS), bounded
  by MAX_INTEREST_MONTHS (60) for O(1) bounded work per invoice.
- Remaining days (total_days % PARTIAL_MONTH_DAYS) accrue simple interest on the
  compounded balance over PARTIAL_MONTH_DAYS (30 days).
- Intermediate balances remain unrounded; only emitted schedule values and
  interest_total are rounded to 2 decimals.
"""

from datetime import date, timedelta
import math
from typing import Any

from engine.constants import MAX_INTEREST_MONTHS, PARTIAL_MONTH_DAYS, RATE_MULTIPLIER


def compute_interest(
    principal: float,
    start_date: date,
    end_date: date,
    bank_rate: float,
) -> tuple[float, list[dict[str, Any]]]:
    """Compute Section 16 compound interest with monthly rests and schedule rows."""
    if principal <= 0 or bank_rate <= 0 or end_date < start_date:
        return 0.0, []

    total_days = (end_date - start_date).days + 1
    max_days = MAX_INTEREST_MONTHS * PARTIAL_MONTH_DAYS
    effective_days = min(total_days, max_days)

    annual_rate = RATE_MULTIPLIER * bank_rate
    monthly_rate = annual_rate / 12.0

    full_months = effective_days // PARTIAL_MONTH_DAYS
    remaining_days = effective_days % PARTIAL_MONTH_DAYS

    balance = float(principal)
    schedule: list[dict[str, Any]] = []

    for idx in range(full_months):
        p_start = start_date + timedelta(days=idx * PARTIAL_MONTH_DAYS)
        p_end = p_start + timedelta(days=PARTIAL_MONTH_DAYS - 1)
        opening = balance
        period_interest = opening * monthly_rate
        closing = opening + period_interest
        if not math.isfinite(closing):
            break
        balance = closing
        schedule.append(
            {
                "period_start": p_start.isoformat(),
                "period_end": p_end.isoformat(),
                "days": PARTIAL_MONTH_DAYS,
                "period_type": "Full month (compound rest)",
                "opening": round(opening, 2),
                "rate": round(monthly_rate, 6),
                "interest": round(period_interest, 2),
                "closing": round(closing, 2),
            }
        )

    if remaining_days > 0:
        p_start = start_date + timedelta(days=full_months * PARTIAL_MONTH_DAYS)
        p_end = p_start + timedelta(days=remaining_days - 1)
        opening = balance
        partial_factor = remaining_days / PARTIAL_MONTH_DAYS
        period_interest = opening * monthly_rate * partial_factor
        closing = opening + period_interest
        if math.isfinite(closing):
            balance = closing
            schedule.append(
                {
                    "period_start": p_start.isoformat(),
                    "period_end": p_end.isoformat(),
                    "days": remaining_days,
                    "period_type": "Partial month (simple)",
                    "opening": round(opening, 2),
                    "rate": round(monthly_rate * partial_factor, 6),
                    "interest": round(period_interest, 2),
                    "closing": round(closing, 2),
                }
            )

    interest_total = round(balance - float(principal), 2)
    return interest_total, schedule
