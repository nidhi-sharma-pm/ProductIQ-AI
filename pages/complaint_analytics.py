"""Complaint investigation workspace, using CFPB only."""
import streamlit as st
from components.ui import page_header, dataset_empty_state
from components.analytics_filters import analytics_filters
from components.complaint_charts import local_basemap
from components.complaint_panels import kpi_summary, issue_panel, company_panel, response_panel, findings_panel, underlying_records
from services.data_loading import load_dataset
from services.dashboard_analytics import monthly_complaints
from services.complaint_analytics import TAB_NAMES, apply_filters, issue_growth, key_findings, csv_bytes


def main():
    from services.dataset_manager import use_adaptive_page
    if use_adaptive_page(st.session_state, 'complaints'):
        from components.adaptive_workspace import render_adaptive
        render_adaptive('complaints')
        return
    page_header("Complaint Analytics", "Explore complaint patterns, identify emerging issues and investigate customer pain points.", section="")
    result = load_dataset("cfpb")
    if result.status != "Available":
        dataset_empty_state(result)
        return
    frame = result.frame
    summary, download = st.columns([4, 1.4], vertical_alignment="center")
    with summary:
        summary_slot = st.empty()
    with download:
        download_slot = st.empty()
    filters, error = analytics_filters(frame)
    selected = apply_filters(frame, filters) if not error else frame.iloc[:0]
    summary_slot.caption((f"Selected dates: {filters.dates[0]:%d %b %Y} – {filters.dates[1]:%d %b %Y} · UTC" if filters.dates else "No valid received-date range") + f" · {len(selected):,} matching complaints · {result.spec.name}")
    with download_slot.container():
        st.download_button("Download CSV", csv_bytes(selected), "cfpb_filtered_complaints.csv", "text/csv", on_click="ignore", disabled=selected.empty or bool(error), key="ca_download", icon=":material/download:", width="stretch")
    if error:
        st.warning(error)
        return
    if selected.empty:
        st.info("No complaints match these filters. Adjust a selection or choose Reset all filters.")
        return
    kpi_summary(selected)
    monthly = monthly_complaints(selected, filters.dates, frame)
    growth = issue_growth(selected, monthly)
    geometry = local_basemap()
    supported = {feature["id"] for feature in geometry["features"]} if geometry else set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
    issue_tab, company_tab, response_tab = st.tabs(TAB_NAMES, key="ca_tab", on_change="rerun")
    # Keep all controls mounted so tab changes preserve drill-down/chart choices.
    with issue_tab:
        drill_issue = issue_panel(selected, monthly, growth)
    with company_tab:
        company_panel(selected, monthly)
    with response_tab:
        response_panel(selected, geometry, supported)
    active = st.session_state.get("ca_tab", TAB_NAMES[0])
    observations, question = key_findings(active, selected, monthly, growth, drill_issue, supported)
    findings_panel(observations, question)
    underlying_records(selected)


main()
