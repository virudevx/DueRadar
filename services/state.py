"""Shared Streamlit session-state initialization, caching, and dataset sync helpers."""

from datetime import date
import hashlib
import json
from typing import Any

import streamlit as st

from engine.models import EngineResult, Invoice, Settings
from engine.pipeline import run_all
from services.loader import (
    apply_csv_to_state,
    load_sample_csv,
    load_sample_profile,
    sync_buyer_contacts_from_invoices,
)

DEFAULT_DEMO_AS_OF = date(2026, 12, 8)


def default_settings(profile: dict[str, Any]) -> Settings:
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
def cached_run_all(input_hash: str, invoices_json: str, settings_json: str) -> dict[str, Any]:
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
        st.session_state["settings"] = default_settings(st.session_state["profile"])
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
            raw_result = cached_run_all(input_hash, invoices_json, settings_json)
            st.session_state["result"] = EngineResult.model_validate(raw_result)
            st.session_state["_engine_hash"] = input_hash
        except (ValueError, TypeError, KeyError):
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
        st.session_state.pop("last_upload_digest", None)
        st.session_state.pop("_home_uploader_had_file", None)
        st.session_state.pop("dashboard_upload_flash", None)
        st.session_state["uploader_nonce"] = st.session_state.get("uploader_nonce", 0) + 1
        if invoices:
            st.session_state["selected_buyer"] = None
        sync_buyer_contacts_from_invoices(st.session_state, invoices)
        init_and_sync_state()


def handle_csv_bytes(file_bytes: bytes, source_name: str) -> bool:
    """Validate uploaded CSV bytes via services.loader and store in session."""
    with st.spinner("Validating CSV and running recovery engine..."):
        loaded = apply_csv_to_state(st.session_state, file_bytes, source_name)
        if loaded:
            init_and_sync_state()
        return loaded
