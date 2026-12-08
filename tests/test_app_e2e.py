"""End-to-end Streamlit AppTest and security regression tests."""

from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

from services.ai import is_ai_available, parse_messy_text, polish_reminder
from services.loader import rejections_to_safe_csv_bytes, sanitize_csv_cell


ROOT_DIR = Path(__file__).resolve().parent.parent


def test_app_e2e_sample_flow_settings_recompute_and_zero_css_leaks() -> None:
    at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    # Simulate prior CSV upload digest before loading sample data -> ensures nonce resets & digest clears
    at.session_state["last_upload_digest"] = "dummy-digest"

    # Click Load sample data -> navigates to Dashboard
    load_btn = next(b for b in at.button if "Load sample" in b.label)
    load_btn.click().run()
    assert not at.exception
    assert "last_upload_digest" not in at.session_state
    assert at.session_state["uploader_nonce"] >= 1
    assert any("₹38,00,000.00" in h.value for h in at.html)

    # Switch to Buyer Detail -> confirm priority ring, Gmail/WhatsApp tabs, and MSEFC summary
    at.switch_page("pages/2_Buyer_Detail.py").run()
    assert not at.exception
    assert any("Sahyadri Auto Components Pvt Ltd" in h.value for h in at.html)
    assert any("Priority score" in h.value for h in at.html)

    # Switching invoice updates payment balance & max dynamically, and recording shows confirmation banner
    inv_sel = next(s for s in at.selectbox if s.label == "Invoice")
    inv_sel.select("PPW/26-27/058").run()
    assert not at.exception
    pay_num = next(n for n in at.number_input if "Payment received" in n.label)
    assert "4,20,000.00" in pay_num.label
    assert pay_num.value == 420000.0

    record_btn = next(b for b in at.button if "Record payment" in b.label)
    record_btn.click().run()
    assert not at.exception
    assert any("Recorded payment of ₹4,20,000.00 for PPW/26-27/058" in h.value for h in at.html)
    assert any("₹11,60,000.00" in h.value for h in at.html)
    assert at.session_state["result"].buyers[0].outstanding == 1160000.0

    # Generate MSEFC summary
    msefc_btn = next(b for b in at.button if "Generate MSEFC case summary" in b.label)
    msefc_btn.click().run()
    assert not at.exception
    assert any("MSEFC Case Summary" in md.value for md in at.markdown)

    # Switch to Settings -> change bank rate and as-of date -> verify Dashboard recalculates
    at.switch_page("pages/3_Settings.py").run()
    assert not at.exception
    bank_input = next(n for n in at.number_input if "Bank Rate" in n.label)
    bank_input.set_value(8.0).run()
    assert not at.exception
    date_input = next(d for d in at.date_input if "As-of date" in d.label)
    date_input.set_value(date(2027, 1, 8)).run()
    assert not at.exception

    at.switch_page("pages/1_Dashboard.py").run()
    assert not at.exception
    assert any("24.00%" in h.value for h in at.html)

    # Switch to About -> verify stat tiles and zero CSS leaks
    at.switch_page("pages/4_About.py").run()
    assert not at.exception
    assert any("45 days" in h.value for h in at.html)
    for md in at.markdown:
        assert "code, pre, .dr-mono" not in md.value
        assert "stAppViewContainer" not in md.value


def test_csv_formula_injection_neutralized_on_rejection_export() -> None:
    assert sanitize_csv_cell("=CMD('calc')") == "'=CMD('calc')"
    assert sanitize_csv_cell("  =CMD('calc')") == "'  =CMD('calc')"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-100") == "'-100"
    assert sanitize_csv_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_csv_cell("normal text") == "normal text"
    assert rejections_to_safe_csv_bytes([]) == b"row,column,value,message\n"

    raw = rejections_to_safe_csv_bytes(
        [{"row": 2, "column": "buyer_name", "value": '=HYPERLINK("x")', "message": "Invalid"}]
    ).decode("utf-8")
    assert "'=HYPERLINK" in raw


def test_no_unsafe_allow_html_remains_in_ui_files() -> None:
    root = Path(__file__).resolve().parent.parent
    files = [root / "app.py", *(root / "pages").glob("*.py"), *(root / "services").glob("*.py")]
    for py_file in files:
        content = py_file.read_text(encoding="utf-8")
        assert "unsafe_allow_html" not in content, f"Found unsafe_allow_html in {py_file}"


def test_optional_ai_stubs_are_disabled_and_safe() -> None:
    assert is_ai_available() is False
    assert parse_messy_text("INV-1 ₹50000") is None
    assert polish_reminder("Draft text", "firm") is None


def test_dashboard_empty_sample_load_and_contact_resync_across_datasets() -> None:
    from services.loader import apply_csv_to_state

    at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    # Empty Dashboard -> Load sample data must immediately populate EngineResult and KPI cards
    at.switch_page("pages/1_Dashboard.py").run()
    load_btn = next(b for b in at.button if "Load sample" in b.label)
    load_btn.click().run()
    assert not at.exception
    assert any("₹38,00,000.00" in h.value for h in at.html)

    # Visit Buyer Detail when buyer has blank contact info in sample data
    at.switch_page("pages/2_Buyer_Detail.py").run()
    assert not at.exception
    email_inp = next(t for t in at.text_input if t.label == "Buyer email address")
    assert email_inp.value == ""

    # Upload a fresh CSV providing email & WhatsApp for the same buyer -> Buyer Detail must reflect new contacts
    csv_updated = (
        "invoice_no,buyer_name,invoice_date,amount,buyer_email,buyer_whatsapp\n"
        "PPW/26-27/041,Sahyadri Auto Components Pvt Ltd,2026-07-17,980000,new@sahyadri.in,9876543210\n"
    ).encode("utf-8")
    assert apply_csv_to_state(at.session_state, csv_updated, "updated.csv", force=True) is True
    at.switch_page("pages/2_Buyer_Detail.py").run()
    assert not at.exception
    email_inp_after = next(t for t in at.text_input if t.label == "Buyer email address")
    wa_inp_after = next(t for t in at.text_input if "Buyer WhatsApp number" in t.label)
    assert email_inp_after.value == "new@sahyadri.in"
    assert wa_inp_after.value == "919876543210"


def test_future_dated_invoice_payment_form_warning_without_crash() -> None:
    from engine.models import Invoice

    at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=20)
    at.run()
    at.session_state["invoices"] = [
        Invoice(
            invoice_no="FUT-1",
            buyer_name="Future Buyer Ltd",
            invoice_date=date(2099, 1, 1),
            amount=500.0,
        )
    ]
    at.switch_page("pages/2_Buyer_Detail.py").run()
    assert not at.exception

    record_btn = next(b for b in at.button if "Record payment" in b.label)
    record_btn.click().run()
    assert not at.exception
    assert any("after As-of date" in h.value for h in at.html)
