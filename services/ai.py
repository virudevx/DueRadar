"""Optional LLM helpers (disabled by default; core recovery engine needs no external AI).

DuesRadar keeps all legal, interest, priority, and drafting logic 100% deterministic
in pure Python under ``engine/``. Optional AI hooks remain inactive unless explicitly
enabled in a future release so live demos cannot fail on API outages or missing keys.
"""

from typing import Any, Optional


def is_ai_available() -> bool:
    """Return False because optional AI features are intentionally inactive in core build."""
    return False


def parse_messy_text(text: str) -> Optional[list[dict[str, Any]]]:
    """Reserved optional AI invoice text parser (returns None when AI is inactive)."""
    _ = text
    return None


def polish_reminder(draft: str, tone: str) -> Optional[str]:
    """Reserved optional AI reminder polish helper (returns None when AI is inactive)."""
    _ = (draft, tone)
    return None
