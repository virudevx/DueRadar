"""Tests for recovery stages, priority ordering, action rules, and architecture boundaries."""

from datetime import date
from pathlib import Path

from engine.models import Invoice, Settings
from engine.pipeline import run_all
from engine.stage import stage


def test_stage_boundaries() -> None:
    expected = [
        (0, 0),
        (1, 1),
        (15, 1),
        (16, 2),
        (45, 2),
        (46, 3),
        (90, 3),
        (91, 4),
    ]
    for days, exp_stage in expected:
        stg, reason = stage(days)
        assert stg == exp_stage
        assert reason

    stg_unresp, reason_unresp = stage(10, buyer_unresponsive=True)
    assert stg_unresp == 4
    assert "unresponsive" in reason_unresp.lower()


def test_priority_ordering_and_non_empty_reasons() -> None:
    invoices = [
        Invoice(
            invoice_no="P-LOW",
            buyer_name="Small Recent Buyer",
            invoice_date=date(2026, 10, 1),
            acceptance_date=date(2026, 10, 1),
            amount=60000.0,
        ),
        Invoice(
            invoice_no="P-HIGH",
            buyer_name="Big Oldest Buyer",
            invoice_date=date(2026, 6, 1),
            acceptance_date=date(2026, 6, 1),
            amount=900000.0,
        ),
    ]
    res = run_all(invoices, Settings(as_of_date=date(2026, 12, 8)))
    assert len(res.buyers) == 2
    assert res.buyers[0].buyer_name == "Big Oldest Buyer"
    assert res.buyers[0].priority_score > res.buyers[1].priority_score
    for buyer in res.buyers:
        assert len(buyer.reasons) >= 4
        assert buyer.action_title


def test_action_rules_consolidate_udyam_and_soften() -> None:
    # Rule 1: >= 3 invoices in stage >= 2 triggers consolidate directive
    consolidate_invs = [
        Invoice(
            invoice_no=f"C-{i}",
            buyer_name="Multi Invoice Buyer",
            invoice_date=date(2026, 9, 10),
            acceptance_date=date(2026, 9, 10),
            amount=100000.0,
        )
        for i in range(1, 4)
    ]
    res_con = run_all(consolidate_invs, Settings(as_of_date=date(2026, 12, 8)))
    assert "Consolidate into a single statement and send one firm notice" in res_con.buyers[0].action_title

    # Rule 2: Stage 4 with vs without Udyam registration
    stage4_inv = [
        Invoice(
            invoice_no="S4-1",
            buyer_name="Late Buyer",
            invoice_date=date(2026, 7, 1),
            acceptance_date=date(2026, 7, 1),
            amount=500000.0,
        )
    ]
    res_udyam = run_all(stage4_inv, Settings(as_of_date=date(2026, 12, 8), udyam_registered=True))
    assert "MSEFC" in res_udyam.buyers[0].action_title
    assert "90 days" in res_udyam.buyers[0].action_detail
    assert "75%" in res_udyam.buyers[0].action_detail

    res_no_udyam = run_all(stage4_inv, Settings(as_of_date=date(2026, 12, 8), udyam_registered=False))
    assert res_no_udyam.buyers[0].action_title == "Register on Udyam first"

    # Rule 3: Recent payment within 30 days softens by one stage (Stage 4 -> Stage 3)
    soften_invs = [
        Invoice(
            invoice_no="SOF-1",
            buyer_name="Paying Buyer",
            invoice_date=date(2026, 7, 1),
            acceptance_date=date(2026, 7, 1),
            amount=500000.0,
        ),
        Invoice(
            invoice_no="SOF-2",
            buyer_name="Paying Buyer",
            invoice_date=date(2026, 10, 1),
            acceptance_date=date(2026, 10, 1),
            amount=100000.0,
            paid_amount=100000.0,
            payment_date=date(2026, 11, 25),
        ),
    ]
    res_soft = run_all(soften_invs, Settings(as_of_date=date(2026, 12, 8), udyam_registered=True))
    buyer_soft = res_soft.buyers[0]
    assert buyer_soft.highest_stage == 4
    assert buyer_soft.effective_stage == 3
    assert any("Softened by one stage" in r for r in buyer_soft.reasons)


def test_no_streamlit_imports_under_engine() -> None:
    engine_dir = Path(__file__).resolve().parent.parent / "engine"
    for py_file in engine_dir.glob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        assert "import streamlit" not in content
        assert "from streamlit" not in content
