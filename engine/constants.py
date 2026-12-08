"""Named statutory and validation constants for DuesRadar.

Every statutory constant cites its primary source (MSME Samadhaan portal,
MSMED Act 2006, or Income-tax Act Section 43B(h) / Section 37 of the
Income-tax Act, 2025) so every calculation is auditable.
"""

import math

# MSME Samadhaan portal, Section 15/16 MSMED Act 2006:
# Maximum statutory payment window is 45 days from day of acceptance / deemed acceptance.
DAYS_STATUTORY: int = 45

# Section 43B(h), Income-tax Act (effective AY 2024-25; Section 37 in Income-tax Act 2025):
# Maximum 15 days from acceptance when there is no written agreement.
DAYS_NO_AGREEMENT: int = 15

# MSME Samadhaan portal, Section 16 MSMED Act 2006:
# Compound interest with monthly rests at 3 times the RBI bank rate.
RATE_MULTIPLIER: int = 3

# Default RBI bank rate assumption (6.50% p.a.). User-editable in Settings;
# confirm the current bank rate on rbi.org.in before relying on figures.
DEFAULT_BANK_RATE: float = 0.065

# Partial-month simple interest divisor (30-day month convention).
PARTIAL_MONTH_DAYS: int = 30

# Upper bound on monthly rest loop iterations per invoice to guarantee bounded runtime.
MAX_INTEREST_MONTHS: int = 60

# MSME Samadhaan portal, Section 18(5) MSMED Act 2006:
# Every reference made to MSEFC shall be decided within 90 days.
MSEFC_DECISION_DAYS: int = 90

# MSME Samadhaan portal, Section 19 MSMED Act 2006:
# A buyer appealing an MSEFC award must deposit 75% of the award amount.
APPEAL_DEPOSIT_PCT: int = 75

# CSV input validation caps enforced before parsing.
MAX_ROWS: int = 2000
MAX_FILE_MB: int = 2

# Overdue-day thresholds for invoice recovery stages 1 to 4 (Stage 0 is 0 days overdue).
STAGE_THRESHOLDS: dict[int, int] = {
    1: 1,
    2: 16,
    3: 46,
    4: 91,
}

STAGE_LABELS: dict[int, str] = {
    0: "Not due",
    1: "Just due",
    2: "Overdue",
    3: "Seriously overdue",
    4: "Escalate",
}

STAGE_TONES: dict[int, str] = {
    0: "none",
    1: "gentle",
    2: "firm",
    3: "final notice",
    4: "MSEFC pre-filing notice",
}

# Buyer priority score weights (0 to 100 total).
PRIORITY_WEIGHT_OUTSTANDING: float = 40.0
PRIORITY_WEIGHT_OVERDUE: float = 30.0
PRIORITY_WEIGHT_INTEREST: float = 20.0
PRIORITY_WEIGHT_EXPOSURE: float = 10.0
OVERDUE_CAP_DAYS: int = 180
RECENT_PAYMENT_SOFTEN_DAYS: int = 30

# Mandatory informational disclaimer shown in UI footers and exported documents.
DISCLAIMER: str = (
    "DuesRadar provides calculations and drafts for information only. "
    "It is not legal or tax advice. Verify figures with a chartered accountant before filing."
)


def format_inr(amount: float) -> str:
    """Format a numeric amount in Indian Rupee grouping (e.g. ₹1,00,000.00)."""
    numeric = float(amount)
    if not math.isfinite(numeric):
        return "N/A"
    sign = "-" if numeric < 0 else ""
    value = abs(numeric)
    formatted = f"{value:.2f}"
    int_part, dec_part = formatted.split(".")
    if len(int_part) <= 3:
        grouped = int_part
    else:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        groups.reverse()
        grouped = ",".join(groups) + "," + last3
    return f"{sign}₹{grouped}.{dec_part}"
