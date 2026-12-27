"""Reusable native filter bar. Reset changes only widget state, never CSVs."""
import streamlit as st
from services.dashboard_analytics import date_bounds, validate_date_range

FILTER_KEYS = ("overview_company", "overview_dates", "overview_issue")


def reset_filters():
    for key in FILTER_KEYS:
        st.session_state.pop(key, None)


def complaint_filters(frame):
    bounds = date_bounds(frame)
    with st.container(border=True, key="filters"):
        companies, dates, issues, reset = st.columns([2, 2.5, 2.5, 1.2], vertical_alignment="bottom")
        with companies:
            company = st.selectbox("Company", [None, *sorted(frame["company"].dropna().unique())], format_func=lambda value: "All companies" if value is None else value, key="overview_company")
        with dates:
            selected_dates = st.date_input("Date range", value=bounds, min_value=bounds[0] if bounds else None, max_value=bounds[1] if bounds else None, disabled=bounds is None, format="DD/MM/YYYY", key="overview_dates")
        with issues:
            issue = st.selectbox("Issue category", [None, *sorted(frame["issue"].dropna().unique())], format_func=lambda value: "All issues" if value is None else value, key="overview_issue")
        with reset:
            st.button("Reset filters", icon=":material/restart_alt:", on_click=reset_filters, width="stretch")
    if bounds is None:
        return company, None, issue, None
    try:
        return company, validate_date_range(selected_dates), issue, None
    except ValueError as error:
        return company, None, issue, str(error)
