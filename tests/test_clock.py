"""Tests for due-date, agreement-capping, overdue-day, and FY-end clock rules."""

from datetime import date

import pytest

from engine.clock import (
    agreed_due_date,
    fy_end_after,
    fy_label,
    overdue_days,
    statutory_due_date,
)
from engine.models import Invoice


def test_statutory_due_date_jan_1_to_feb_15() -> None:
    inv = Invoice(
        invoice_no="INV-001",
        buyer_name="Alpha Auto Pvt Ltd",
        invoice_date=date(2026, 1, 1),
        acceptance_date=date(2026, 1, 1),
        amount=100000.0,
    )
    assert statutory_due_date(inv) == date(2026, 2, 15)
    assert overdue_days(inv, date(2026, 2, 15)) == 0
    assert overdue_days(inv, date(2026, 3, 15)) == 28


def test_acceptance_date_defaults_to_invoice_date_and_flags_assumption() -> None:
    inv = Invoice(
        invoice_no="INV-002",
        buyer_name="Beta Gears",
        invoice_date=date(2026, 7, 1),
        amount=50000.0,
    )
    assert inv.acceptance_date == date(2026, 7, 1)
    assert inv.acceptance_assumed is True

    explicit_inv = Invoice(
        invoice_no="INV-003",
        buyer_name="Beta Gears",
        invoice_date=date(2026, 7, 1),
        acceptance_date=date(2026, 7, 3),
        amount=50000.0,
    )
    assert explicit_inv.acceptance_assumed is False


def test_no_written_agreement_sets_15_days_and_60_days_caps_at_45() -> None:
    no_agr = Invoice(
        invoice_no="INV-004",
        buyer_name="Gamma Pumps",
        invoice_date=date(2026, 6, 1),
        acceptance_date=date(2026, 6, 1),
        amount=75000.0,
        written_agreement=False,
        agreed_credit_days=30,
    )
    assert no_agr.agreed_credit_days == 15
    assert agreed_due_date(no_agr) == date(2026, 6, 16)

    capped_agr = Invoice(
        invoice_no="INV-005",
        buyer_name="Gamma Pumps",
        invoice_date=date(2026, 6, 1),
        acceptance_date=date(2026, 6, 1),
        amount=75000.0,
        written_agreement=True,
        agreed_credit_days=60,
    )
    assert capped_agr.agreed_credit_days == 45
    assert capped_agr.credit_days_capped is True
    assert agreed_due_date(capped_agr) == date(2026, 7, 16)

    valid_agr = Invoice(
        invoice_no="INV-006",
        buyer_name="Gamma Pumps",
        invoice_date=date(2026, 6, 1),
        acceptance_date=date(2026, 6, 1),
        amount=75000.0,
        written_agreement=True,
        agreed_credit_days=30,
    )
    assert valid_agr.agreed_credit_days == 30
    assert agreed_due_date(valid_agr) == date(2026, 7, 1)


def test_fy_end_after_boundaries() -> None:
    assert fy_end_after(date(2026, 3, 31)) == date(2026, 3, 31)
    assert fy_label(fy_end_after(date(2026, 3, 31))) == "FY 2025-26"

    assert fy_end_after(date(2026, 4, 1)) == date(2027, 3, 31)
    assert fy_label(fy_end_after(date(2026, 4, 1))) == "FY 2026-27"

    assert fy_end_after(date(2026, 11, 15)) == date(2027, 3, 31)


def test_invoice_validation_rejects_invalid_payment_and_amounts() -> None:
    with pytest.raises(ValueError):
        Invoice(
            invoice_no="BAD-1",
            buyer_name="Test Buyer",
            invoice_date=date(2026, 8, 1),
            amount=-100.0,
        )
    with pytest.raises(ValueError):
        Invoice(
            invoice_no="BAD-2",
            buyer_name="Test Buyer",
            invoice_date=date(2026, 8, 1),
            amount=1000.0,
            paid_amount=1200.0,
            payment_date=date(2026, 8, 5),
        )
    with pytest.raises(ValueError):
        Invoice(
            invoice_no="BAD-3",
            buyer_name="Test Buyer",
            invoice_date=date(2026, 8, 10),
            amount=1000.0,
            paid_amount=500.0,
            payment_date=date(2026, 8, 5),
        )
