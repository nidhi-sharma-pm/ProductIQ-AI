"""BANKING77 customer research workspace; CFPB is never loaded here."""
import streamlit as st
from components.ui import pill, kpi_card
from components.explorer_workspace import (
    INFO, EXPLORER_TABS, switch_tab, search_filters, browse_queries, intent_analysis,
    saved_workspace, research_panel,
)
from services.data_loading import load_dataset
from services.evidence import evidence_store


def main():
    from services.dataset_manager import use_adaptive_page
    if use_adaptive_page(st.session_state, 'explorer'):
        from components.adaptive_workspace import render_adaptive
        render_adaptive('explorer')
        return
    store = evidence_store(st.session_state)
    result = load_dataset("banking77")
    title, action = st.columns([4, 1.5], vertical_alignment="center")
    with title:
        st.title("Customer Explorer")
        st.caption("Explore customer needs, understand intent and discover evidence for product improvements.")
    with action:
        if result.status == "Available":
            st.button(f"Saved Evidence ({len(store['items'])})", key="ce_saved_button", on_click=switch_tab, args=("Saved Evidence",), icon=":material/bookmarks:", width="stretch")
    pill(result.spec.name if result.spec.is_synthetic else "BANKING77 • Labelled Customer Queries")
    if result.spec.is_synthetic:
        st.caption('Entirely fictional demo queries using a small compatible intent vocabulary. These are not BANKING77 training records.')
    st.caption("Training examples, not market demand, complaint volumes, or unique customers.", help=INFO)
    if result.status != "Available":
        st.info(result.message)
        st.subheader("Saved Evidence")
        saved_workspace(return_to_explorer=False)
        return
    frame = result.frame
    filtered = search_filters(frame)
    st.caption(f"Showing {len(filtered):,} of {len(frame):,} customer queries.")
    cards = [
        ("complaints", "Customer Queries", f"{len(filtered):,}", "Filtered labelled demo examples" if result.spec.is_synthetic else "Filtered labelled training examples", "This is dataset coverage, not live demand or unique customers."),
        ("issues", "Unique Intents", f"{filtered.category.nunique():,}", "Original labels in this selection", "Counts distinct original BANKING77 intents, displayed using readable labels."),
        ("companies", "Business Categories", f"{filtered.business_category.nunique():,}", "Existing ProductIQ business groups", "Uses the versioned mapping already applied during preprocessing; no new mapping is created."),
        ("evidence", "Saved Evidence", f"{len(store['items']):,}", "Saved across filters in this session", "Saved examples and notes remain until removed, cleared, or this session ends."),
    ]
    for column, values in zip(st.columns(4), cards):
        with column:
            kpi_card(*values)
    explorer, analysis, evidence = st.tabs(EXPLORER_TABS, key="ce_tab", on_change="rerun")
    # All controls remain mounted; the active tab controls research context.
    with explorer:
        browse_focus = browse_queries(frame, filtered)
    with analysis:
        analysis_focus = intent_analysis(frame, filtered)
    with evidence:
        saved_workspace()
    active = st.session_state.get("ce_tab", EXPLORER_TABS[0])
    focus = browse_focus if active == "Customer Explorer" and browse_focus else analysis_focus
    research_panel(filtered, focus)


main()
