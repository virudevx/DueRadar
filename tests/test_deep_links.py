"""Unit and regression tests for Gmail and WhatsApp prefilled draft helpers."""

from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from engine.constants import format_inr
from engine.documents import (
    WHATSAPP_MAX_CHARS,
    compact_email_reminder,
    compact_whatsapp_reminder,
    reminder_subject,
    reminder_text,
)
from engine.models import Invoice, Settings
from engine.pipeline import run_all
from services.deep_links import (
    GMAIL_MAX_URL_LENGTH,
    build_gmail_compose_url,
    build_whatsapp_url,
    normalise_whatsapp_number,
    validate_email,
    validate_external_draft,
)
from services.loader import load_csv, load_sample_csv


def _buyer_with_invoices(count: int, days_ago: int, amount: float = 120000.0):
    inv_date = date.fromordinal(date(2026, 12, 8).toordinal() - days_ago)
    invoices = [
        Invoice(
            invoice_no=f"DL-{i:03d}",
            buyer_name="Test Buyer Pvt Ltd",
            invoice_date=inv_date,
            acceptance_date=inv_date,
            amount=amount,
        )
        for i in range(1, count + 1)
    ]
    settings = Settings(as_of_date=date(2026, 12, 8), bank_rate=0.065)
    res = run_all(invoices, settings)
    return res.buyers[0], settings


# --- Gmail Tests (1-10) ---


def test_gmail_email_validation_and_whitespace_trimming() -> None:
    ok, clean = validate_email("accounts@buyer.in")
    assert ok is True
    assert clean == "accounts@buyer.in"

    ok_ws, clean_ws = validate_email("  accounts@buyer.in  ")
    assert ok_ws is True
    assert clean_ws == "accounts@buyer.in"


def test_gmail_email_rejects_missing_at_spaces_and_header_injection() -> None:
    for bad in (
        "accounts buyer.in",
        "accounts@",
        "@buyer.in",
        "accounts@buyer.in\nBcc:test@example.com",
        "accounts@buyer.in\r\nSubject:Injected",
        "accounts@buyer",
        "",
    ):
        ok, err = validate_email(bad)
        assert ok is False
        assert err


def test_gmail_url_encoding_preserves_special_chars_and_uses_https_host() -> None:
    subject = "Payment & Follow-up? ₹1,50,000"
    body = "Line 1: Amt ₹1,50,000 & interest?\nLine 2: Pay by 2026-12-15."
    url = build_gmail_compose_url("  accounts@buyer.in ", subject, body)

    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "mail.google.com"
    assert parsed.path == "/mail/"

    qs = parse_qs(parsed.query)
    assert qs["view"] == ["cm"]
    assert qs["fs"] == ["1"]
    assert qs["to"] == ["accounts@buyer.in"]
    assert qs["su"] == [subject]
    assert qs["body"] == [body]


def test_gmail_empty_body_blocks_and_long_draft_compact_fallback() -> None:
    errors = validate_external_draft("email", "accounts@buyer.in", "Subj", "   ")
    assert errors
    assert any("body" in e.lower() for e in errors)

    # Create a buyer with many invoices so full email URL exceeds 7,000 characters
    buyer, settings = _buyer_with_invoices(count=80, days_ago=120, amount=50000.0)
    full_body = reminder_text(buyer, settings, "email")
    subj = reminder_subject(buyer, settings)
    full_url = build_gmail_compose_url("accounts@buyer.in", subj, full_body)
    assert len(full_url) > GMAIL_MAX_URL_LENGTH

    compact_body = compact_email_reminder(buyer, settings)
    compact_url = build_gmail_compose_url("accounts@buyer.in", subj, compact_body)
    assert len(compact_url) <= GMAIL_MAX_URL_LENGTH
    assert format_inr(buyer.outstanding) in compact_body
    assert format_inr(buyer.interest_total) in compact_body


def test_reminder_subject_stages_and_more_than_three_invoices() -> None:
    b0, s0 = _buyer_with_invoices(count=1, days_ago=10)
    assert "no email action recommended" in reminder_subject(b0, s0).lower()

    b1, s1 = _buyer_with_invoices(count=2, days_ago=50)
    subj1 = reminder_subject(b1, s1)
    assert subj1.startswith("Payment reminder: Invoice ")
    assert "DL-001" in subj1 and "DL-002" in subj1

    b2_many, s2_many = _buyer_with_invoices(count=5, days_ago=75, amount=100000.0)
    subj2 = reminder_subject(b2_many, s2_many)
    assert "5 outstanding invoices worth" in subj2
    assert format_inr(500000.0) in subj2

    b3, s3 = _buyer_with_invoices(count=1, days_ago=115, amount=200000.0)
    subj3 = reminder_subject(b3, s3)
    assert subj3.startswith("Final payment reminder: ")
    assert format_inr(round(b3.outstanding + b3.interest_total, 2)) in subj3

    b4, s4 = _buyer_with_invoices(count=1, days_ago=150, amount=200000.0)
    subj4 = reminder_subject(b4, s4)
    assert subj4 == f"Pre-filing notice: Outstanding payment due to {s4.supplier_name}"


# --- WhatsApp Tests (1-10) ---


def test_whatsapp_number_normalisation_cases() -> None:
    assert normalise_whatsapp_number("9876543210") == "919876543210"
    assert normalise_whatsapp_number("98765 43210") == "919876543210"
    assert normalise_whatsapp_number("+91 98765 43210") == "919876543210"
    assert normalise_whatsapp_number("91-98765-43210") == "919876543210"
    assert normalise_whatsapp_number("+91 (987) 654-3210") == "919876543210"
    assert normalise_whatsapp_number("0091 98765 43210") == "919876543210"


def test_whatsapp_number_length_bounds() -> None:
    for bad in ("123456", "12345", "123", "", "1234567890123456", "91-12345678901234"):
        with pytest.raises(ValueError):
            normalise_whatsapp_number(bad)


def test_whatsapp_url_encoding_https_and_host() -> None:
    msg = "Dear Buyer, total ₹1,50,000 & interest?\nPlease pay."
    url = build_whatsapp_url("919876543210", msg)
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "wa.me"
    assert parsed.path == "/919876543210"
    assert parsed.query.startswith("text=")
    assert unquote(parsed.query[len("text=") :]) == msg


def test_whatsapp_empty_and_over_limit_handling() -> None:
    empty_errs = validate_external_draft("whatsapp", "9876543210", None, "")
    assert empty_errs

    over_errs = validate_external_draft("whatsapp", "9876543210", None, "x" * 905)
    assert over_errs

    # Compact summary keeps < 900 chars without slicing amounts/sentences even for 20 invoices
    buyer, settings = _buyer_with_invoices(count=20, days_ago=150, amount=50000.0)
    wa_msg = reminder_text(buyer, settings, "whatsapp")
    assert len(wa_msg) < WHATSAPP_MAX_CHARS
    assert not wa_msg.endswith("...")
    assert format_inr(buyer.outstanding) in wa_msg
    assert format_inr(buyer.interest_total) in wa_msg

    compact = compact_whatsapp_reminder(buyer, settings)
    assert len(compact) < WHATSAPP_MAX_CHARS
    assert format_inr(buyer.outstanding) in compact
    # Privacy check: never include GSTIN, Udyam number, or internal priority score
    assert "UDYAM" not in wa_msg
    assert "Priority" not in wa_msg


# --- Regression Tests ---


def test_existing_sample_csv_loads_and_invalid_contacts_do_not_reject_invoices() -> None:
    invoices_sample, rejections_sample, summary_sample = load_sample_csv()
    assert not rejections_sample
    assert len(invoices_sample) == 18
    assert summary_sample["imported"] == 18

    csv_bytes = "\n".join(
        [
            "invoice_no,buyer_name,invoice_date,amount,buyer_email,buyer_whatsapp",
            "C-1,Alpha Engineering,2026-09-01,100000,accounts@alpha.in,+91 98765 43210",
            "C-2,Beta Forgings,2026-09-05,75000,bad email\\nBcc:evil@x.com,12345",
        ]
    ).encode("utf-8")
    invoices, rejections, summary = load_csv(csv_bytes)
    assert rejections == []
    assert len(invoices) == 2
    assert invoices[0].buyer_email == "accounts@alpha.in"
    assert invoices[0].buyer_whatsapp == "919876543210"
    assert invoices[1].buyer_email is None
    assert invoices[1].buyer_whatsapp is None
    assert len(summary["warnings"]) == 2


def test_deep_links_module_has_no_streamlit_network_logging_or_file_io() -> None:
    path = Path(__file__).resolve().parent.parent / "services" / "deep_links.py"
    source = path.read_text(encoding="utf-8")
    for forbidden in (
        "import streamlit",
        "from streamlit",
        "import requests",
        "import httpx",
        "urllib.request",
        "webbrowser",
        "import logging",
        "oauth",
    ):
        assert forbidden not in source.lower()
