"""DuesRadar — Streamlit multipage application entry point."""

import streamlit as st

DISCLAIMER = (
    "DuesRadar provides calculations and drafts for information only. "
    "It is not legal or tax advice. Verify figures with a chartered accountant before filing."
)


def render_footer() -> None:
    """Render the mandatory informational disclaimer on every page."""
    st.divider()
    st.caption(DISCLAIMER)


def render_home() -> None:
    """Render the Phase 0 landing view with upload/sample session flags."""
    st.title("DuesRadar")
    st.write(
        "Delayed-payment recovery copilot for Indian micro and small suppliers "
        "under the MSMED Act and Section 43B(h)."
    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Upload invoices CSV", type="primary", use_container_width=True):
            st.session_state["entry_action"] = "upload_csv"
            st.info("Upload invoices CSV selected (CSV loader wired in Phase 2/3).")
    with col2:
        if st.button("Load sample data", use_container_width=True):
            st.session_state["entry_action"] = "load_sample"
            st.info("Load sample data selected (sample dataset wired in Phase 2/3).")

    render_footer()


st.set_page_config(page_title="DuesRadar", layout="wide")

pages = [
    st.Page(render_home, title="Home", default=True),
    st.Page("pages/1_Dashboard.py", title="Dashboard"),
    st.Page("pages/2_Buyer_Detail.py", title="Buyer Detail"),
    st.Page("pages/3_Settings.py", title="Settings"),
    st.Page("pages/4_About.py", title="About"),
]
nav = st.navigation(pages)
nav.run()
