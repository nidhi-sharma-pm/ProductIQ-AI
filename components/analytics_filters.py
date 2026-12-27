"""Independent, cascading filters for Complaint Analytics; Overview is unchanged."""
from dataclasses import replace
import streamlit as st
from services.dashboard_analytics import date_bounds, validate_date_range
from services.complaint_analytics import AnalyticsFilters, MISSING, apply_filters, options

KEYS = ["ca_companies", "ca_dates", "ca_issue", "ca_sub_issue", "ca_state", "ca_response", "ca_timely", "ca_search"]


def reset_analytics_filters():
    for key in KEYS:
        st.session_state.pop(key, None)


def cascading_select(label, choices, key, all_label, missing_label="Not recorded"):
    if st.session_state.get(key) not in [None, *choices]:
        st.session_state[key] = None
    return st.selectbox(label, [None, *choices], key=key,
                        format_func=lambda value: all_label if value is None else (missing_label if value == MISSING else str(value)))


def analytics_filters(frame):
    bounds = date_bounds(frame)
    error = None
    with st.container(border=True, key="filters_ca"):
        first, second, third, fourth = st.columns([2.5, 2.5, 3, 1.4], vertical_alignment="bottom")
        with first:
            choices = options(frame, "company")
            if "ca_companies" in st.session_state:
                pruned = [value for value in st.session_state.ca_companies if value in choices]
                if pruned != st.session_state.ca_companies:
                    st.session_state.ca_companies = pruned
            companies = st.multiselect("Company", choices, placeholder="All companies", key="ca_companies", format_func=lambda value: "Not recorded" if value == MISSING else value)
        with second:
            raw_dates = st.date_input("Date range", value=bounds, min_value=bounds[0] if bounds else None, max_value=bounds[1] if bounds else None,
                                      disabled=bounds is None, format="DD/MM/YYYY", key="ca_dates")
            try:
                dates = validate_date_range(raw_dates) if bounds else None
            except ValueError as exc:
                dates, error = None, str(exc)
        spec = AnalyticsFilters(companies=tuple(companies), dates=dates)
        base = apply_filters(frame, spec)
        with third:
            issue = cascading_select("Issue category", options(base, "issue"), "ca_issue", "All issues", "Unspecified issue")
            spec = replace(spec, issue=issue)
            base = apply_filters(frame, spec)
        with fourth:
            st.button("Reset all filters", icon=":material/restart_alt:", on_click=reset_analytics_filters, width="stretch")
        with st.expander("More filters"):
            sub, state, response, timely = st.columns(4)
            with sub:
                value = cascading_select("Sub-issue", options(base, "sub_issue"), "ca_sub_issue", "All sub-issues", "Unspecified")
                spec = replace(spec, sub_issue=value)
                base = apply_filters(frame, spec)
            with state:
                value = cascading_select("State", options(base, "state"), "ca_state", "All states", "Unknown / not recorded")
                spec = replace(spec, state=value)
                base = apply_filters(frame, spec)
            with response:
                value = cascading_select("Company response", options(base, "company_response_to_consumer"), "ca_response", "All responses")
                spec = replace(spec, response=value)
                base = apply_filters(frame, spec)
            with timely:
                value = cascading_select("Timely response", sorted(base.timely_response_standardized.fillna("unknown").unique()), "ca_timely", "All timely flags")
                spec = replace(spec, timely=value)
        st.caption("Options narrow from left to right. Changing an upstream choice clears downstream values that no longer apply. Empty company selection means all companies.")
    return spec, error
