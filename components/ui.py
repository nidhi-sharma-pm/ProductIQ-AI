"""Reusable presentation components with native Streamlit controls."""
from html import escape
from pathlib import Path
import streamlit as st
from services.data_loading import clear_data_cache
from utils.navigation import SCREENS

ICONS = {
    "complaints": '<path d="M5 3h14v14H9l-4 4V3Z"/><path d="M9 7h6M9 11h6"/>',
    "companies": '<path d="M4 21V5h10v16M14 10h6v11M2 21h20M8 9h2M8 13h2M8 17h2M17 14h1M17 18h1"/>',
    "issues": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    "timely": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "progress": '<circle cx="12" cy="12" r="9"/><path d="M12 6v6h5"/>',
    "late": '<circle cx="12" cy="12" r="9"/><path d="M12 6v7M12 17h.01"/>',
    "evidence": '<path d="M6 3h12v18l-6-4-6 4V3Z"/>',
    "records": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 7h8M8 12h8M8 17h5"/>',
    "feedback": '<path d="M3 4h18v13H8l-5 4V4Z"/><path d="M7 8h10M7 12h6"/>',
    "intents": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="m12 12 7-7"/>',
    "rating": '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9L12 3Z"/>',
}


def sidebar_brand():
    assets = Path(__file__).resolve().parents[1] / "assets"
    st.logo(str(assets / "logo.svg"), icon_image=str(assets / "mark.svg"), size="large")


def pill(label, tone="accent"):
    suffix = {"accent": "", "positive": " iq-pill-positive", "neutral": " iq-pill-neutral", "warning": " iq-pill-warning"}[tone]
    st.markdown(f'<span class="iq-pill{suffix}">{escape(label)}</span>', unsafe_allow_html=True)


def refresh_data():
    clear_data_cache()
    st.session_state["data_refresh_notice"] = True


def page_header(title, subtitle, section="Workspace", refresh=False):
    if section:
        st.markdown(f'<div class="iq-eyebrow">{escape(section)}</div>', unsafe_allow_html=True)
    left, right = st.columns([5, 1.25], vertical_alignment="center")
    with left:
        st.title(title)
        st.markdown(f'<p class="iq-subtitle">{escape(subtitle)}</p>', unsafe_allow_html=True)
    if refresh:
        with right:
            st.button("Refresh data", icon=":material/refresh:", on_click=refresh_data, width="stretch", help="Reload local processed files. This does not run preprocessing.")
    if st.session_state.pop("data_refresh_notice", False):
        st.toast("Local data cache cleared. Reloading available local files.")


def kpi_card(key, label, value, context, help_text):
    with st.container(border=True, key="kpi_" + key):
        st.markdown(f'<div class="iq-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[key]}</svg></div>', unsafe_allow_html=True)
        st.metric(label, value, help=help_text)
        st.caption(context)


def discovery_card(title, description):
    screen = SCREENS[title]
    with st.container(border=True, key="feature_" + screen.path.split("/")[-1].removesuffix(".py")):
        st.page_link(screen.path, label=title, icon=screen.icon, width="stretch")
        st.caption(description)
        pill("Coming soon", "neutral")


def placeholder(title, description, intended, section):
    page_header(title, description, section="")
    with st.container(border=True, key="placeholder"):
        pill("Coming soon", "neutral")
        st.write(intended)
        st.caption("This page will be implemented in a subsequent Week 1 prompt.")
        st.page_link("pages/dashboard.py", label="Back to Overview", icon=":material/arrow_back:")


def dataset_empty_state(result):
    if result.status == "Needs attention":
        st.warning(result.message)
    else:
        st.info(result.message)
    if result.spec.is_synthetic:
        st.caption('Expected bundled demo file: demo_data/'+result.spec.path.name+'. Restore the public demo assets, then refresh data.')
    else:
        st.caption("Expected local file: data/processed/cfpb_cleaned.csv. Create it with the existing preprocessing pipeline, then refresh data.")
