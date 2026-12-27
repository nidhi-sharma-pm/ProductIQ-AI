"""ProductIQ AI entry point: shared styling and one native navigation menu."""

import streamlit as st
from components.ui import sidebar_brand
from utils.navigation import NAVIGATION
from utils.theme import apply_styles
from components.dataset_controls import dataset_selector
from services.runtime_config import data_mode,paid_ai_enabled


def main():
    st.set_page_config(page_title="ProductIQ AI", page_icon=":material/insights:", layout="wide", initial_sidebar_state="expanded")
    apply_styles()
    if data_mode()=='demo':
        st.info('Public demo: built-in datasets are entirely synthetic, not real CFPB or BANKING77 records. Uploads stay in your session; avoid sensitive information.')
    from components.import_workspace import preserve_import_controls
    preserve_import_controls()
    from components.prd_studio import preserve_prd_controls
    preserve_prd_controls()
    sidebar_brand()
    pages = [st.Page(screen.path, title=screen.title, icon=screen.icon, default=screen.default) for screen in NAVIGATION]
    page = st.navigation({'Workspace': pages[:-1], 'Utilities': pages[-1:]}, position="sidebar", expanded=True)
    dataset_selector('banking77' if page.title == 'Customer Explorer' else 'cfpb')
    with st.sidebar:
        st.caption('Synthetic demo data' if data_mode()=='demo' else 'Owner-enabled local datasets')
        st.caption('Paid AI: enabled by owner' if paid_ai_enabled() else 'Paid AI: disabled')
        st.caption("PRODUCT INTELLIGENCE WORKSPACE")
        st.caption("Turn customer feedback into evidence-backed product decisions.")
    page.run()


if __name__ == "__main__":
    main()
