"""Week 1 Overview: one filtered CFPB selection drives every result."""
import streamlit as st
from components.ui import page_header, pill, dataset_empty_state
from components.filters import complaint_filters
from components.overview import summary_cards, analytics_charts, key_insights
from services.data_loading import load_dataset
from services.dashboard_analytics import date_bounds, filter_complaints, monthly_complaints



def main():
    page_header("Overview", "Understand customer complaints and discover opportunities for product improvement.", section="", refresh=True)
    result = load_dataset("cfpb")
    if result.status != "Available":
        dataset_empty_state(result)
    else:
        frame = result.frame
        source, coverage = st.columns([1, 3], vertical_alignment="center")
        with source:
            pill(result.spec.name if result.spec.is_synthetic else "CFPB · Consumer complaints")
        bounds = date_bounds(frame)
        with coverage:
            st.caption(f"Dataset coverage: {bounds[0]:%d %b %Y} – {bounds[1]:%d %b %Y} · UTC" if bounds else "Dataset coverage: no valid received dates available")
        company, dates, issue, error = complaint_filters(frame)
        if error:
            st.warning(error)
        else:
            selected = filter_complaints(frame, company=company, date_range=dates, issue=issue)
            if selected.empty:
                st.info("No complaints match these filters. Change a selection or choose Reset filters.")
            else:
                if frame["date_received"].isna().any():
                    st.caption("Undated complaints are retained in the full-date view and excluded when the date range is narrowed.")
                summary_cards(selected)
                monthly = monthly_complaints(selected, date_range=dates, reference=frame)
                analytics_charts(selected, monthly)
                key_insights(selected, monthly)


from services.dataset_manager import use_adaptive_page
if use_adaptive_page(st.session_state, "overview"):
    from components.adaptive_workspace import render_adaptive
    render_adaptive("overview")
else:
    main()
