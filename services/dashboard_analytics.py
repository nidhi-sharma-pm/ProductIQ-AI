"""Week 1 complaint calculations, kept independent of UI and BANKING77."""
from datetime import date, datetime, timedelta
import calendar
import pandas as pd


def date_bounds(frame):
    dates = pd.to_datetime(frame["date_received"], errors="coerce", utc=True).dropna()
    return (dates.min().date(), dates.max().date()) if not dates.empty else None


def validate_date_range(value):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError("Select both a start date and an end date.")
    if not all(isinstance(item, (date, datetime)) for item in value):
        raise ValueError("Choose valid dates for the date range.")
    start, end = [item.date() if isinstance(item, datetime) else item for item in value]
    if start > end:
        raise ValueError("The start date must be on or before the end date.")
    return start, end


def filter_complaints(frame, company=None, date_range=None, issue=None):
    """Dates include both selected UTC calendar days. Never mutate the source."""
    mask = pd.Series(True, index=frame.index)
    if company is not None:
        mask &= frame["company"].eq(company).fillna(False)
    if issue is not None:
        mask &= frame["issue"].eq(issue).fillna(False)
    if date_range is not None:
        start, end = validate_date_range(date_range)
        # Full dataset bounds retain undated rows in the all-dates scope.
        if date_bounds(frame) != (start, end):
            dates = pd.to_datetime(frame["date_received"], errors="coerce", utc=True)
            lower = pd.Timestamp(start, tz="UTC")
            upper = pd.Timestamp(end + timedelta(days=1), tz="UTC")
            mask &= (dates.ge(lower) & dates.lt(upper)).fillna(False)
    return frame.loc[mask].copy()


def complaint_kpis(frame):
    timely = frame["timely_response_standardized"]
    yes, no = int(timely.eq("yes").sum()), int(timely.eq("no").sum())
    return {"total": len(frame), "companies": frame["company"].nunique(), "issues": frame["issue"].nunique(),
            "timely_rate": 100 * yes / (yes + no) if yes + no else None,
            "timely_yes": yes, "timely_valid": yes + no, "timely_unknown": len(frame) - yes - no}


def monthly_complaints(frame, date_range=None, reference=None):
    dates = pd.to_datetime(frame["date_received"], errors="coerce", utc=True)
    valid = dates.notna()
    columns = ["month", "complaints", "coverage", "label", "eligible"]
    if not valid.any():
        return pd.DataFrame(columns=columns)
    months = dates.loc[valid].dt.strftime("%Y-%m")
    counts = months.value_counts().sort_index()
    start, end = validate_date_range(date_range) if date_range is not None else (dates.min().date(), dates.max().date())
    # Without a user date selection, only source flags determine caution.
    index = pd.period_range(start.strftime("%Y-%m"), end.strftime("%Y-%m"), freq="M").astype(str)
    counts = counts.reindex(index, fill_value=0)
    source = reference if reference is not None else frame
    source_dates = pd.to_datetime(source["date_received"], errors="coerce", utc=True)
    source_months = source_dates.dt.strftime("%Y-%m")
    flags = source["is_potentially_incomplete_month"]
    boundary = set(source_months.loc[flags.fillna(False)].dropna())
    unknown = set(source_months.loc[flags.isna()].dropna())
    partial = set()
    if date_range is not None:
        if start.day != 1:
            partial.add(start.strftime("%Y-%m"))
        if end.day != calendar.monthrange(end.year, end.month)[1]:
            partial.add(end.strftime("%Y-%m"))
    def coverage(month):
        if month in boundary:
            return "Potentially incomplete"
        if month in unknown:
            return "Coverage unknown"
        if month in partial:
            return "Partial date selection"
        return "Within observed span"
    result = pd.DataFrame({"label": counts.index, "complaints": counts.values})
    result["month"] = pd.to_datetime(result["label"] + "-01", utc=True)
    result["coverage"] = result["label"].map(coverage)
    result["eligible"] = result["coverage"].eq("Within observed span")
    return result


def monthly_company_complaints(frame, monthly):
    """Separate company series, zero-filled on the same selected month axis."""
    if monthly.empty:
        return pd.DataFrame(columns=["month", "label", "company", "complaints", "coverage"])
    dates = pd.to_datetime(frame["date_received"], errors="coerce", utc=True)
    work = pd.DataFrame({"label": dates.dt.strftime("%Y-%m"), "company": frame["company"].fillna("Unknown company")})
    counts = work.dropna(subset=["label"]).groupby(["company", "label"]).size()
    companies = sorted(work["company"].unique())
    rows = []
    for company in companies:
        for row in monthly.itertuples():
            rows.append((row.month, row.label, company, int(counts.get((company, row.label), 0)), row.coverage))
    return pd.DataFrame(rows, columns=["month", "label", "company", "complaints", "coverage"])


def category_distribution(frame, column, missing_label):
    counts = frame[column].fillna(missing_label).value_counts().rename_axis(column).reset_index(name="complaints")
    counts = counts.sort_values(["complaints", column], ascending=[False, True]).reset_index(drop=True)
    counts["share"] = counts["complaints"] / len(frame) * 100 if len(frame) else 0.0
    return counts


def top_issues(frame, limit=5):
    return category_distribution(frame, "issue", "Unspecified issue").head(limit).reset_index(drop=True)


def company_comparison(frame):
    return category_distribution(frame, "company", "Unknown company")


def response_breakdown(frame):
    return category_distribution(frame, "company_response_to_consumer", "Not recorded")


def business_insights(frame, monthly):
    """Deterministic observations with evidence; never generated by an LLM."""
    if frame.empty:
        return []
    total = len(frame)
    insights = []
    for column, title in [("issue", "Most reported issue"), ("sub_issue", "Most reported sub-issue")]:
        available = frame[column].dropna()
        if available.empty:
            insights.append((title, f"No labels are recorded for the {total:,} complaints in this selection."))
        else:
            counts = available.value_counts().rename_axis("label").reset_index(name="count").sort_values(["count", "label"], ascending=[False, True])
            row = counts.iloc[0]
            insights.append((title, f"{row['label']}: {row['count']:,} complaints ({100 * row['count'] / total:.2f}% of this selection)."))
    progress = int(frame["complaint_status"].eq("in_progress").sum())
    insights.append(("Complaints in progress", f"{progress:,} complaints ({100 * progress / total:.2f}%) are marked In progress in this snapshot."))
    eligible = monthly.loc[monthly["eligible"]] if not monthly.empty else monthly
    if eligible.empty:
        insights.append(("Monthly comparison", "No eligible month for a peak comparison: received dates are unavailable or every selected month has a coverage caution."))
    else:
        peak = eligible.sort_values(["complaints", "label"], ascending=[False, True]).iloc[0]
        insights.append(("Highest eligible month", f"{peak['month'].strftime('%B %Y')}: {peak['complaints']:,} complaints, among months not flagged for partial or unknown coverage. This does not certify complete reporting."))
    return insights
