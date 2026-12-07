"""Invoice recovery stage classification (Stages 0 to 4)."""

from engine.constants import STAGE_LABELS, STAGE_THRESHOLDS


def stage(overdue_days: int, buyer_unresponsive: bool = False) -> tuple[int, str]:
    """Classify an invoice into Stage 0..4 with a plain-English reason string."""
    if buyer_unresponsive:
        return (
            4,
            f"Buyer flagged unresponsive ({overdue_days} days overdue); "
            f"Stage 4 ({STAGE_LABELS[4]}).",
        )

    if overdue_days >= STAGE_THRESHOLDS[4]:
        return (
            4,
            f"{overdue_days} days overdue (>= {STAGE_THRESHOLDS[4]} days); "
            f"Stage 4 ({STAGE_LABELS[4]}).",
        )
    if overdue_days >= STAGE_THRESHOLDS[3]:
        return (
            3,
            f"{overdue_days} days overdue ({STAGE_THRESHOLDS[3]}–{STAGE_THRESHOLDS[4] - 1} days); "
            f"Stage 3 ({STAGE_LABELS[3]}).",
        )
    if overdue_days >= STAGE_THRESHOLDS[2]:
        return (
            2,
            f"{overdue_days} days overdue ({STAGE_THRESHOLDS[2]}–{STAGE_THRESHOLDS[3] - 1} days); "
            f"Stage 2 ({STAGE_LABELS[2]}).",
        )
    if overdue_days >= STAGE_THRESHOLDS[1]:
        return (
            1,
            f"{overdue_days} days overdue ({STAGE_THRESHOLDS[1]}–{STAGE_THRESHOLDS[2] - 1} days); "
            f"Stage 1 ({STAGE_LABELS[1]}).",
        )
    return (0, f"0 days overdue; Stage 0 ({STAGE_LABELS[0]}).")
