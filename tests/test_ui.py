"""Unit and edge-case tests for services/ui.py, services/loader.py, documents, and AppTest empty states."""

from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

from engine.documents import (
    WHATSAPP_MAX_CHARS,
    compact_email_reminder,
    compact_whatsapp_reminder,
    msefc_case_summary,
    reminder_subject,
)
from engine.models import Invoice, Settings
from engine.pipeline import run_all
from services.deep_links import (
    build_gmail_compose_url,
    build_whatsapp_url,
    normalise_whatsapp_number,
    validate_external_draft,
)
from services.loader import apply_csv_to_state, load_csv, load_sample_profile, validate_rows
from services.ui import (
    banner_html,
    exposure_pill_html,
    format_styled_exposure_cell,
    format_styled_stage_cell,
    priority_ring_card_html,
    reason_pill_color,
    stage_pill_html,
    status_chips_html,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_ui_helpers_escape_html_and_clamp_bounds() -> None:
    pill = stage_pill_html(4, "<script>alert(1)</script>")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in pill
    assert "<script>" not in pill

    exp_yes = exposure_pill_html(True, "<img src=x onerror=1>")
    assert "&lt;img src=x onerror=1&gt;" in exp_yes
    assert "No" in exposure_pill_html(False)

    banner = banner_html("<b onclick=x>msg</b>", kind="warning", title="<Title>")
    assert "&lt;b onclick=x&gt;msg&lt;/b&gt;" in banner
    assert "&lt;Title&gt;" in banner
    assert "dr-banner-warning" in banner

    chips = status_chips_html([("<Tag>", True), ("Plain", False)])
    assert "&lt;Tag&gt;" in chips
    assert "dr-chip-lime" in chips

    ring_low = priority_ring_card_html(-15.0)
    assert "0.0" in ring_low
    assert "<svg" not in ring_low
    assert "conic-gradient" in ring_low
    assert 'role="img"' in ring_low
    assert 'aria-label="Priority score 0.0 out of 100"' in ring_low

    ring_high = priority_ring_card_html(142.0)
    assert "100.0" in ring_high
    assert "#E11D48" in ring_high


def test_ui_stylers_and_reason_pill_colors() -> None:
    assert "#243004" in reason_pill_color("Largest outstanding (40 pts)")
    assert "#5A0F1C" in reason_pill_color("90 days overdue (30 pts)")
    assert "#1B2252" in reason_pill_color("High interest share (20 pts)")
    assert "#36270B" in reason_pill_color("43B(h) tax risk (+10 bonus)")
    assert "#202738" in reason_pill_color("Other reason")

    assert "font-weight: 600;" in format_styled_stage_cell("Stage 4 — Escalate")
    assert format_styled_stage_cell("Unknown") == ""
    assert "#5A0F1C" in format_styled_exposure_cell("Yes (FY 2026-27)")
    assert "#202738" in format_styled_exposure_cell("No")


def test_loader_rejects_oversize_bad_encoding_row_cap_and_missing_columns() -> None:
    # Oversize > 2 MB
    big_payload = b"invoice_no,buyer_name,invoice_date,amount\n" + (b"A" * (2 * 1024 * 1024 + 64))
    invs, rejs, summary = load_csv(big_payload)
    assert invs == []
    assert "exceeds maximum allowed size" in summary["error"]

    # Empty bytes
    invs, rejs, summary = load_csv(b"   \n  ")
    assert invs == []
    assert "empty" in summary["error"].lower()

    # Invalid UTF-8 bytes
    invs, rejs, summary = load_csv(b"\xff\xfe\x00\x01")
    assert invs == []
    assert "UTF-8" in summary["error"]

    # Header only
    invs, rejs, summary = load_csv(b"invoice_no,buyer_name,invoice_date,amount\n")
    assert invs == []
    assert "zero invoice rows" in summary["error"].lower()

    # Row cap > 2000 rows
    rows_2001 = "\n".join(f"INV-{i},Buyer,2026-01-01,1000" for i in range(2001))
    invs, rejs, summary = load_csv(("invoice_no,buyer_name,invoice_date,amount\n" + rows_2001).encode("utf-8"))
    assert invs == []
    assert "2000" in summary["error"]

    # Missing required column
    invs, rejs, summary = load_csv(b"invoice_no,buyer_name\nINV-1,Acme\n")
    assert invs == []
    assert "Missing required column" in summary["error"]


def test_loader_bom_warnings_and_apply_state_dedup() -> None:
    csv_text = (
        "\ufeffinvoice_no,buyer_name,invoice_date,amount,written_agreement,agreed_credit_days,buyer_email,buyer_whatsapp\n"
        "INV-10,Future Corp,2099-01-01,10000,Y,60,bad-email,123\n"
    ).encode("utf-8")
    invs, rejs, summary = load_csv(csv_text)
    assert len(invs) == 1
    assert rejs == []
    assert len(summary["warnings"]) == 2
    assert any("buyer_email" in w for w in summary["warnings"])
    assert any("buyer_whatsapp" in w for w in summary["warnings"])

    state: dict = {}
    assert apply_csv_to_state(state, csv_text, "test.csv") is True
    # Duplicate upload bytes without force returns False without reparsing
    assert apply_csv_to_state(state, csv_text, "test.csv") is False
    assert apply_csv_to_state(state, csv_text, "test.csv", force=True) is True

    profile = load_sample_profile()
    assert profile["supplier_name"] == "Patil Precision Works"


def test_compact_email_and_whatsapp_and_all_stage_subjects() -> None:
    as_of = date(2026, 12, 8)
    settings = Settings(as_of_date=as_of, udyam_registered=True, supplier_name="Patil Precision Works")
    # Build 6 invoices spanning stage 0, 1, 2, 3, 4
    invs = [
        Invoice(invoice_no=f"INV-{i}", buyer_name="ManyInv Ltd", invoice_date=date(2026, 5, i), amount=50000.0)
        for i in range(1, 8)
    ]
    res = run_all(invs, settings)
    buyer = res.buyers[0]

    compact_em = compact_email_reminder(buyer, settings)
    assert "additional invoice(s)" in compact_em
    assert "Patil Precision Works" in compact_em

    compact_wa = compact_whatsapp_reminder(buyer, settings)
    assert len(compact_wa) <= WHATSAPP_MAX_CHARS

    subj = reminder_subject(buyer, settings)
    assert "Pre-filing notice" in subj

    msefc = msefc_case_summary(buyer, settings)
    assert "MSEFC Case Summary — Manyinv Ltd" in msefc


def test_empty_state_pages_render_without_exceptions() -> None:
    at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    # Switch straight to Dashboard before loading data
    at.switch_page("pages/1_Dashboard.py").run()
    assert not at.exception
    assert any("No invoices loaded yet" in h.value for h in at.html)

    # Switch straight to Buyer Detail before loading data
    at.switch_page("pages/2_Buyer_Detail.py").run()
    assert not at.exception
    assert any("No invoices loaded yet" in h.value for h in at.html)


def test_loader_and_deep_link_additional_edge_cases() -> None:
    import pytest

    # Empty validate_rows and non-bytes load_csv
    invs, rejs, _ = validate_rows([])
    assert invs == []
    assert rejs[0]["column"] == "file"

    invs_nb, rejs_nb, summary_nb = load_csv("not-bytes")  # type: ignore[arg-type]
    assert invs_nb == []
    assert "Invalid file payload" in summary_nb["error"]

    # Row-level invalid booleans, credit days, payment date ordering, and GSTIN
    csv_bad_rows = "\n".join(
        [
            "invoice_no,buyer_name,invoice_date,amount,written_agreement,agreed_credit_days,paid_amount,payment_date,buyer_gstin,buyer_unresponsive",
            "E-1,Alpha,2026-09-01,10000,MAYBE,,0,,,",
            "E-2,Alpha,2026-09-01,10000,Y,12.5,0,,,",
            "E-3,Alpha,2026-09-01,10000,Y,-5,0,,,",
            "E-4,Alpha,2026-09-01,10000,Y,30,5000,,27AABCA1234F1Z5,",
            "E-5,Alpha,2026-09-10,10000,Y,30,5000,2026-09-05,27AABCA1234F1Z5,",
            "E-6,Alpha,2026-09-01,10000,Y,30,0,,BADGSTIN,",
            "E-7,Alpha,2026-09-01,10000,Y,30,0,,,MAYBE",
        ]
    ).encode("utf-8")
    invs_bad, rejs_bad, _ = load_csv(csv_bad_rows)
    assert invs_bad == []
    assert [r["column"] for r in rejs_bad] == [
        "written_agreement",
        "agreed_credit_days",
        "agreed_credit_days",
        "payment_date",
        "payment_date",
        "buyer_gstin",
        "buyer_unresponsive",
    ]

    # Deep links error paths & leading-zero Indian WhatsApp normalization
    assert normalise_whatsapp_number("09876543210") == "919876543210"
    with pytest.raises(ValueError):
        normalise_whatsapp_number("9876543210\nBcc:evil")
    with pytest.raises(ValueError):
        build_gmail_compose_url("invalid-email", "Hi", "Body")
    with pytest.raises(ValueError):
        build_whatsapp_url("abc9876543210", "Hi")
    assert validate_external_draft("sms", "9876543210", None, "Hi")


def test_non_finite_format_inr_overflow_and_invalid_csv_preserves_data_source() -> None:
    from engine.constants import format_inr
    from engine.interest import compute_interest

    assert format_inr(float("inf")) == "N/A"
    assert format_inr(float("nan")) == "N/A"

    # Extreme principal must not raise ValueError in format_inr or emit non-finite interest
    interest_amt, _ = compute_interest(1e308, date(2024, 1, 1), date(2028, 1, 1), 0.065)
    assert isinstance(format_inr(interest_amt), str)

    valid_csv = b"invoice_no,buyer_name,invoice_date,amount\nINV-1,Alpha,2026-09-01,10000\n"
    bad_csv = b"invoice_no,buyer_name\nINV-2,Beta\n"
    state: dict = {}
    assert apply_csv_to_state(state, valid_csv, "good.csv") is True
    nonce_before = state["dataset_nonce"]
    assert state["data_source"] == "good.csv"
    assert apply_csv_to_state(state, bad_csv, "bad.csv") is False
    assert state["data_source"] == "good.csv"
    assert state["dataset_nonce"] == nonce_before
