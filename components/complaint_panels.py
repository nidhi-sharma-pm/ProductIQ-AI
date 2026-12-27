"""Three Complaint Analytics panels, sharing Overview components and chart styles."""
from contextlib import contextmanager
from html import escape
import pandas as pd
import streamlit as st

from components.ui import kpi_card
from components.charts import monthly_figure
from components.complaint_charts import ranked_bar, trend_figure, grouped_issue_figure, concentration_heatmap, state_map
from services.dashboard_analytics import category_distribution, monthly_company_complaints, response_breakdown
from services.complaint_analytics import (
    MISSING, options, summary_kpis, subissue_distribution, issue_trends, company_summary,
    issue_company_matrix, geographic_distribution, timely_summary, search_records, record_table, csv_bytes,
)

CONFIG = {"displayModeBar": False, "responsive": True}
COMPANY_NOTE = "Complaint volumes reflect recorded complaints in this dataset. Customer population sizes and market shares are unavailable, so these metrics cannot establish which company provides better service."


def percentage(value):
    return "—" if value is None or pd.isna(value) else f"{value:.2f}%"


@contextmanager
def card(title, description, key):
    with st.container(border=True, key="chart_ca_" + key):
        st.subheader(title)
        st.caption(description)
        yield


def plot(figure, key, alt):
    st.plotly_chart(figure, width="stretch", theme=None, config=CONFIG, key="ca_" + key, alt=alt)


def kpi_summary(frame):
    summary = summary_kpis(frame)
    cards = [
        ("complaints", "Total Complaints", f"{len(frame):,}", "Records matching all active filters", "Counts complaint records, not necessarily unique consumers."),
        ("issues", "Top Issue Share", percentage(summary["top_share"]), f"{summary['top_count']:,} · {summary['top_issue']}", "Leading issue count / all filtered complaints. Missing issues use an explicit display bucket."),
        ("progress", "Complaints In Progress", f"{summary['progress']:,}", f"{percentage(summary['progress_rate'])} of filtered complaints", "Recorded In progress status / all selected complaints. This is a snapshot, not a resolution-time measure."),
        ("late", "Late Response Rate", percentage(summary["late_rate"]), f"{summary['no']:,} late / {summary['valid']:,} valid flags", "No / (Yes + No). Unknown flags are excluded, not treated as late."),
    ]
    with st.container(key="ca_summary"):
        for column, values in zip(st.columns(4), cards):
            with column:
                kpi_card(*values)
    if summary["unknown"]:
        st.caption(f"{summary['unknown']:,} records with unknown timely flags are excluded from response-rate denominators.")


def issue_panel(frame, monthly, growth):
    distribution = category_distribution(frame, "issue", "Unspecified issue")
    left, right = st.columns([1.05, 1])
    with left:
        with card("Top Customer Issues", "Which reported categories account for the most complaints?", "issues"):
            show_all = st.checkbox("Show all issue categories", key="ca_show_all")
            shown = distribution if show_all else distribution.head(10)
            plot(ranked_bar(shown, "issue"), "issue_rank", "Ranked issue complaint counts and percentages of filtered complaints.")
    with right:
        with card("Issue Drill-Down", "Which sub-issues sit beneath this category?", "drill"):
            choices = options(frame, "issue")
            if st.session_state.get("ca_drill_issue") not in choices:
                default = distribution.issue.iloc[0]
                st.session_state.ca_drill_issue = default if default in choices else choices[0]
            issue = st.selectbox("Investigate an issue", choices, key="ca_drill_issue", format_func=lambda value: "Unspecified issue" if value == MISSING else value)
            parent, subs = subissue_distribution(frame, issue)
            st.caption(f"{len(parent):,} complaints · {100 * len(parent) / len(frame):.2f}% of all filtered complaints. Bar percentages use this parent issue only.")
            if subs.empty:
                st.info("No sub-issue records are available for this issue.")
            else:
                plot(ranked_bar(subs, "sub_issue"), "subissues", "Sub-issues within the selected parent issue; missing values remain Unspecified.")
    with card("Emerging Complaint Trends", "How is reported issue volume or share changing over time?", "trends"):
        choices = distribution.issue.tolist()
        if "ca_trend_issues" not in st.session_state:
            st.session_state.ca_trend_issues = choices[:3]
        else:
            pruned = [value for value in st.session_state.ca_trend_issues if value in choices][:5]
            if pruned != st.session_state.ca_trend_issues:
                st.session_state.ca_trend_issues = pruned
        chosen = st.multiselect("Compare up to five issues", choices, max_selections=5, key="ca_trend_issues")
        mode = st.radio("Trend measure", ["Complaint counts", "Percentage share"], horizontal=True, key="ca_trend_mode")
        if not chosen:
            st.info("Choose at least one issue to compare.")
        elif monthly.empty:
            st.info("No valid received dates are available for trends.")
        else:
            plot(trend_figure(issue_trends(frame, monthly, chosen), mode == "Percentage share"), "issue_trends", "Monthly selected-issue trends, with source and date-filter coverage cautions.")
        st.caption("Share divides by ALL filtered complaints in each month, not just the selected lines. Amber diamonds flag partial or unknown coverage; a month with zero complaints has no share denominator.")
    with card("Fastest Growing Issues", "Which changes merit investigation, given a sufficient baseline?", "growth"):
        if growth.message:
            st.info(growth.message)
        else:
            st.caption(f"Previous calendar month: {growth.previous} · Current calendar month: {growth.current}. At least 20 previous-period complaints are required to rank percentage growth.")
            ranked = growth.table.loc[growth.table["Rank eligible"]].drop(columns=["Rank eligible", "Baseline status"])
            if ranked.empty:
                st.info("No issues have a sufficient previous-period baseline for a percentage-growth ranking.")
            else:
                st.dataframe(ranked, hide_index=True, width="stretch", column_config={"Percentage change": st.column_config.NumberColumn(format="%.2f%%")})
            insufficient = growth.table.loc[~growth.table["Rank eligible"]].drop(columns=["Rank eligible"])
            if not insufficient.empty:
                with st.expander("New or insufficient baselines — excluded from percentage ranking"):
                    st.dataframe(insufficient, hide_index=True, width="stretch")
            st.caption("Absolute change = current − previous. Percentage change = absolute change / previous × 100. These are the latest two eligible months; exact periods are shown even if a coverage gap separates them. Negative values are declines, and growth is not proof of product deterioration.")
    return issue


def company_panel(frame, monthly):
    summary = company_summary(frame)
    with card("Company Comparison", "How do recorded complaint volumes and response patterns differ?", "company_table"):
        columns = ["Company", "Total complaints", "Share (%)", "Most common issue", "Timely response (%)", "In progress (%)", "Monetary relief (%)"]
        st.dataframe(summary[columns], hide_index=True, width="stretch", column_config={name: st.column_config.NumberColumn(format="%.2f%%") for name in columns if "(%)" in name})
        st.caption("Complaint share uses all filtered records. In-progress and monetary-relief rates use each company's full selected complaint count; timely rates use its recognized Yes/No flags only.")
    counts, percentages = issue_company_matrix(frame), issue_company_matrix(frame, percent=True)
    major = counts.sum(axis=1).sort_values(ascending=False, kind="stable").head(8).index.tolist()
    with card("Issue Distribution by Company", "Compare issue mix rather than company size alone.", "company_mix"):
        mode = st.radio("Compare company issues using", ["Percentage of company complaints", "Absolute complaint counts"], horizontal=True, key="ca_company_measure")
        plot(grouped_issue_figure(counts, percentages, major, mode == "Percentage of company complaints"), "company_issues", "Grouped comparison of the eight largest issue categories, normalized by each company's filtered total by default.")
        st.caption("Top eight issues by total filtered volume. Percentage denominators include ALL of each company's filtered complaints, not only these eight categories.")
    with card("Monthly Company Trends", "How do company complaint volumes change within this selection?", "company_trends"):
        if monthly.empty:
            st.info("No valid received dates are available.")
        else:
            plot(monthly_figure(monthly, monthly_company_complaints(frame, monthly)), "company_trends", "Monthly company complaints with coverage cautions.")
        st.caption("Amber diamonds flag boundary months, unknown coverage, or a partial date selection.")
    with card("Issue Concentration Heatmap", "What share of each company's complaints belongs to each issue?", "heatmap"):
        ordered = counts.sum(axis=1).sort_values(ascending=False, kind="stable").index
        plot(concentration_heatmap(percentages.loc[ordered]), "heatmap", "Issue rows and company columns; each cell is a percentage of that company's filtered complaints.")
    st.caption(COMPANY_NOTE)


def response_panel(frame, geometry, supported_codes):
    left, right = st.columns(2)
    with left:
        with card("Company Response Analysis", "What response categories have companies recorded?", "responses"):
            plot(ranked_bar(response_breakdown(frame), "company_response_to_consumer"), "responses", "Actual company response categories and complaint shares.")
    with right:
        with card("Timely Response Analysis", "How many known responses were timely or late?", "timeliness"):
            summary = timely_summary(frame)
            st.table(pd.DataFrame({"Measure": ["Timely responses", "Late responses", "Timely response percentage", "Late response percentage", "Unknown timely flags"],
                                   "Value": [f"{summary['yes']:,}", f"{summary['no']:,}", percentage(summary["timely_rate"]), percentage(summary["late_rate"]), f"{summary['unknown']:,}"]}))
            st.caption("Percentages use valid Yes/No flags only. An on-time response does not mean a successful resolution or customer satisfaction.")
    comparison = company_summary(frame)[["Company", "Timely responses", "Late responses", "Unknown timely flags", "Timely response (%)", "Late response (%)"]]
    st.dataframe(comparison, hide_index=True, width="stretch", column_config={name: st.column_config.NumberColumn(format="%.2f%%") for name in ["Timely response (%)", "Late response (%)"]})
    mapped, unmapped, missing = geographic_distribution(frame, supported_codes)
    with card("Geographic Complaint Distribution", "Where are the selected complaints recorded?", "geography"):
        left, right = st.columns([3, 2])
        with left:
            if geometry is None:
                st.info("The local state-boundary asset is unavailable. State counts remain available in the table.")
            elif mapped.empty:
                st.info("No selected complaints have state codes supported by the local map.")
            else:
                plot(state_map(mapped, geometry), "states", "Interactive US state complaint counts; hover shows counts and share of all selected complaints.")
            st.caption("Local 50-state basemap, with no external tiles or API calls. Pan and zoom to Alaska or Hawaii. DC, territories, military addresses, and other absent geometries are shown separately.")
        with right:
            st.markdown("**Top 10 mapped states**")
            st.dataframe(mapped.head(10).rename(columns={"state": "State", "complaints": "Complaints", "share": "Share (%)"}), hide_index=True, width="stretch", column_config={"Share (%)": st.column_config.NumberColumn(format="%.2f%%")})
        st.caption(f"Missing states: {missing:,} ({100 * missing / len(frame):.2f}% of selected complaints). Records not mapped: {unmapped.complaints.sum():,}.")
        if not unmapped.empty:
            with st.expander("Geographic labels not present in the basemap"):
                st.dataframe(unmapped.rename(columns={"state": "State / label", "complaints": "Complaints", "share": "Share (%)"}), hide_index=True, width="stretch")
        st.caption("Map/table shares divide by ALL filtered complaints, including missing and unmapped states. Raw state volumes do not measure dissatisfaction rates; population denominators are unavailable.")


def findings_panel(observations, question):
    st.subheader("Key Findings")
    with st.container(border=True, key="chart_ca_findings"):
        for observation in observations:
            st.write(observation)
        if question:
            st.markdown("**Question for the Product Manager**")
            st.write(question)
    st.caption("Observations are calculated from the current filters and active tab. The question is a research prompt, not a finding or causal explanation.")


def underlying_records(frame):
    with st.expander("Explore Complaint Records"):
        query = st.text_input("Search complaint records", key="ca_search", type="search", placeholder="Search IDs, companies, issues, states, or response labels…", max_chars=200)
        searched = search_records(frame, query)
        table = record_table(searched)
        defaults = [name for name in ["Complaint ID", "Date received", "Company", "Issue", "Company response"] if name in table]
        columns = st.multiselect("Visible columns", list(table.columns), default=defaults, key="ca_record_columns")
        st.caption(f"{len(searched):,} of {len(frame):,} filtered records match this table search. Search checks every available record field; it does not change the charts. Select column headers to sort. Dates are UTC calendar dates.")
        if not columns:
            st.info("Choose at least one visible column.")
        elif searched.empty:
            st.info("No complaint records match this search.")
        else:
            st.dataframe(table[columns], hide_index=True, width="stretch", height=350,
                         column_config={"Date received": st.column_config.DateColumn(format="DD MMM YYYY")})
        st.download_button("Download matching records CSV", csv_bytes(searched), "cfpb_matching_records.csv", "text/csv", on_click="ignore", disabled=searched.empty, key="ca_download_records", icon=":material/download:")
        st.caption("Downloads include every processed column, irrespective of visible columns. The source contains no complaint narratives; none are generated here.")
