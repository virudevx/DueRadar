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

    # Click Load sample data -> navigates to Dashboard
    load_btn = next(b for b in at.button if "Load sample" in b.label)
    load_btn.click().run()
    assert not at.exception
    assert any("₹38,00,000.00" in h.value for h in at.html)

    # Switch to Buyer Detail -> confirm priority ring, Gmail/WhatsApp tabs, and MSEFC summary
    at.switch_page("pages/2_Buyer_Detail.py").run()
    assert not at.exception
    assert any("Sahyadri Auto Components Pvt Ltd" in h.value for h in at.html)
    assert any("Priority score" in h.value for h in at.html)

    # Mark partial/full payment on first open invoice -> triggers recompute
    record_btn = next(b for b in at.button if "Record payment" in b.label)
    record_btn.click().run()
    assert not at.exception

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
