"""Pure validation and URL-building helpers for prefilled Gmail and WhatsApp drafts.

This module has zero Streamlit imports, zero network calls, zero file I/O,
zero browser launching, and zero logging or credential storage.
"""

import re
from typing import Optional
from urllib.parse import quote, urlencode

GMAIL_COMPOSE_BASE = "https://mail.google.com/mail/"
WHATSAPP_BASE = "https://wa.me/"
GMAIL_MAX_URL_LENGTH = 7000
WHATSAPP_MAX_CHARS = 900


def validate_email(email: str) -> tuple[bool, str]:
    """Validate and normalise a recipient email address without raising.

    Returns (True, normalised_email) when valid, or (False, error_message) when invalid.
    """
    raw = email or ""
    if "\r" in raw or "\n" in raw:
        return False, "Email address cannot contain line breaks."

    cleaned = raw.strip(" \t")
    if not cleaned:
        return False, "Enter the buyer's email address."

    if any(ch.isspace() for ch in cleaned):
        return False, "Email address cannot contain spaces or line breaks."

    if cleaned.count("@") != 1:
        return False, "Email address must contain exactly one '@' symbol."

    local, domain = cleaned.split("@", 1)
    if not local or not domain:
        return False, "Email address must include both local and domain parts."

    if "." not in domain or domain.startswith(".") or domain.endswith(".") or ".." in domain:
        return False, "Enter a valid domain name (for example, accounts@buyer.in)."

    return True, cleaned


def normalise_whatsapp_number(
    raw_number: str,
    country_code: str = "91",
) -> str:
    """Normalise a phone number to E.164 digits only (without '+' or '00')."""
    if "\r" in (raw_number or "") or "\n" in (raw_number or ""):
        raise ValueError("WhatsApp number cannot contain line breaks.")

    number = re.sub(r"\D", "", raw_number or "")
    code = re.sub(r"\D", "", country_code or "")

    if number.startswith("00"):
        number = number[2:]

    if len(number) == 11 and number.startswith("0") and code == "91":
        number = number[1:]

    if len(number) < 7:
        raise ValueError("Enter a valid WhatsApp number with at least 7 digits.")

    if len(number) == 10 and code == "91":
        number = f"91{number}"
    elif code and not number.startswith(code):
        number = f"{code}{number}"

    if not 7 <= len(number) <= 15:
        raise ValueError("Enter a valid WhatsApp number with country code (7 to 15 digits).")

    return number


def build_gmail_compose_url(
    recipient: str,
    subject: str,
    body: str,
) -> str:
    """Build an HTTPS Gmail web-compose URL with safely URL-encoded parameters."""
    ok, clean_or_err = validate_email(recipient)
    if not ok:
        raise ValueError(clean_or_err)

    params = urlencode(
        {
            "view": "cm",
            "fs": "1",
            "to": clean_or_err,
            "su": (subject or "").strip(),
            "body": body or "",
        }
    )
    return f"{GMAIL_COMPOSE_BASE}?{params}"


def build_whatsapp_url(
    phone_e164_digits: str,
    message: str,
) -> str:
    """Build an HTTPS wa.me deep link with E.164 digits and URL-encoded message."""
    raw = (phone_e164_digits or "").strip()
    if any(ch.isalpha() for ch in raw):
        raise ValueError("WhatsApp target number must contain digits only.")
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("00"):
        digits = digits[2:]
    if not 7 <= len(digits) <= 15:
        raise ValueError("WhatsApp target number must contain 7 to 15 E.164 digits.")

    encoded_message = quote(message or "", safe="")
    return f"{WHATSAPP_BASE}{digits}?text={encoded_message}"


def validate_external_draft(
    channel: str,
    recipient: str,
    subject: Optional[str],
    body: str,
    country_code: str = "91",
) -> list[str]:
    """Validate recipient, subject (for email), and body before opening external draft."""
    errors: list[str] = []
    chan = (channel or "").strip().lower()

    if chan in {"email", "gmail"}:
        ok, err_or_email = validate_email(recipient)
        if not ok:
            errors.append(err_or_email)
        if not (subject or "").strip():
            errors.append("Email subject cannot be empty.")
        if not (body or "").strip():
            errors.append("Email message body cannot be empty.")
        return errors

    if chan == "whatsapp":
        try:
            normalise_whatsapp_number(recipient, country_code=country_code)
        except ValueError as exc:
            errors.append(str(exc))
        body_clean = body or ""
        if not body_clean.strip():
            errors.append("WhatsApp message cannot be empty.")
        elif len(body_clean) > WHATSAPP_MAX_CHARS:
            errors.append(
                f"WhatsApp message exceeds {WHATSAPP_MAX_CHARS} characters "
                f"({len(body_clean)} characters). Use the compact summary or shorten the draft."
            )
        return errors

    errors.append(f"Unsupported external draft channel: '{channel}'.")
    return errors
