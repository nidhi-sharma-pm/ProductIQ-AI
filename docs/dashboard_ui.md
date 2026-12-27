# Week 1 — Professional Overview dashboard

Prompt 8A adds a sixth navigation item, Data Sources, and a shared source selector.
The original CFPB behavior described below remains the default. Other explicitly
selected sources use capability-aware views. See [the CSV import guide](data_sources.md)
for the import architecture and [Product Opportunities](product_opportunities.md)
for the current complete 124-test validation result.

## What is built

A CFPB Overview with real data, company/date/issue filters, four KPIs, four
interactive Plotly charts, and four deterministic business observations. The
header shows the observed dataset date range in UTC and identifies CFPB.

The five workspace pages are Overview, Complaint Analytics, Customer Explorer,
Product Opportunities, and PRD Studio, with Data Sources as a utility. Complaint
Analytics, Customer Explorer, and Product Opportunities are implemented; PRD Studio
supports manual/optional AI drafts and review; see [PRD Studio](prd_studio.md).
No settings, authentication, chatbot, or future-week menu entries are included.
Earlier unregistered screen files are not exposed through navigation; native
`st.navigation` disables automatic folder-based navigation once initialized.

## Files and responsibilities

| Location | Role |
| --- | --- |
| `app.py` | Starts the app and registers one native navigation menu. |
| `utils/navigation.py` | The five Week 1 titles, icons, routes, and default page. |
| `pages/dashboard.py` | Overview orchestration: load once, filter once, render all results from that selection. |
| Other registered `pages/*.py` files | Complaint Analytics, Customer Explorer, Product Opportunities, PRD input review, and Data Sources. |
| `components/filters.py` | Native company, date-range, issue, and reset controls. |
| `components/overview.py` | KPI row, two chart rows, and Key Insights presentation. |
| `components/charts.py` | Shared chart styling, company series, count/percentage labels, and hover text. |
| `components/ui.py` | Logo, page headers, KPI cards, statuses, and empty states. |
| `services/dashboard_analytics.py` | Pure Pandas filtering, calculations, distributions, and insight generation. |
| `services/data_loading.py` | Cached, read-only loading and meaningful availability states. |
| `utils/styles.css` | Compact card treatment, typography, and small-screen stacking. |
| `tests/test_app.py`, `tests/test_dashboard.py` | UI, data, filter, chart, caching, and error-state checks. |

The existing theme and local logo remain. EDA scripts, preprocessing pipeline,
its tests, Python/UV configuration, dependencies, and raw/processed files are
preserved. No package was installed.

## Navigation

Streamlit's supported `st.Page` and `st.navigation` APIs associate each menu item
with a Python screen file. Streamlit highlights the active page and supplies the
sidebar collapse/expand behavior. `st.logo` keeps the original ProductIQ mark at
the top. The old radio menu and broader grouped navigation are not used.

## CSV loading and caching

The Overview reads only `data/processed/cfpb_cleaned.csv`, through the existing
schema-aware `load_cfpb_cleaned` function. It restores UTC dates, string IDs/ZIPs,
nullable flags, and derived types. Missing, empty, or malformed processed files
show an actionable message instead of invented metrics or a traceback.

BANKING77 remains logically separate and reserved for Customer Explorer and
subsequent intent analysis. It is not loaded by the Overview and contributes
nothing to complaint counts, charts, percentages, or insights. No datasets are
merged, regenerated, or written by the UI.

Caching means remembering a recently loaded file in memory, so every filter
click does not reread the CSV. `st.cache_data` keys include source identity, path,
modification time, and size. A changed file gets reloaded; each caller receives
an independent copy. Refresh data clears this cache without editing CSVs or
running preprocessing, and retains valid filter choices.

## Filter behavior

All results use the same filtered CFPB DataFrame. Company and issue selections
match the original processed categories. All companies/All issues apply no
category restriction. Reset filters restores both to All and restores the full
observed date span.

Both date endpoints are inclusive UTC calendar days, including complaints late
on the end date. Choosing just one endpoint produces a clear warning and hides
results until the range is complete. Reversed or invalid ranges are rejected by
the calculation service. The native picker constrains choices to the dataset's
observed date bounds. A combination with no matches shows an empty state and a
reset suggestion, rather than stale charts or fabricated zero results.

In a full-date scope, any undated complaints remain in totals but cannot appear
on the monthly chart. Narrowing the date range excludes them and the UI explains
this. With no valid dates at all, the date control is disabled; non-temporal
analysis can still work. Missing issue/company/response labels have explicit
display buckets in distribution charts; distinct-label KPIs exclude nulls.

## KPI definitions

| KPI | Calculation |
| --- | --- |
| Total Complaints | Filtered CFPB rows; not necessarily unique customers. |
| Companies Analyzed | Distinct non-missing companies in the filtered rows. |
| Unique Issue Categories | Distinct non-missing original CFPB issue labels. |
| Timely Response Rate | Yes / (Yes + No), multiplied by 100. Unknown flags are excluded and disclosed. An absent denominator shows an em dash. |

Verified unfiltered values are 21,694 records, two companies, 16 issue categories,
and 99.80% timely responses (21,650 / 21,694). These figures are verification
observations, not constants used by the application.

## Chart definitions and cautions

- **Monthly Complaint Trends:** counts by UTC received month with separate,
  zero-filled company series on a shared month axis. Legend controls allow
  comparisons without changing the underlying selection. Hover shows company,
  month, count, and coverage status.
- **Top 5 Customer Issues:** ranked counts and percentages of all selected rows,
  with wrapped issue names and full hover labels. Ties use alphabetical ordering.
- **Company Comparison:** selected company counts and shares, including a missing
  label bucket if needed. These are complaint-volume shares, not company
  performance or market-share measures; customer-population sizes are absent.
- **Company Response Breakdown:** actual recorded response labels with counts
  and percentages. Missing categories are Not recorded. A timely response or a
  closed status does not establish successful resolution or satisfaction.

Amber diamonds identify preprocessing boundary-month warnings, unknown source
coverage, and months cut short by a user date selection. Source-wide warnings
remain when filtering by company or issue, even if a particular filtered month
contains zero records. Zero counts inside the selected observed span are shown
explicitly. Interior/non-flagged months are not certified complete.

## Key Insights

Pandas generates four observations: the most reported issue, most reported
sub-issue, in-progress share, and highest eligible complaint month. Each includes
counts or an explicit evidence-availability explanation. They update with all
three filters and contain no model calls or unsupported explanations of causes.

Peak-month comparisons exclude source-boundary months, unknown-coverage months,
and months only partly selected by the date filter. When none are eligible, the
app says so. For the unfiltered file, the observations include 7,246 leading-issue
complaints, 6,208 leading-sub-issue complaints, 1,404 in progress (6.47%), and
October 2026's 2,282 complaints as the highest eligible month. Tied peaks choose
the earliest month. None of these frequencies establish market demand.

## Validation and limits

The full suite now passes **72 tests**, including EDA/preprocessing, Complaint
Analytics, and Customer Explorer checks. Overview UI/service checks verify all five routes, actual KPI baselines, individual
and combined filters, reset, incomplete/reversed ranges, inclusive date endpoints,
empty selections, missing/unreadable/header-only files, nulls, zero denominators,
company-series reconciliation, chart distributions, dynamic insight evidence,
partial-month eligibility, cache reuse, refresh, and copy isolation.

The live app was rendered in Chrome and the five-item sidebar, filter row, KPIs,
company trend lines, long issue labels, and count/percentage text were visually
reviewed. Automated tests validate the second chart row and insight calculations.
A full cross-browser, small-device, or formal accessibility audit remains
unverified; responsive stacking is included but should be reviewed on target
hardware. Raw and processed file fingerprints were checked after implementation.

## Run

```sh
uv run streamlit run app.py
```

Open the local URL printed in the terminal (normally http://localhost:8501).
The development preview may use port 8502 when another local app uses 8501.

```sh
uv run python -m unittest discover -s tests -v
```

See [Complaint Analytics](complaint_analytics.md) and
[Customer Explorer](customer_explorer.md) for their implementation and validation.
See [Product Opportunities](product_opportunities.md) for prioritization and PRD input review.
No RAG, vector storage, agents, model calls, fine-tuning, or deployment is part of
this dashboard implementation.
