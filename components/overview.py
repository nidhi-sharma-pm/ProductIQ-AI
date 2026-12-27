"""Week 1 overview sections. Business calculations remain in the service layer."""
from html import escape
import streamlit as st
from components.ui import kpi_card
from components.charts import monthly_figure, issues_figure, distribution_figure
from services.dashboard_analytics import (
    complaint_kpis, top_issues, company_comparison, response_breakdown,
    monthly_company_complaints, business_insights,
)

PLOT_CONFIG = {"displayModeBar": False, "responsive": True}


def summary_cards(frame):
    kpis = complaint_kpis(frame)
    cards = [
        ("complaints", "Total Complaints", f"{kpis['total']:,}", "Records matching your filters", "A complaint record is not necessarily a unique customer."),
        ("companies", "Companies Analyzed", f"{kpis['companies']:,}", "Distinct recorded companies", "Counts non-missing company names in this selection."),
        ("issues", "Unique Issue Categories", f"{kpis['issues']:,}", "Distinct recorded issue categories", "Counts original non-missing CFPB issue categories."),
        ("timely", "Timely Response Rate", f"{kpis['timely_rate']:.2f}%" if kpis["timely_rate"] is not None else "—", f"{kpis['timely_yes']:,} of {kpis['timely_valid']:,} known flags", "Yes / (Yes + No). Unknown flags are excluded. Timely is not a satisfaction or resolution measure."),
    ]
    for column, card in zip(st.columns(4), cards):
        with column:
            kpi_card(*card)
    if kpis["timely_unknown"]:
        st.caption(f"{kpis['timely_unknown']:,} complaints have unknown timely-response flags and are excluded from the rate.")


def analytics_charts(frame, monthly):
    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True, key="chart_monthly"):
            st.subheader("Monthly Complaint Trends")
            st.caption("Compare reported volume by company · UTC received month")
            if monthly.empty:
                st.info("No valid received dates are available for this selection.")
            else:
                series = monthly_company_complaints(frame, monthly)
                st.plotly_chart(monthly_figure(monthly, series), width="stretch", theme=None, config=PLOT_CONFIG, key="monthly_trend", alt="Monthly complaint counts for each company; amber diamonds flag incomplete coverage or partial date selections.")
                st.caption("Amber diamonds: incomplete or unknown coverage, including partial date selections. Use the legend to compare companies.")
            undated = int(frame["date_received"].isna().sum())
            if undated:
                st.caption(f"{undated:,} complaints without valid dates are excluded from this chart.")
    with right:
        with st.container(border=True, key="chart_issues"):
            st.subheader("Top 5 Customer Issues")
            st.caption("Ranked complaint counts · Share of this selection")
            issues = top_issues(frame)
            st.plotly_chart(issues_figure(issues), width="stretch", theme=None, config=PLOT_CONFIG, key="top_issues", alt="Top five customer issue categories, with complaint counts and percentages.")
            st.caption("Reported issue categories identify areas to investigate, not verified root causes.")
    left, right = st.columns(2)
    with left:
        with st.container(border=True, key="chart_companies"):
            st.subheader("Company Comparison")
            st.caption("Complaint volume and contribution to this selection")
            st.plotly_chart(distribution_figure(company_comparison(frame), "company"), width="stretch", theme=None, config=PLOT_CONFIG, key="company_comparison", alt="Complaint counts and percentage contribution for each company.")
            st.caption("Volume alone does not establish company performance. Company customer-population sizes are unavailable.")
    with right:
        with st.container(border=True, key="chart_responses"):
            st.subheader("Company Response Breakdown")
            st.caption("Recorded response categories · Counts and percentages")
            st.plotly_chart(distribution_figure(response_breakdown(frame), "company_response_to_consumer"), width="stretch", theme=None, config=PLOT_CONFIG, key="response_breakdown", alt="Actual company response categories with complaint counts and percentages.")
            st.caption("A response or closed status does not establish successful resolution or customer satisfaction.")


def key_insights(frame, monthly):
    st.subheader("Key Insights")
    with st.container(border=True, key="insights"):
        for title, text in business_insights(frame, monthly):
            st.markdown(f"**{escape(title)}.** {escape(text)}")
    st.caption("Calculated observations from the current filters. Complaint counts do not establish causes or market demand.")
