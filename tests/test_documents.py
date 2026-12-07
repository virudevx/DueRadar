"""Tests for deterministic reminder text and MSEFC case summary builders."""

from datetime import date

from engine.constants import format_inr
from engine.documents import WHATSAPP_MAX_CHARS, msefc_case_summary, reminder_text
from engine.models import Invoice, Settings
from engine.pipeline import run_all
from services.loader import load_sample_csv


def _buyer_for_stage(target_stage: int) -> tuple:
    # Reference invoice date adjusted to produce exact target stage as of 2026-12-08
    days_ago_map = {
        1: 50,   # 5 days overdue
        2: 75,   # 30 days overdue
        3: 115,  # 70 days overdue
        4: 150,  # 105 days overdue
    }
    inv_date = date(2026, 12, 8).fromordinal(date(2026, 12, 8).toordinal() - days_ago_map[target_stage])
    inv = Invoice(
        invoice_no=f"DOC-{target_stage}",
        buyer_name="Test Engineering Works",
        buyer_gstin="27AABCT1234F1Z5",
        invoice_date=inv_date,
        acceptance_date=inv_date,
        amount=250000.0,
    )
    settings = Settings(as_of_date=date(2026, 12, 8), bank_rate=0.065)
    res = run_all([inv], settings)
    return res.buyers[0], settings


def test_reminder_tones_and_key_phrases_across_all_4_stages() -> None:
    # Stage 1: gentle, NO interest mention
    b1, s1 = _buyer_for_stage(1)
    email1 = reminder_text(b1, s1, "email")
    wa1 = reminder_text(b1, s1, "whatsapp")
    assert "courteous" in email1.lower() or "gentle" in email1.lower()
    assert "interest" not in email1.lower()
    assert "interest" not in wa1.lower()
    assert format_inr(250000.0) in email1
    assert format_inr(250000.0) in wa1
    assert len(wa1) < WHATSAPP_MAX_CHARS

    # Stage 2: firm, Section 16 interest accruing + amount
    b2, s2 = _buyer_for_stage(2)
    email2 = reminder_text(b2, s2, "email")
    wa2 = reminder_text(b2, s2, "whatsapp")
    assert "section 16" in email2.lower()
    assert format_inr(b2.interest_total) in email2
    assert format_inr(b2.outstanding) in email2
    assert format_inr(b2.outstanding) in wa2
    assert len(wa2) < WHATSAPP_MAX_CHARS

    # Stage 3: final notice, daily accrual, 43B(h) risk by 31 March
    b3, s3 = _buyer_for_stage(3)
    email3 = reminder_text(b3, s3, "email")
    wa3 = reminder_text(b3, s3, "whatsapp")
    assert "final notice" in email3.lower()
    assert "43b(h)" in email3.lower()
    assert "31 march" in email3.lower()
    assert "/day" in email3.lower()
    assert format_inr(b3.interest_total) in email3
    assert format_inr(b3.outstanding) in email3
    assert format_inr(b3.outstanding) in wa3
    assert len(wa3) < WHATSAPP_MAX_CHARS

    # Stage 4: pre-filing notice, 7 days, MSEFC, Samadhaan, 90 days, 75% deposit
    b4, s4 = _buyer_for_stage(4)
    email4 = reminder_text(b4, s4, "email")
    wa4 = reminder_text(b4, s4, "whatsapp")
    for text in (email4, wa4):
        low = text.lower()
        assert "7 days" in low
        assert "mse facilitation council" in low
        assert "samadhaan" in low
        assert "90 days" in low
        assert "75%" in low
        assert format_inr(b4.outstanding) in text
    assert len(wa4) < WHATSAPP_MAX_CHARS


def test_stage_3_omits_43bh_when_supplier_is_medium_or_trader() -> None:
    inv = Invoice(
        invoice_no="NO43B-1",
        buyer_name="Omega Castings",
        invoice_date=date(2026, 8, 15),
        acceptance_date=date(2026, 8, 15),
        amount=300000.0,
    )
    med_settings = Settings(as_of_date=date(2026, 12, 8), supplier_classification="Medium")
    res = run_all([inv], med_settings)
    email = reminder_text(res.buyers[0], med_settings, "email")
    assert "43b(h)" not in email.lower()


def test_sample_buyers_all_whatsapp_under_900_and_all_amounts_present() -> None:
    invoices, rejections, _ = load_sample_csv()
    assert not rejections
    settings = Settings(as_of_date=date(2026, 12, 8), bank_rate=0.065)
    res = run_all(invoices, settings)

    for buyer in res.buyers:
        for channel in ("email", "whatsapp"):
            txt = reminder_text(buyer, settings, channel)  # type: ignore[arg-type]
            assert settings.supplier_name in txt
            assert buyer.buyer_name in txt
            for ir in buyer.invoices:
                if ir.outstanding > 0:
                    assert format_inr(ir.outstanding) in txt
            if channel == "whatsapp":
                assert len(txt) < WHATSAPP_MAX_CHARS


def test_msefc_case_summary_contains_all_required_sections() -> None:
    invoices, _, _ = load_sample_csv()
    settings = Settings(as_of_date=date(2026, 12, 8), bank_rate=0.065)
    res = run_all(invoices, settings)
    top_buyer = res.buyers[0]

    md = msefc_case_summary(top_buyer, settings)
    assert md.startswith("Prepared with DuesRadar; informational only, verify before filing.")
    for heading in (
        "## 1. Parties",
        "## 2. Supplier Udyam Details",
        "## 3. Invoice Schedule",
        "## 4. Principal Outstanding",
        "## 5. Interest Computation Table",
        "## 6. Total Claim",
        "## 7. Statement of Facts",
        "## 8. Checklist of Documents to Attach",
    ):
        assert heading in md
    assert format_inr(top_buyer.outstanding) in md
    assert format_inr(top_buyer.interest_total) in md
    assert "90 days" in md
    assert "75%" in md
