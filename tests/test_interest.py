"""Known-answer tests for Section 16 compound-with-monthly-rests interest."""

from datetime import date

import pytest

from engine.interest import compute_interest
from engine.models import Invoice, Settings
from engine.pipeline import run_all


def test_known_answer_due_day_zero_interest() -> None:
    inv = Invoice(
        invoice_no="KA-1",
        buyer_name="Known Answer Motors",
        invoice_date=date(2026, 1, 1),
        acceptance_date=date(2026, 1, 1),
        amount=100000.0,
    )
    settings = Settings(as_of_date=date(2026, 2, 15), bank_rate=0.065)
    result = run_all([inv], settings)
    inv_res = result.buyers[0].invoices[0]

    assert inv_res.statutory_due_date == date(2026, 2, 15)
    assert inv_res.overdue_days == 0
    assert inv_res.interest_accrued == 0.0
    assert inv_res.interest_schedule == []


def test_known_answer_28_days_overdue_mar_15() -> None:
    inv = Invoice(
        invoice_no="KA-2",
        buyer_name="Known Answer Motors",
        invoice_date=date(2026, 1, 1),
        acceptance_date=date(2026, 1, 1),
        amount=100000.0,
    )
    settings = Settings(as_of_date=date(2026, 3, 15), bank_rate=0.065)
    result = run_all([inv], settings)
    inv_res = result.buyers[0].invoices[0]

    assert inv_res.overdue_days == 28
    assert inv_res.interest_accrued == pytest.approx(1516.67, abs=0.05)
    assert len(inv_res.interest_schedule) == 1
    assert inv_res.interest_schedule[0]["days"] == 28


def test_known_answer_two_months_plus_29_days_may_15() -> None:
    inv = Invoice(
        invoice_no="KA-3",
        buyer_name="Known Answer Motors",
        invoice_date=date(2026, 1, 1),
        acceptance_date=date(2026, 1, 1),
        amount=100000.0,
    )
    settings = Settings(as_of_date=date(2026, 5, 15), bank_rate=0.065)
    result = run_all([inv], settings)
    inv_res = result.buyers[0].invoices[0]

    assert inv_res.interest_accrued == pytest.approx(4898.71, abs=0.05)
    assert len(inv_res.interest_schedule) == 3
    assert inv_res.interest_schedule[0]["days"] == 30
    assert inv_res.interest_schedule[1]["days"] == 30
    assert inv_res.interest_schedule[2]["days"] == 29


def test_payment_on_apr_1_stops_interest_at_apr_1() -> None:
    paid_inv = Invoice(
        invoice_no="PAY-1",
        buyer_name="Known Answer Motors",
        invoice_date=date(2026, 1, 1),
        acceptance_date=date(2026, 1, 1),
        amount=100000.0,
        paid_amount=100000.0,
        payment_date=date(2026, 4, 1),
    )
    as_of_apr1 = run_all([paid_inv], Settings(as_of_date=date(2026, 4, 1), bank_rate=0.065))
    as_of_may15 = run_all([paid_inv], Settings(as_of_date=date(2026, 5, 15), bank_rate=0.065))
    as_of_dec8 = run_all([paid_inv], Settings(as_of_date=date(2026, 12, 8), bank_rate=0.065))

    expected_apr1, _ = compute_interest(100000.0, date(2026, 2, 16), date(2026, 4, 1), 0.065)
    assert as_of_apr1.totals["interest"] == expected_apr1
    assert as_of_may15.totals["interest"] == expected_apr1
    assert as_of_dec8.totals["interest"] == expected_apr1
    assert as_of_may15.totals["outstanding"] == 0.0
    assert as_of_may15.buyers[0].invoices[0].stage == 0


def test_partial_payment_reduces_ongoing_interest_and_bank_rate_change_recalculates() -> None:
    part_inv = Invoice(
        invoice_no="PART-1",
        buyer_name="Known Answer Motors",
        invoice_date=date(2026, 1, 1),
        acceptance_date=date(2026, 1, 1),
        amount=100000.0,
        paid_amount=50000.0,
        payment_date=date(2026, 4, 1),
    )
    unpaid_inv = Invoice(
        invoice_no="UNPAID-1",
        buyer_name="Known Answer Motors",
        invoice_date=date(2026, 1, 1),
        acceptance_date=date(2026, 1, 1),
        amount=100000.0,
    )

    part_res = run_all([part_inv], Settings(as_of_date=date(2026, 5, 15), bank_rate=0.065))
    unpaid_res = run_all([unpaid_inv], Settings(as_of_date=date(2026, 5, 15), bank_rate=0.065))
    higher_rate_res = run_all([unpaid_inv], Settings(as_of_date=date(2026, 5, 15), bank_rate=0.08))

    assert part_res.totals["outstanding"] == 50000.0
    assert part_res.totals["interest"] < unpaid_res.totals["interest"]
    assert higher_rate_res.totals["interest"] > unpaid_res.totals["interest"]
