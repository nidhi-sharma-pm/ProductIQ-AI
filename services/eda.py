"""Read-only CFPB complaint analysis. Writes an aggregate Markdown report only.

Run from the project root: uv run python -m services.eda
No network requests, AI calls, or changes to the source CSV are made.
"""

import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {"Date received", "Company", "Issue", "Complaint ID"}
DEFINITIONS = {
    "Date received": "When CFPB received the complaint; not when the underlying problem began.",
    "Product": "The broad financial product selected by the consumer.",
    "Sub-product": "A more specific type of that product.",
    "Issue": "The broad problem category selected by the consumer.",
    "Sub-issue": "A more detailed problem category.",
    "Consumer complaint narrative": "The consumer's written description of the problem, when included in an export.",
    "Company public response": "An optional public response category chosen by the company; not its private reply.",
    "Company": "The company associated with the complaint.",
    "State": "The state or territory in the consumer's mailing address.",
    "ZIP code": "A mailing-area identifier; may be masked or missing. Keep it as text to preserve leading zeros.",
    "Tags": "Optional labels, such as older-consumer or servicemember tags; not a complete demographic profile.",
    "Consumer consent provided?": "The recorded permission status for publishing a narrative, if supplied.",
    "Submitted via": "The channel used to submit the complaint, such as Web or Phone.",
    "Date sent to company": "When CFPB forwarded the complaint to the company; not a response or closure date.",
    "Company response to consumer": "The recorded response category, rather than the full response text.",
    "Timely response?": "CFPB's recorded Yes/No indicator of whether the company responded on time.",
    "Consumer disputed?": "A historical indicator of whether the consumer disputed the response, if supplied.",
    "Complaint ID": "The complaint's identifier. It is a label, not a quantity to average.",
}
STATE_CODES = set(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO "
    "MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY "
    "AS GU MP PR VI UM AA AE AP FM MH PW".split()
)
SOURCE_FIELDS = "https://www.consumerfinance.gov/complaint/data-use/"
SOURCE_LIMITS = "https://www.consumerfinance.gov/data-research/consumer-complaints/"
SOURCE_NARRATIVES = (
    "https://www.consumerfinance.gov/about-us/newsroom/"
    "the-cfpb-to-cease-discretionary-publication-of-complaint-narratives-and-visualizations/"
)


def fingerprint(path):
    """Hash file contents without loading the whole file into memory."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_data(path):
    """Record inferred dtypes, but analyze text safely (especially IDs and ZIPs)."""
    inferred = pd.read_csv(path, low_memory=False)
    raw = pd.read_csv(path, dtype="string", keep_default_na=False)
    # Match Pandas' default NA tokens, including literal 'None', without losing
    # ZIP leading zeros through numeric type inference.
    clean = raw.mask(inferred.isna())
    clean = clean.apply(lambda column: column.str.strip().replace("", pd.NA))
    return raw, clean, inferred.dtypes.astype(str).to_dict()


def percent(numerator, denominator):
    return 100 * numerator / denominator if denominator else None


def fmt_pct(value):
    return "N/A" if value is None or pd.isna(value) else f"{value:.2f}%"


def markdown_table(headers, rows):
    """Write Markdown without requiring the optional tabulate dependency."""
    def cell(value):
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return "N/A"
        return str(value).replace("|", "\\|").replace("\n", " ").replace("\r", " ")

    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    lines.extend("| " + " | ".join(cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def values(frame, name):
    if name in frame:
        return frame[name]
    return pd.Series(pd.NA, index=frame.index, dtype="string")


def parse_dates(series):
    return pd.to_datetime(series, format="mixed", errors="coerce", utc=True)


def counts_table(series, total, limit=None):
    counts = series.dropna().value_counts()
    if limit is not None:
        counts = counts.head(limit)
    return markdown_table(
        ["Category", "Complaints", "% of all rows"],
        [(name, f"{count:,}", fmt_pct(percent(count, total))) for name, count in counts.items()],
    )


def analyze(raw, frame, inferred_types, as_of=None):
    """Return local statistics; never change either input DataFrame."""
    missing_columns = REQUIRED - set(frame.columns)
    if missing_columns:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing_columns))}")
    if frame.empty:
        raise ValueError("The CSV has column headers but no complaint rows.")
    as_of = pd.Timestamp(as_of if as_of is not None else datetime.now(timezone.utc))
    as_of = as_of.tz_localize("UTC") if as_of.tzinfo is None else as_of.tz_convert("UTC")
    n = len(frame)
    ids = frame["Complaint ID"].dropna()
    id_counts = ids.value_counts()
    repeated_ids = id_counts[id_counts > 1]
    duplicate_id_rows = frame["Complaint ID"].notna() & frame["Complaint ID"].duplicated(keep=False)
    distinct_rows = frame.loc[duplicate_id_rows].drop_duplicates()
    conflicting_ids = int((distinct_rows.groupby("Complaint ID").size() > 1).sum())
    dates = {name: parse_dates(values(frame, name)) for name in ("Date received", "Date sent to company")}
    date_checks = {}
    for name, parsed in dates.items():
        date_checks[name] = {
            "present": name in frame,
            "missing": int(values(frame, name).isna().sum()),
            "invalid": int((values(frame, name).notna() & parsed.isna()).sum()),
            "future": int((parsed > as_of).sum()),
            "min": parsed.min(),
            "max": parsed.max(),
        }
    received = dates["Date received"].dropna()
    months = pd.DataFrame(columns=["Month", "Complaints", "Coverage", "Comparable MoM"])
    if not received.empty:
        month_counts = received.dt.strftime("%Y-%m").value_counts().sort_index()
        complete_index = pd.period_range(received.min().strftime("%Y-%m"), received.max().strftime("%Y-%m"), freq="M").astype(str)
        month_counts = month_counts.reindex(complete_index, fill_value=0)
        rows = []
        for index, (month, count) in enumerate(month_counts.items()):
            boundary = index == 0 or index == len(month_counts) - 1
            # Do not compare an endpoint month or a month following the first
            # endpoint: the observed date span cannot establish full coverage.
            change = None
            if 1 < index < len(month_counts) - 1 and month_counts.iloc[index - 1] > 0:
                change = 100 * (count / month_counts.iloc[index - 1] - 1)
            rows.append((month, int(count), "Boundary / partial or unconfirmed" if boundary else "Interior", change))
        months = pd.DataFrame(rows, columns=months.columns)

    response = values(frame, "Company response to consumer")
    closed = response.str.casefold().str.startswith("closed", na=False)
    in_progress = response.str.casefold().eq("in progress").fillna(False)
    relief = response.str.casefold().isin(["closed with monetary relief", "closed with non-monetary relief"])
    timely = values(frame, "Timely response?").str.casefold()
    yes, no = timely.eq("yes").fillna(False), timely.eq("no").fillna(False)
    valid_timely = yes | no
    company_rows = []
    for company, group in frame.groupby("Company", dropna=False, sort=True):
        ix = group.index
        company_rows.append({
            "Company": "[Missing]" if pd.isna(company) else company,
            "Complaints": len(group),
            "Yes": int(yes.loc[ix].sum()),
            "No": int(no.loc[ix].sum()),
            "Unknown": int((~valid_timely.loc[ix]).sum()),
            "Timely rate": percent(yes.loc[ix].sum(), valid_timely.loc[ix].sum()),
            "Closed": int(closed.loc[ix].sum()),
            "In progress": int(in_progress.loc[ix].sum()),
        })

    zip_codes = values(frame, "ZIP code")
    zip_masks = {
        "Five digits": zip_codes.str.fullmatch(r"[0-9]{5}", na=False),
        "Three digits": zip_codes.str.fullmatch(r"[0-9]{3}", na=False),
        "Three digits plus masking": zip_codes.str.fullmatch(r"[0-9]{3}[Xx*]{2}", na=False),
        "Fully masked": zip_codes.str.fullmatch(r"[Xx*]{5}", na=False),
        "ZIP+4": zip_codes.str.fullmatch(r"[0-9]{5}-[0-9]{4}", na=False),
        "Missing": zip_codes.isna(),
    }
    known_zip = pd.Series(False, index=frame.index)
    for mask in zip_masks.values():
        known_zip |= mask
    zip_masks["Other format (review)"] = ~known_zip
    narrative = values(frame, "Consumer complaint narrative")
    whitespace = {
        name: int((raw[name].str.strip() != raw[name]).sum()) for name in frame
    }
    blank_missing = {name: int(raw[name].str.strip().eq("").sum()) for name in frame}
    sentinel_missing = {
        name: int((frame[name].isna() & raw[name].str.strip().ne("")).sum()) for name in frame
    }
    case_variants = {}
    for name in ("Company", "Product", "Issue", "Sub-issue", "Timely response?"):
        series = values(frame, name).dropna()
        case_variants[name] = int(series.nunique() - series.str.casefold().nunique())
    states = values(frame, "State")
    invalid_ids = ids.str.fullmatch(r"[0-9]+", na=False)
    return {
        "frame": frame, "types": inferred_types, "rows": n, "columns": len(frame.columns), "as_of": as_of,
        "missing": frame.isna().sum(), "whitespace": whitespace, "blank_missing": blank_missing,
        "sentinel_missing": sentinel_missing, "case_variants": case_variants,
        "duplicate_rows": int(raw.duplicated().sum()), "normalized_duplicates": int(frame.duplicated().sum()),
        "distinct_ids": int(ids.nunique()), "missing_ids": int(frame["Complaint ID"].isna().sum()),
        "repeated_ids": len(repeated_ids), "extra_id_rows": int(ids.duplicated().sum()),
        "participating_id_rows": int(duplicate_id_rows.sum()), "conflicting_ids": conflicting_ids,
        "invalid_ids": int((~invalid_ids).sum()), "dates": date_checks, "months": months,
        "sent_before_received": int((dates["Date sent to company"] < dates["Date received"]).sum()),
        "response": response, "closed": int(closed.sum()), "in_progress": int(in_progress.sum()),
        "relief": int(relief.sum()), "response_recorded": int(response.notna().sum()),
        "timely_yes": int(yes.sum()), "timely_no": int(no.sum()),
        "timely_missing": int(timely.isna().sum()),
        "timely_unrecognized": int((timely.notna() & ~valid_timely).sum()),
        "companies": company_rows, "zip_formats": {name: int(mask.sum()) for name, mask in zip_masks.items()},
        "state_nonstandard": int((states.notna() & ~states.isin(STATE_CODES)).sum()),
        "state_review": states.loc[states.notna() & ~states.isin(STATE_CODES)].value_counts().to_dict(),
        "narrative_column": "Consumer complaint narrative" in frame,
        "narrative_count": int(narrative.notna().sum()),
    }


def render_report(stats, source, source_hash, source_size):
    s, frame, n = stats, stats["frame"], stats["rows"]
    received = s["dates"]["Date received"]
    valid_timely = s["timely_yes"] + s["timely_no"]
    lines = [
        "# ProductIQ AI — Exploratory Data Analysis", "",
        f"Generated (UTC): {s['as_of'].isoformat()}", "",
        f"Source file: `{source.name}` · Size: {source_size:,} bytes · Pandas: {pd.__version__}", "",
        f"SHA-256 before and after analysis: `{source_hash}`", "",
        "The source file was opened for reading only. Its hash was unchanged after analysis. "
        "This report contains aggregate statistics, not complaint narratives, IDs, or individual records. "
        "The script makes no network or external API calls.", "",
        "## 1. Dataset scope and method", "",
        f"- **{n:,} rows** and **{s['columns']:,} columns**. A row is a complaint record, not necessarily a unique customer.",
        f"- **{s['distinct_ids']:,} distinct non-missing complaint IDs**.",
        f"- **{frame['Company'].nunique():,} companies**, **{values(frame, 'Product').nunique():,} product categories**, "
        f"**{frame['Issue'].nunique():,} issue categories**, and **{values(frame, 'Sub-issue').nunique():,} sub-issues**.",
        "- Counts include every CSV row; duplicates are reported, not deleted. Unless stated otherwise, percentages divide by all rows.",
        "- Missing values include Pandas' default NA tokens (such as `None`) and blank/whitespace-only cells. "
        "Categorical values are trimmed in memory only. Inferred dtypes below describe the original Pandas load; "
        "analysis preserves IDs and ZIPs as text and parses dates separately in UTC.",
        "- No rows are filtered out. Input provenance and export filters cannot be verified from the CSV alone.", "",
        "## 2. Every column: meaning, type, and missing data", "",
        f"Definitions are paraphrased from [CFPB's field reference]({SOURCE_FIELDS}). "
        "A text value is a label; a datetime is a parsed date/time. `float64` on an entirely empty column "
        "is an inference artifact, not evidence of numerical content.", "",
    ]
    column_rows = []
    for name in frame:
        intended = "datetime (UTC)" if name in s["dates"] else "text / category"
        if name == "Complaint ID":
            intended = "identifier (text)"
        if name == "ZIP code":
            intended = "postal identifier (text)"
        column_rows.append((name, DEFINITIONS.get(name, "Additional export field; confirm its meaning with the data provider."),
                            s["types"][name], intended, f"{s['missing'][name]:,}", fmt_pct(percent(s["missing"][name], n))))
    lines += [markdown_table(["Column", "Simple explanation", "Inferred Pandas dtype", "Use as", "Missing", "Missing %"], column_rows), "",
              "Missing optional labels do not mean the underlying event did not occur. For example, "
              "an absent demographic tag does not prove a consumer is outside that group.", "",
              "## 3. Duplicate records and complaint IDs", "",
              markdown_table(["Check", "Count"], [
                  ("Exact duplicate rows beyond the first occurrence (all CSV fields)", s["duplicate_rows"]),
                  ("Duplicate rows after trimming and NA normalization", s["normalized_duplicates"]),
                  ("Missing complaint IDs", s["missing_ids"]),
                  ("Distinct complaint IDs appearing more than once", s["repeated_ids"]),
                  ("Rows participating in repeated complaint IDs (including first occurrences)", s["participating_id_rows"]),
                  ("Extra repeated-ID rows beyond the first occurrence", s["extra_id_rows"]),
                  ("Repeated IDs with conflicting field values", s["conflicting_ids"]),
                  ("Non-missing IDs not consisting solely of digits", s["invalid_ids"]),
              ]), "",
              "Matching complaint IDs indicate duplicate identifiers; different IDs do not prove different people. "
              "This file cannot establish repeat-customer behavior.", "",
              "## 4. Date range and date checks", "",
              markdown_table(["Field", "Earliest (UTC)", "Latest (UTC)", "Missing", "Invalid non-empty", "After analysis time"],
                             [(name, str(check["min"]) if pd.notna(check["min"]) else "N/A",
                               str(check["max"]) if pd.notna(check["max"]) else "N/A",
                               check["missing"], check["invalid"], check["future"])
                              for name, check in s["dates"].items()]), "",
              f"Complaints sent to a company before receipt: **{s['sent_before_received']:,}**. "
              "UTC parsing keeps time-zone-aware timestamps comparable. These two dates cannot tell us "
              "how long the company took to respond or resolve the complaint.", "",
              "## 5. All companies and complaint counts", "",
              counts_table(frame["Company"], n), "",
              "These are complaint shares within this export, not market share or complaint rates per customer. "
              "Company size and customer-base denominators are absent.", "",
              "Product scope:", "", counts_table(values(frame, "Product"), n), "",
              "Sub-product scope:", "", counts_table(values(frame, "Sub-product"), n), "",
              "## 6. Top 10 customer issues and sub-issues", "",
              "### Issues", "", counts_table(frame["Issue"], n, 10), "",
              "### Sub-issues", "", counts_table(values(frame, "Sub-issue"), n, 10), "",
              "Sub-issues above are ranked independently, excluding missing values; shares still use all rows. "
              "The table below preserves their parent issue to avoid treating similar labels as identical problems.", ""]
    if "Sub-issue" in frame:
        pairs = frame.groupby(["Issue", "Sub-issue"]).size().sort_values(ascending=False).head(10)
        lines += [markdown_table(["Issue", "Sub-issue", "Complaints", "% of all rows"],
                                 [(issue, sub, f"{count:,}", fmt_pct(percent(count, n)))
                                  for (issue, sub), count in pairs.items()]), ""]
    lines += ["## 7. Monthly complaint trends", "",
              "Months are based on Date received in UTC. Missing/invalid dates are excluded from this section only; "
              "intervening months with no records are explicitly shown as zero. First and last months are flagged "
              "because the observed span cannot establish their completeness. Interior means inside the date span, "
              "not independently verified complete. MoM means change from the preceding month and is shown only "
              "when both months are interior and the prior count is above zero.", "",
              markdown_table(["Month", "Complaints", "Coverage", "Comparable MoM change"],
                             [(row["Month"], f"{row['Complaints']:,}", row["Coverage"], fmt_pct(row["Comparable MoM"]))
                              for _, row in s["months"].iterrows()]), ""]
    interior = s["months"].loc[s["months"]["Coverage"].eq("Interior")]
    if not interior.empty:
        peak = interior.loc[interior["Complaints"].idxmax()]
        low = interior.loc[interior["Complaints"].idxmin()]
        lines += [f"Highest interior month: **{peak['Month']} ({peak['Complaints']:,})**. "
                  f"Lowest interior month: **{low['Month']} ({low['Complaints']:,})**. "
                  "Counts alone do not explain why demand changed. A fall in the final, partial month is not evidence of improvement.", ""]
    lines += ["## 8. Company response and timely-response rates", "",
              counts_table(s["response"], n), "",
              markdown_table(["Measure", "Count / denominator", "Rate"], [
                  ("Response category recorded", f"{s['response_recorded']:,} / {n:,}", fmt_pct(percent(s["response_recorded"], n))),
                  ("Recorded closed category", f"{s['closed']:,} / {n:,}", fmt_pct(percent(s["closed"], n))),
                  ("In progress", f"{s['in_progress']:,} / {n:,}", fmt_pct(percent(s["in_progress"], n))),
                  ("Monetary or non-monetary relief, all complaints", f"{s['relief']:,} / {n:,}", fmt_pct(percent(s["relief"], n))),
                  ("Monetary or non-monetary relief, recorded closed complaints", f"{s['relief']:,} / {s['closed']:,}", fmt_pct(percent(s["relief"], s["closed"]))),
                  ("Timely Yes, among recognized Yes/No records", f"{s['timely_yes']:,} / {valid_timely:,}", fmt_pct(percent(s["timely_yes"], valid_timely))),
                  ("Timely No, among recognized Yes/No records", f"{s['timely_no']:,} / {valid_timely:,}", fmt_pct(percent(s["timely_no"], valid_timely))),
                  ("Timely Yes, all complaints", f"{s['timely_yes']:,} / {n:,}", fmt_pct(percent(s["timely_yes"], n))),
              ]), "",
              f"Missing timely flags: **{s['timely_missing']:,}**; unexpected non-empty flags: **{s['timely_unrecognized']:,}**. "
              "The Yes/No rate excludes both groups, rather than treating unknown values as No.", "",
              markdown_table(["Company", "Complaints", "Timely Yes", "Timely No", "Unknown flag", "Timely Yes / valid Yes-No", "Closed", "In progress"],
                             [(row["Company"], f"{row['Complaints']:,}", row["Yes"], row["No"], row["Unknown"],
                               fmt_pct(row["Timely rate"]), row["Closed"], row["In progress"]) for row in s["companies"]]), "",
              "A recorded response category is not necessarily a final response. Closed with explanation is not proof "
              "of customer satisfaction or a fixed product problem. Timely Yes and In progress can coexist: "
              "an on-time interim response need not be final closure. Do not label these rates customer satisfaction "
              "or successful-resolution rates. Recent complaints have had less time to close.", "",
              "## 9. Consumer complaint narratives", "",
              f"- Narrative column present: **{'Yes' if s['narrative_column'] else 'No'}**.",
              f"- Non-empty narratives available: **{s['narrative_count']:,} / {n:,} ({fmt_pct(percent(s['narrative_count'], n))})**.",
              "- Coverage is availability in this CSV, not a measure of whether consumers originally wrote a narrative.", ""]
    if not s["narrative_column"]:
        lines += ["The entire narrative field is absent; it is not merely a column of missing cells. "
                  "The file also cannot reveal why that field was omitted. Do not synthesize customer quotations or "
                  "infer sentiment from short issue categories.", ""]
    lines += [f"Publication context: [CFPB announced on August 14, 2026]({SOURCE_NARRATIVES}) that it would cease "
              "publishing narratives in the database. This is relevant background, not proof of this file's provenance "
              "or the precise reason for any omitted field. No additional complaint data was downloaded.", "",
              "## 10. Data quality findings", "",
              markdown_table(["Check", "Finding"], [
                  ("Columns present but 100% missing", ", ".join(name for name in frame if s["missing"][name] == n) or "None"),
                  ("Blank/whitespace-only source cells", f"{sum(s['blank_missing'].values()):,}"),
                  ("Non-blank source cells interpreted as missing (NA tokens)", f"{sum(s['sentinel_missing'].values()):,}"),
                  ("Cells with leading/trailing whitespace", f"{sum(s['whitespace'].values()):,}"),
                  ("Extra category labels differing only in case", f"{sum(s['case_variants'].values()):,} across checked fields"),
                  ("Non-missing state labels outside common state/territory/military codes", f"{s['state_nonstandard']:,} rows; review label conventions"),
                  ("Exact duplicate rows", f"{s['duplicate_rows']:,}"),
                  ("Repeated complaint IDs", f"{s['repeated_ids']:,}"),
                  ("Conflicting repeated complaint IDs", f"{s['conflicting_ids']:,}"),
                  ("Invalid non-empty date values", f"{sum(check['invalid'] for check in s['dates'].values()):,}"),
                  ("Dates later than analysis time", f"{sum(check['future'] for check in s['dates'].values()):,} cells"),
                  ("Date sent before date received", f"{s['sent_before_received']:,} rows"),
                  ("Unexpected non-empty timely-response values", f"{s['timely_unrecognized']:,}"),
              ]), ""]
    if s["state_review"]:
        lines += ["State labels to review (aggregate counts, not individual addresses):", "",
                  markdown_table(["State label", "Rows"], s["state_review"].items()), "",
                  "A full territory name mixed with two-letter codes is a naming-convention issue, "
                  "not necessarily an invalid location. Confirm a mapping before standardizing labels.", ""]
    lines += ["### ZIP formatting", "",
              markdown_table(["Format", "Rows", "% of all rows"],
                             [(name, f"{count:,}", fmt_pct(percent(count, n))) for name, count in s["zip_formats"].items()]), "",
              "Masked ZIPs are privacy-related information loss, not automatically corrupt data. "
              "Do not guess masked digits. Nonstandard state labels require a reviewed mapping; missing or "
              "privacy-suppressed geography limits geographic comparisons. Date fields arrived as text and must be "
              "parsed before filtering or sorting. Preserve the original CSV and apply any future cleaning to a copy.", "",
              "## 11. Product Manager interpretation", "",
              "### Evidence-backed business insights", ""]
    top_issues = frame["Issue"].value_counts()
    if not top_issues.empty:
        top_issue, top_count = top_issues.index[0], int(top_issues.iloc[0])
        lines += [f"- The leading issue is **{top_issue}**: **{top_count:,} complaints "
                  f"({fmt_pct(percent(top_count, n))})**. This is a prioritization signal, not a proven root cause."]
    lines += [f"- **{fmt_pct(percent(s['timely_yes'], valid_timely))}** of recognized timely flags are Yes, "
              f"while **{s['in_progress']:,}** complaints remain In progress. Speed, closure, and customer outcome should be tracked separately.",
              "- Company/issue breakdowns can locate concentrated friction; compare issue mix and customer-base context "
              "before judging one company's performance.",
              "- Monthly changes can help decide where to investigate. Release histories, transaction volumes, "
              "and direct customer research are needed to explain changes.", "",
              "### Dashboard KPIs we can build later", "",
              markdown_table(["KPI", "Definition / caution"], [
                  ("Complaint volume", "Row count and distinct complaint IDs, using Date received and selected filters."),
                  ("Monthly volume and comparable MoM", "Monthly counts; compare equivalent complete periods and flag publication lag."),
                  ("Issue/sub-issue share", "Category count divided by complaints in the selected scope; disclose missing categories."),
                  ("Company complaint share", "Company count divided by selected complaints; not a rate per customer."),
                  ("Timely-response rate", "Yes divided by Yes + No; display missing/unrecognized flags separately."),
                  ("Recorded closure and in-progress shares", "Closed or In progress divided by all selected complaints; not satisfaction."),
                  ("Reported relief share", "Monetary/non-monetary relief divided by all complaints or closed complaints; label denominator."),
                  ("Data completeness", "Non-missing fraction per column, narrative availability, and duplicate-ID checks."),
              ]), "",
              "Not supported: NPS, CSAT, churn, revenue loss, true time to resolution, repeat-customer rate, "
              "or complaints per 1,000 customers. Their inputs are absent.", "",
              "### Product opportunities to investigate (hypotheses)", ""]
    opportunities = [
        ("Dispute status and evidence guidance", r"dispute about a purchase|resolving a dispute", "Test whether clearer dispute stages, document checklists, and updates reduce confusion."),
        ("Account-closure communication", r"closed your account", "Investigate clearer reasons, next steps, and routes to appeal or recover access."),
        ("Rewards transparency", r"rewards", "Investigate understandable earning rules, eligibility explanations, and progress tracking."),
        ("Fee visibility", r"fees", "Investigate fee previews, alerts, and plain-language explanations."),
        ("Unexpected account-opening investigation", r"opened without my consent", "Investigate account-opening notifications and an accessible identity-fraud reporting flow."),
    ]
    subs = values(frame, "Sub-issue")
    opportunity_rows = []
    for title, pattern, hypothesis in opportunities:
        count = int(subs.str.contains(pattern, case=False, regex=True, na=False).sum())
        if count:
            opportunity_rows.append((title, f"{count:,} ({fmt_pct(percent(count, n))})", hypothesis))
    if opportunity_rows:
        lines += [markdown_table(["Opportunity", "Matching sub-issue rows", "What to validate"], opportunity_rows), "",
                  "Evidence counts are case-insensitive matches on sub-issue labels, not narrative analysis. "
                  "These are research hypotheses; validate with interviews, support tickets, and product usage "
                  "before promising impact or writing requirements as established facts.", ""]
    else:
        lines += ["Start with the leading issues above and validate their causes through interviews and support evidence.", ""]
    lines += ["### Dataset limitations", "",
              f"- [CFPB cautions]({SOURCE_LIMITS}) that complaints are not a representative consumer survey; "
              "company comparisons need size and market-share context. Publication timing can distort recent counts.",
              "- The observed company, product, and date scope restricts generalization. Export filters and "
              "collection completeness are unknown; preserve the source link/filter details separately when available.",
              "- Issue selections describe reported problems, not independently verified causes, product defects, "
              "or legal findings. No causal or severity ranking is justified by counts alone.",
              "- Missing optional fields, privacy masking, and limited geography constrain segmentation. "
              + ("No narrative text means no direct voice-of-customer quotations or defensible narrative sentiment analysis."
                 if s["narrative_count"] == 0 else
                 "Narrative-based conclusions apply only to records with available text and need their own quality review."),
              "- This is a snapshot of statuses, not a history of state changes. It lacks response/closure dates, "
              "satisfaction, company customer counts, financial impact, and product-usage measures.", "",
              "## 12. Suitability for RAG and AI agents", "",
              "RAG means retrieving relevant source material before an AI answers. An agent is a program that "
              "can choose and use tools to complete a task.", ""]
    if s["narrative_count"] == 0:
        lines += ["**Structured analytics: suitable. Narrative-based RAG: not suitable with this file alone.** "
                  "A future assistant can answer company, category, and time-period questions using a controlled "
                  "Pandas query tool. Wrapping a category row in a sentence does not recreate the missing customer story.", ""]
    else:
        lines += ["**Structured analytics: suitable. Narrative RAG: potentially suitable for the covered subset**, "
                  "after privacy review, retrieval-quality evaluation, and clear coverage disclosure.", ""]
    lines += ["- For product-knowledge RAG, use separately provided, authorized product documents, FAQs, "
              "and policies with source/version metadata. No such corpus is present in this CSV.",
              "- Future agents can produce aggregate evidence tables, monitor trends, draft research questions, "
              "and outline PRDs with counts and source references. They must distinguish observations from hypotheses "
              "and abstain from claims requiring missing evidence.",
              "- Preserve source references and filters; require human review of decisions. External competitive "
              "research needs separate sources and is not supported by this CSV alone.",
              "- Any future narrative ingestion needs privacy review and defenses against instructions embedded "
              "in retrieved text. This analysis creates no embeddings, uses no model, and makes no external calls.", "",
              "## Reproduce this report", "", "```sh", "uv run python -m services.eda", "```", "",
              "Optional paths and analysis timestamp:", "", "```sh",
              "uv run python -m services.eda --input data/raw/customer_complaints.csv --output docs/eda_report.md --as-of 2026-12-26T23:59:59Z",
              "```", "",
              "The script requires Date received, Company, Issue, and Complaint ID. It supports absent optional "
              "fields and fails clearly for empty datasets or missing required columns. It loads the CSV into "
              "memory; much larger future exports may need chunked processing. The only output is this aggregate report.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/customer_complaints.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/eda_report.md")
    parser.add_argument("--as-of", help="Optional ISO analysis time; defaults to now in UTC.")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("Output must differ from input; the source CSV is never overwritten.")
    before = fingerprint(args.input)
    raw, frame, types = load_data(args.input)
    stats = analyze(raw, frame, types, args.as_of)
    report = render_report(stats, args.input, before, args.input.stat().st_size)
    if fingerprint(args.input) != before:
        raise RuntimeError("Source file changed during analysis; report was not saved. Re-run on a stable file.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(f"Analyzed {stats['rows']:,} rows and {stats['columns']} columns.")
    print(f"Report: {args.output}")
    print(f"Exact duplicate rows: {stats['duplicate_rows']:,}; repeated complaint IDs: {stats['repeated_ids']:,}.")
    print(f"Narratives: {stats['narrative_count']:,} / {stats['rows']:,}.")
    print(f"Source SHA-256 unchanged: {before}")


if __name__ == "__main__":
    main()
