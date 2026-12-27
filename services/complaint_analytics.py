"""Read-only, deterministic CFPB investigation calculations. No UI or AI calls."""
from dataclasses import dataclass
import pandas as pd
from services.dashboard_analytics import filter_complaints, monthly_complaints, category_distribution

MISSING = "__not_recorded__"
TAB_NAMES = ("Issue Analysis", "Company Comparison", "Response & Geography")


@dataclass(frozen=True)
class AnalyticsFilters:
    companies: tuple = ()
    dates: tuple | None = None
    issue: str | None = None
    sub_issue: str | None = None
    state: str | None = None
    response: str | None = None
    timely: str | None = None


def apply_filters(frame, filters):
    result = filter_complaints(frame, date_range=filters.dates)
    if filters.companies:
        wanted = [value for value in filters.companies if value != MISSING]
        mask = result.company.isin(wanted)
        if MISSING in filters.companies:
            mask |= result.company.isna()
        result = result.loc[mask]
    for attribute, column in [("issue", "issue"), ("sub_issue", "sub_issue"), ("state", "state"), ("response", "company_response_to_consumer")]:
        value = getattr(filters, attribute)
        if value is not None:
            result = result.loc[result[column].isna() if value == MISSING else result[column].eq(value).fillna(False)]
    if filters.timely is not None:
        result = result.loc[result.timely_response_standardized.fillna("unknown").eq(filters.timely)]
    return result.copy()


def options(frame, column):
    values = sorted(frame[column].dropna().unique())
    return [*values, MISSING] if frame[column].isna().any() else values


def rate(numerator, denominator):
    return 100 * numerator / denominator if denominator else None


def timely_summary(frame):
    flag = frame.timely_response_standardized
    yes, no = int(flag.eq("yes").sum()), int(flag.eq("no").sum())
    return dict(yes=yes, no=no, unknown=len(frame) - yes - no, valid=yes + no,
                timely_rate=rate(yes, yes + no), late_rate=rate(no, yes + no))


def summary_kpis(frame):
    counts = category_distribution(frame, "issue", "Unspecified issue")
    progress = int(frame.complaint_status.eq("in_progress").sum())
    return {"total": len(frame), "top_issue": counts.issue.iloc[0] if not counts.empty else None,
            "top_count": int(counts.complaints.iloc[0]) if not counts.empty else 0,
            "top_share": float(counts.share.iloc[0]) if not counts.empty else None,
            "progress": progress, "progress_rate": rate(progress, len(frame)), **timely_summary(frame)}


def subissue_distribution(frame, issue):
    subset = frame.loc[frame.issue.isna() if issue == MISSING else frame.issue.eq(issue).fillna(False)]
    return subset, category_distribution(subset, "sub_issue", "Unspecified")


def issue_trends(frame, monthly, issues):
    """Shares divide by ALL selected complaints in that month, not chosen series."""
    dates = pd.to_datetime(frame.date_received, utc=True, errors="coerce")
    labels = frame.issue.fillna("Unspecified issue")
    counts = pd.DataFrame({"month": dates.dt.strftime("%Y-%m"), "issue": labels}).dropna(subset=["month"]).groupby(["month", "issue"]).size()
    rows = []
    for issue in issues[:5]:
        for month in monthly.itertuples():
            count = int(counts.get((month.label, issue), 0))
            rows.append((month.month, month.label, issue, count, rate(count, month.complaints), month.coverage))
    return pd.DataFrame(rows, columns=["month", "label", "issue", "complaints", "share", "coverage"])


@dataclass
class GrowthResult:
    table: pd.DataFrame
    previous: str | None
    current: str | None
    message: str = ""


def issue_growth(frame, monthly, minimum=20):
    columns = ["Issue", "Previous period", "Current period", "Absolute change", "Percentage change", "Baseline status", "Rank eligible"]
    eligible = monthly.loc[monthly.eligible].sort_values("label") if not monthly.empty else monthly
    if len(eligible) < 2:
        return GrowthResult(pd.DataFrame(columns=columns), None, None, "At least two eligible calendar months are needed. Boundary months, unknown coverage, and partial date selections are excluded.")
    previous, current = eligible.label.iloc[-2:].tolist()
    dates = pd.to_datetime(frame.date_received, utc=True, errors="coerce").dt.strftime("%Y-%m")
    work = pd.DataFrame({"month": dates, "issue": frame.issue.fillna("Unspecified issue")})
    counts = work.loc[work.month.isin([previous, current])].groupby(["issue", "month"]).size()
    rows = []
    for issue in sorted(work.loc[work.month.isin([previous, current]), "issue"].unique()):
        before, after = int(counts.get((issue, previous), 0)), int(counts.get((issue, current), 0))
        allowed = before >= minimum
        status = "Eligible" if allowed else ("New / insufficient baseline" if before == 0 else f"Insufficient baseline (<{minimum})")
        rows.append([issue, before, after, after - before, rate(after - before, before) if allowed else None, status, allowed])
    table = pd.DataFrame(rows, columns=columns)
    if not table.empty:
        table = table.sort_values(["Rank eligible", "Percentage change", "Absolute change", "Issue"], ascending=[False, False, False, True], na_position="last").reset_index(drop=True)
    return GrowthResult(table, previous, current)


def company_summary(frame):
    rows = []
    companies = frame.company.fillna("Unknown company")
    for company in sorted(companies.unique()):
        group = frame.loc[companies.eq(company)]
        issue_counts = category_distribution(group, "issue", "Unspecified issue")
        flags = timely_summary(group)
        progress = int(group.complaint_status.eq("in_progress").sum())
        monetary = int(group.company_response_standardized.eq("closed_with_monetary_relief").sum())
        rows.append({"Company": company, "Total complaints": len(group), "Share (%)": rate(len(group), len(frame)),
                     "Most common issue": issue_counts.issue.iloc[0], "Timely response (%)": flags["timely_rate"],
                     "Late response (%)": flags["late_rate"], "In progress (%)": rate(progress, len(group)),
                     "Monetary relief (%)": rate(monetary, len(group)), "Timely responses": flags["yes"],
                     "Late responses": flags["no"], "Unknown timely flags": flags["unknown"]})
    return pd.DataFrame(rows)


def issue_company_matrix(frame, percent=False):
    issue, company = frame.issue.fillna("Unspecified issue"), frame.company.fillna("Unknown company")
    counts = pd.crosstab(issue, company)
    totals = company.value_counts()
    if percent:
        counts = counts.div(totals.reindex(counts.columns), axis=1).mul(100).fillna(0)
    return counts


def geographic_distribution(frame, supported_codes):
    counts = category_distribution(frame, "state", "Not recorded")
    mapped = counts.loc[counts.state.isin(supported_codes)].copy()
    unmapped = counts.loc[~counts.state.isin(supported_codes) & counts.state.ne("Not recorded")].copy()
    missing = int(frame.state.isna().sum())
    return mapped, unmapped, missing


RECORD_COLUMNS = {
    "complaint_id": "Complaint ID", "date_received": "Date received", "company": "Company",
    "product": "Product", "issue": "Issue", "sub_issue": "Sub-issue", "state": "State",
    "company_response_to_consumer": "Company response", "timely_response": "Timely response",
}


def search_records(frame, query):
    query = query.strip()
    if not query:
        return frame.copy()
    mask = pd.Series(False, index=frame.index)
    for column in RECORD_COLUMNS:
        if column in frame:
            mask |= frame[column].astype("string").str.contains(query, case=False, regex=False, na=False)
    return frame.loc[mask].copy()


def record_table(frame):
    table = frame[[column for column in RECORD_COLUMNS if column in frame]].copy()
    if "date_received" in table:
        table["date_received"] = pd.to_datetime(table.date_received, errors="coerce", utc=True).dt.date
    return table.rename(columns=RECORD_COLUMNS)


def csv_bytes(frame):
    """In-memory full-schema export; no file writes or row deduplication."""
    from services.safe_export import csv_download
    return csv_download(frame)


def key_findings(tab, frame, monthly, growth, drill_issue, supported_codes):
    summary = summary_kpis(frame)
    if not len(frame):
        return [], None
    n = len(frame)
    observations = []
    if tab == "Issue Analysis":
        observations.append(f"{summary['top_issue']} accounts for {summary['top_count']:,} complaints ({summary['top_share']:.2f}%) in this selection.")
        parent, subs = subissue_distribution(frame, drill_issue)
        if not subs.empty:
            row = subs.iloc[0]
            observations.append(f"Within {drill_issue if drill_issue != MISSING else 'Unspecified issue'}, {row.sub_issue} represents {row.complaints:,} of {len(parent):,} complaints ({row.share:.2f}%).")
        observations.append(f"{summary['progress']:,} selected complaints ({summary['progress_rate']:.2f}%) remain In progress in this snapshot.")
        ranked = growth.table.loc[growth.table["Rank eligible"]] if not growth.table.empty else growth.table
        if not ranked.empty:
            row = ranked.iloc[0]
            observations.append(f"Between {growth.previous} and {growth.current}, {row['Issue']} changed from {row['Previous period']:,} to {row['Current period']:,} complaints ({row['Percentage change']:+.2f}%). This is an observed change, not evidence of deterioration.")
        else:
            observations.append("No percentage-growth ranking meets the eligible-month and minimum-baseline requirements in this selection.")
        question = "Should we review the source records behind the leading issue and its main sub-issue to understand the unmet need?"
    elif tab == "Company Comparison":
        companies = company_summary(frame).sort_values(["Total complaints", "Company"], ascending=[False, True])
        top = companies.iloc[0]
        observations.append(f"{top['Company']} contributes {top['Total complaints']:,} complaints ({top['Share (%)']:.2f}% of this selection).")
        for row in companies.head(2).to_dict("records"):
            observations.append(f"{row['Company']}'s most common issue is {row['Most common issue']}; {row['In progress (%)']:.2f}% of its selected complaints are In progress.")
        observations.append(f"Comparisons use {len(companies)} recorded company groups and {n:,} complaints; customer-population denominators are unavailable.")
        question = "Which company-specific issue concentrations warrant a review of complaint records and product context?"
    else:
        if summary["valid"]:
            observations.append(f"{summary['yes']:,} of {summary['valid']:,} known Yes/No flags are timely ({summary['timely_rate']:.2f}%); {summary['no']:,} are late ({summary['late_rate']:.2f}%).")
        else:
            observations.append(f"None of the {n:,} complaints has a recognized Yes/No timely flag; response rates cannot be calculated.")
        responses = category_distribution(frame, "company_response_to_consumer", "Not recorded")
        row = responses.iloc[0]
        observations.append(f"{row.company_response_to_consumer} is the leading recorded response category: {row.complaints:,} complaints ({row.share:.2f}%).")
        mapped, unmapped, missing = geographic_distribution(frame, supported_codes)
        if not mapped.empty:
            row = mapped.iloc[0]
            observations.append(f"{row.state} has the largest mapped state count: {row.complaints:,} complaints ({row.share:.2f}% of all selected records), not a dissatisfaction rate.")
        observations.append(f"{missing:,} records have no state and {unmapped.complaints.sum():,} have labels absent from the local 50-state basemap; they are shown separately.")
        question = "Should we inspect late-response cases and response categories before choosing a process-improvement hypothesis?"
    return observations, question
