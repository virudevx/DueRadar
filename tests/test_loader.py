"""Tests for CSV loading, schema validation, edge caps, and sample data."""

from datetime import date
import json
from pathlib import Path

from engine.models import Settings
from engine.pipeline import run_all
from services.loader import load_csv


def test_sample_csv_loads_clean_and_triggers_expected_rules() -> None:
    root = Path(__file__).resolve().parent.parent
    sample_csv = (root / "data" / "sample_invoices.csv").read_bytes()
    profile = json.loads((root / "data" / "sample_profile.json").read_text(encoding="utf-8"))

    invoices, rejections, summary = load_csv(sample_csv)
    assert rejections == []
    assert len(invoices) == 18
    assert summary["imported"] == 18
    assert summary["rejected"] == 0

    settings = Settings(
        as_of_date=date(2026, 12, 8),
        supplier_name=profile["supplier_name"],
        supplier_classification=profile["classification"],
        supplier_is_trader=profile["is_trader"],
        udyam_registered=profile["udyam_registered"],
        udyam_no=profile["udyam_no"],
    )
    res = run_all(invoices, settings)
    assert res.totals["buyer_count"] == 6
    assert res.totals["outstanding"] == 3800000.0
    assert res.totals["exposed_buyers"] == 4
    assert res.buyers[0].buyer_name == "Sahyadri Auto Components Pvt Ltd"
    assert res.buyers[0].oldest_overdue_days == 97
    assert res.buyers[0].highest_stage == 4

    deccan = next(b for b in res.buyers if "Deccan" in b.buyer_name)
    assert "Consolidate into a single statement and send one firm notice" in deccan.action_title


def test_missing_required_column_returns_rejection() -> None:
    csv_bytes = b"invoice_no,buyer_name,invoice_date\nINV-1,Acme,2026-09-01\n"
    invoices, rejections, summary = load_csv(csv_bytes)
    assert invoices == []
    assert summary["rejected"] == 1
    assert rejections[0]["column"] == "amount"


def test_bad_date_negative_amount_paid_gt_amount_and_duplicate_rejected() -> None:
    csv_text = "\n".join(
        [
            "invoice_no,buyer_name,invoice_date,amount,paid_amount,payment_date",
            "INV-1,  acme   motors ,01/10/2026,100000,0,",  # valid DD/MM/YYYY + whitespace buyer_name
            "INV-2,Acme Motors,2026/10/01,100000,0,",       # bad date format
            "INV-3,Acme Motors,2026-10-01,-5000,0,",        # negative amount
            "INV-4,Acme Motors,2026-10-01,10000,15000,2026-10-05",  # paid > amount
            "INV-1,ACME MOTORS,2026-10-02,50000,0,",        # duplicate invoice_no for same buyer
        ]
    ).encode("utf-8")

    invoices, rejections, summary = load_csv(csv_text)
    assert len(invoices) == 1
    assert invoices[0].buyer_name == "Acme Motors"
    assert invoices[0].invoice_date == date(2026, 10, 1)
    assert summary["imported"] == 1
    assert summary["rejected"] == 4

    cols = [r["column"] for r in rejections]
    assert cols == ["invoice_date", "amount", "paid_amount", "invoice_no"]


def test_empty_file_and_row_limit_2001_rejected() -> None:
    invoices_empty, rej_empty, _ = load_csv(b"")
    assert invoices_empty == []
    assert len(rej_empty) == 1

    invoices_header_only, rej_hdr, _ = load_csv(b"invoice_no,buyer_name,invoice_date,amount\n")
    assert invoices_header_only == []
    assert len(rej_hdr) == 1

    header = "invoice_no,buyer_name,invoice_date,amount\n"
    rows = "".join(f"INV-{i},Buyer {i % 5},2026-10-01,50000\n" for i in range(2001))
    invoices_big, rej_big, summary_big = load_csv((header + rows).encode("utf-8"))
    assert invoices_big == []
    assert len(rej_big) == 1
    assert "2000" in rej_big[0]["message"]
    assert summary_big["imported"] == 0

    oversized_bytes = b"x" * (2 * 1024 * 1024 + 10)
    invoices_huge, rej_huge, _ = load_csv(oversized_bytes)
    assert invoices_huge == []
    assert len(rej_huge) == 1
    assert "2 MB" in rej_huge[0]["message"]
