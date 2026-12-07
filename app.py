"""DuesRadar — Streamlit multipage entry point, state sync, and CSV upload home."""

from datetime import date
import hashlib
import json
from typing import Any

import pandas as pd
import streamlit as st

from engine.constants import RATE_MULTIPLIER, format_inr
from engine.models import EngineResult, Invoice, Settings
from engine.pipeline import run_all
from services.loader import (
    SAMPLE_CSV_PATH,
    apply_csv_to_state,
    load_sample_csv,
    load_sample_profile,
    rejections_to_safe_csv_bytes,
    sync_buyer_contacts_from_invoices,
)
from services.ui import (
    banner_html,
    inject_theme_css,
    render_footer,
    render_sidebar_supplier,
    status_chips_html,
)

DEFAULT_DEMO_AS_OF = date(2026, 12, 8)


def _default_settings(profile: dict[str, Any]) -> Settings:
    """Build default Settings from profile JSON."""
    return Settings(
        as_of_date=DEFAULT_DEMO_AS_OF,
        supplier_name=profile.get("supplier_name", "Patil Precision Works"),
        supplier_classification=profile.get("classification", "Small"),
        supplier_is_trader=bool(profile.get("is_trader", False)),
        udyam_registered=bool(profile.get("udyam_registered", True)),
        udyam_no=profile.get("udyam_no"),
    )


@st.cache_data(show_spinner=False)
def _cached_run_all(input_hash: str, invoices_json: str, settings_json: str) -> dict[str, Any]:
    """Run deterministic engine pipeline, cached by SHA-256 of inputs."""
    _ = input_hash
    invoices = [Invoice.model_validate(item) for item in json.loads(invoices_json)]
    settings = Settings.model_validate_json(settings_json)
    return run_all(invoices, settings).model_dump()


def init_and_sync_state() -> None:
    """Initialize session state keys and recompute EngineResult if inputs changed."""
    if "profile" not in st.session_state:
        st.session_state["profile"] = load_sample_profile()
    if "settings" not in st.session_state:
        st.session_state["settings"] = _default_settings(st.session_state["profile"])
    if "invoices" not in st.session_state:
        st.session_state["invoices"] = []
    if "result" not in st.session_state:
        st.session_state["result"] = None
    if "buyer_contacts" not in st.session_state:
        st.session_state["buyer_contacts"] = {}

    invoices: list[Invoice] = st.session_state["invoices"]
    settings: Settings = st.session_state["settings"]

    if not invoices:
        st.session_state["result"] = None
        st.session_state["_engine_hash"] = None
        return

    invoices_json = json.dumps([inv.model_dump(mode="json") for inv in invoices], sort_keys=True)
    settings_json = settings.model_dump_json()
    input_hash = hashlib.sha256((invoices_json + "|" + settings_json).encode("utf-8")).hexdigest()

    if st.session_state.get("_engine_hash") != input_hash or st.session_state["result"] is None:
        try:
            raw_result = _cached_run_all(input_hash, invoices_json, settings_json)
            st.session_state["result"] = EngineResult.model_validate(raw_result)
            st.session_state["_engine_hash"] = input_hash
        except Exception:
            st.session_state["result"] = None
            st.session_state["_engine_hash"] = None
            st.session_state["engine_error"] = (
                "Unable to evaluate the loaded invoices. Please check your data or reset to sample defaults."
            )


def load_sample_into_session() -> None:
    """Load data/sample_invoices.csv via services.loader and sync state."""
    with st.spinner("Loading sample dataset and computing statutory clocks..."):
        invoices, rejections, summary = load_sample_csv()
        st.session_state["invoices"] = invoices
        st.session_state["upload_rejections"] = rejections
        st.session_state["upload_summary"] = summary
        st.session_state["data_source"] = "sample"
        if invoices:
            st.session_state["selected_buyer"] = None
        sync_buyer_contacts_from_invoices(st.session_state, invoices)
        init_and_sync_state()


def handle_csv_bytes(file_bytes: bytes, source_name: str) -> None:
    """Validate uploaded CSV bytes via services.loader and store in session."""
    with st.spinner("Validating CSV and running recovery engine..."):
        if apply_csv_to_state(st.session_state, file_bytes, source_name):
            init_and_sync_state()


def render_home() -> None:
    """Render the DuesRadar Home page for CSV upload or sample loading."""
    st.title("DuesRadar")
    st.html(
        '<p style="color:#9AA4B5;font-size:1rem;max-width:52rem;margin-top:-0.35rem;">'
        "Delayed-payment recovery copilot for Indian micro and small suppliers: "
        "track 45-day MSMED Act due dates, compound Section 16 statutory interest, "
        "Section 43B(h) buyer tax exposure, and MSEFC-ready notices."
        "</p>"
    )

    settings: Settings = st.session_state["settings"]
    st.html(
        status_chips_html(
            [
                (f"Active supplier: {settings.supplier_name} ({settings.supplier_classification})", False),
                (f"As-of date {settings.as_of_date.isoformat()}", False),
                (f"RBI bank rate assumption {settings.bank_rate * 100:.2f}% p.a.", False),
                (f"Section 16 rate {settings.bank_rate * RATE_MULTIPLIER * 100:.2f}% p.a.", True),
            ]
        )
    )

    if not st.session_state.get("invoices"):
        st.html(
            banner_html(
                "30-second tour: 1) Click Load sample data → 2) Inspect the top-priority buyer → "
                "3) Adjust As-of date or bank rate in Settings, or draft a Gmail/WhatsApp notice.",
                kind="info",
                title="First time here?",
            )
        )

    if st.session_state.get("engine_error"):
        st.html(banner_html(st.session_state.pop("engine_error"), kind="error"))

    col_upload, col_sample = st.columns(2, gap="medium")

    with col_upload:
        with st.container(border=True):
            st.header("Upload invoices CSV")
            st.caption("CSV only · max 2 MB · up to 2,000 rows")
            uploaded = st.file_uploader(
                "Choose a CSV file (max 2 MB, 2,000 rows)",
                type=["csv"],
                help=(
                    "Required columns: invoice_no, buyer_name, invoice_date, amount. "
                    "Optional: buyer_gstin, buyer_email, buyer_whatsapp, acceptance_date, "
                    "written_agreement, agreed_credit_days, paid_amount, payment_date."
                ),
            )
            if uploaded is not None:
                handle_csv_bytes(uploaded.getvalue(), uploaded.name)

    with col_sample:
        with st.container(border=True):
            st.html(
                '<div style="background:linear-gradient(135deg,#7EE8B0 0%,#C8F31D 60%,#C8F31D 100%);border-radius:16px;padding:1.35rem;color:#0A0D14;margin-bottom:0.85rem;">'
                '<div style="font-size:0.72rem;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;opacity:0.8;">Instant demo ledger</div>'
                '<h2 style="font-size:1.55rem !important;font-weight:800 !important;letter-spacing:-0.02em;margin:0.25rem 0 0.4rem 0;color:#0A0D14 !important;">Try with sample dataset</h2>'
                '<div style="font-size:0.92rem;line-height:1.45;color:rgba(10,13,20,0.88);">'
                "Load 18 realistic invoices across 6 buyers for Patil Precision Works (Pune Udyam Small manufacturer)."
                "</div></div>"
            )
            if st.button("Load sample data →", type="primary", width="stretch"):
                load_sample_into_session()
                st.switch_page("pages/1_Dashboard.py")

    summary = st.session_state.get("upload_summary")
    rejections = st.session_state.get("upload_rejections") or []
    if summary is not None:
        imported = summary.get("imported", 0)
        rejected = summary.get("rejected", 0)
        msg = f"{imported} rows imported, {rejected} rejected"
        if summary.get("error"):
            st.html(banner_html(f"{msg} — {summary['error']}", kind="error"))
        elif rejected > 0:
            st.html(banner_html(msg, kind="warning"))
        else:
            st.html(banner_html(msg, kind="success"))

        for warn in summary.get("warnings") or []:
            st.html(banner_html(warn, kind="warning"))

        if rejections:
            rej_df = pd.DataFrame(rejections)
            with st.expander(f"Rejected rows ({len(rejections)})", expanded=True):
                st.dataframe(rej_df, width="stretch", hide_index=True)
                st.download_button(
                    label="Download rejection list (CSV)",
                    data=rejections_to_safe_csv_bytes(rejections),
                    file_name="duesradar_rejections.csv",
                    mime="text/csv",
                )

    result: EngineResult | None = st.session_state.get("result")
    if result is not None and result.buyers:
        with st.container(border=True):
            c_info, c_btn = st.columns([3, 1])
            with c_info:
                st.markdown(
                    f"**Loaded {result.totals['invoice_count']} valid invoices across "
                    f"{result.totals['buyer_count']} buyers.**"
                )
                st.html(
                    f"<span style='color:#9AA4B5;font-size:0.88rem;'>"
                    f"Total principal {format_inr(result.totals['outstanding'])} · "
                    f"Statutory interest {format_inr(result.totals['interest'])}</span>"
                )
            with c_btn:
                if st.button("Open Dashboard →", type="primary", width="stretch"):
                    st.switch_page("pages/1_Dashboard.py")

    with st.expander("CSV format guide & sample template"):
        st.markdown(
            """
- **Required columns:** `invoice_no`, `buyer_name`, `invoice_date`, `amount`
- **Optional columns:** `buyer_gstin`, `buyer_email`, `buyer_whatsapp`, `acceptance_date`, `written_agreement` (`Y`/`N`), `agreed_credit_days`, `paid_amount`, `payment_date`
- **Accepted dates:** `YYYY-MM-DD` or `DD/MM/YYYY`
- **Limits:** max `2 MB`, max `2,000` rows; duplicate `invoice_no` for the same buyer is rejected.
            """
        )
        if SAMPLE_CSV_PATH.exists():
            st.download_button(
                label="Download sample CSV template",
                data=SAMPLE_CSV_PATH.read_bytes(),
                file_name="sample_invoices.csv",
                mime="text/csv",
            )

    render_footer()


st.set_page_config(page_title="DuesRadar", layout="wide")
inject_theme_css()
init_and_sync_state()
render_sidebar_supplier(st.session_state.get("settings"))

pages = [
    st.Page(render_home, title="Home", default=True),
    st.Page("pages/1_Dashboard.py", title="Dashboard"),
    st.Page("pages/2_Buyer_Detail.py", title="Buyer Detail"),
    st.Page("pages/3_Settings.py", title="Settings"),
    st.Page("pages/4_About.py", title="About"),
]
nav = st.navigation(pages)
nav.run()
