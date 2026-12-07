"""Tests for Section 43B(h) tax-deduction exposure rules."""

from datetime import date

from engine.exposure import exposure
from engine.models import Invoice, Settings


def _sample_invoice(**overrides) -> Invoice:
    data = {
        "invoice_no": "EXP-1",
        "buyer_name": "Delta Engineering",
        "invoice_date": date(2026, 8, 1),
        "acceptance_date": date(2026, 8, 1),
        "amount": 200000.0,
        "written_agreement": False,
    }
    data.update(overrides)
    return Invoice(**data)


def test_exposure_active_for_small_and_micro_non_trader() -> None:
    inv = _sample_invoice()
    for classification in ("Micro", "Small"):
        settings = Settings(
            as_of_date=date(2026, 8, 20),
            supplier_classification=classification,
            supplier_is_trader=False,
            udyam_registered=True,
        )
        res = exposure(inv, settings, settings.as_of_date)
        assert res.exposed is True
        assert res.amount == 200000.0
        assert res.fy_label == "FY 2026-27"
        assert res.reasons


def test_exposure_false_for_medium_enterprise_or_trader_or_non_udyam() -> None:
    inv = _sample_invoice()

    med = Settings(
        as_of_date=date(2026, 9, 1),
        supplier_classification="Medium",
        supplier_is_trader=False,
        udyam_registered=True,
    )
    assert exposure(inv, med, med.as_of_date).exposed is False

    trader = Settings(
        as_of_date=date(2026, 9, 1),
        supplier_classification="Small",
        supplier_is_trader=True,
        udyam_registered=True,
    )
    assert exposure(inv, trader, trader.as_of_date).exposed is False

    no_udyam = Settings(
        as_of_date=date(2026, 9, 1),
        supplier_classification="Small",
        supplier_is_trader=False,
        udyam_registered=False,
    )
    assert exposure(inv, no_udyam, no_udyam.as_of_date).exposed is False


def test_exposure_false_before_deadline_or_when_paid() -> None:
    inv = _sample_invoice()
    settings = Settings(as_of_date=date(2026, 8, 16))
    # agreed_due_date is 2026-08-16 (no agreement = +15 days); exposure triggers strictly after
    assert exposure(inv, settings, date(2026, 8, 16)).exposed is False

    paid_inv = _sample_invoice(paid_amount=200000.0, payment_date=date(2026, 8, 20))
    assert exposure(paid_inv, settings, date(2026, 9, 1)).exposed is False
