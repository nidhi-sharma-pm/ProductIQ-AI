# Data Sources — Universal CSV Upload and Smart Column Mapping

## What changed

Prompt 8A adds a Data Sources utility beneath the five existing workspace pages,
plus a compact Active Dataset selector. It extends the existing app rather than
rebuilding it. Dependencies and the EDA/preprocessing pipelines are unchanged.

Before a source is explicitly selected, the original behavior remains: Overview
and Complaint Analytics use CFPB, and Customer Explorer uses BANKING77. The
sidebar identifies that page's default. Choosing a source in the selector or a
Use Dataset card applies it consistently to all three analytical pages. The
original detailed CFPB screens and BANKING77 explorer remain available when
those sources are selected on their original pages. Cross-source selections and
uploaded data use the shared adaptive workspace. Prompt 9 implements Product
Opportunities and PRD input review using the same active dataset and isolated
evidence. See [the opportunity guide](product_opportunities.md); the complete
application suite now passes 124 tests.

Data Sources shows each sample's actual row count, original column list, source,
status, details, and Use Dataset action. One uploaded dataset can be active in a
session at a time. Datasets are never merged. Uploading or validating a draft does
not replace the active dataset; activation is a separate explicit action.

## The four-step import

1. **Upload:** Choose a `.csv` file, review its name, size, detected encoding and
   separator, row/column counts, detected headers, and first ten rows. Enter a
   dataset name. Download Sample Template provides ten clearly synthetic examples
   with synthetic IDs and company names. Additional fields are optional.
2. **Map Columns:** Review each original column, sample values, suggested field,
   status, and editable dropdown. Accept suggestions requiring review, correct
   them, leave columns unmapped, or explicitly ignore them. A scrollable mapping
   area keeps large files' column lists from making the page excessively long.
   Reset mappings restores suggestions. Back buttons let you revisit decisions.
3. **Validate:** Confirm date interpretation, rating scale, response-status meaning,
   and location type where applicable. Review four quality cards, field-level
   missing counts/percentages, findings, and the standardized preview. Download
   Data Quality Report contains both field information and validation checks.
4. **Activate:** Review name, record count, mapped fields, warnings, and available
   or unavailable features. Activate Dataset updates the selection and clears
   incompatible filters. Go to Overview opens the dashboard. Replacing an existing
   upload requires confirmation that its data and saved evidence will be removed.

The default limit is **20 MB**, adjustable from 1–100 MB in Import options. The
uploader and ingestion service both enforce the chosen limit. UTF-8 and UTF-8
with BOM are detected. Comma, semicolon, and tab separators are inspected; quoted
commas and multiline messages are supported. Manual separator and UTF-8,
Windows-1252, or Latin-1 encoding choices are available. A legacy encoding is not
silently guessed. Binary/NUL-containing files, empty/header-only files, empty or
duplicate headers, mismatched row widths, invalid quoting, and excessive size
produce understandable errors. Numeric-only first rows are rejected as likely
missing headers. Arbitrary text-only headerless CSVs cannot be identified reliably:
users must check that the first row really names columns. Blank physical separator
lines are ignored; explicit empty cells and empty CSV records such as `""` remain.

## How mapping works

The configurable alias dictionary lives in `services/standard_schema.py`.
Capitalization, surrounding whitespace, spaces, and punctuation in header names
are normalized for matching. Original headers and values remain in the raw copy.
An exact alias such as `review_text` maps to customer feedback. Conservative
spelling suggestions require both a close match and a clear lead over alternatives;
they are never treated as proof of meaning. Rating samples are inspected for
numeric values. Date, rating, status, timely-response, and location suggestions
require review. No invented numerical confidence score is shown.

Generic headers `label`, `score`, and `type` remain unmapped until a person chooses
their meaning. For example, you can manually map an industry-specific `Voices`
column to Customer Feedback. Category, subcategory, and intent remain distinct;
none is silently substituted for another. Mapping two source columns to the same
standard field blocks validation until the conflict is resolved.

Statuses are Auto-matched, Suggested — Review Required, Manually Mapped,
Unmapped, and Ignored. Suggested fields can be accepted individually. Unmapped
and ignored fields remain available in the original session dataset but do not
contribute to standardized calculations.

## The standard schema in plain English

A schema is a shared set of field names. It lets the same dashboard understand
files with different original headers. Each field is optional individually, but
at least one non-empty analytical field is required: feedback, category,
subcategory, intent, or a usable numeric rating.

| Standard field | Meaning |
| --- | --- |
| `record_id` | The supplied record identifier, preserved as text. |
| `customer_feedback` | The original customer message or review. |
| `date` | The supplied event/received date, standardized to UTC separately from raw text. |
| `company`, `product` | Supplied company and product/service values. |
| `category`, `subcategory` | Supplied broad and detailed topics. |
| `intent` | A supplied label describing the request. |
| `rating` | A numeric score on the source's confirmed scale. |
| `response`, `response_status` | Supplied reply text and workflow status. |
| `timely_response` | A supplied, validated yes/no timeliness flag. |
| `location`, `channel` | Supplied location and source channel. |
| `sentiment`, `priority` | Supplied sentiment and priority labels; neither is generated. |

An additional `internal_id` is always created to make selection reliable even if
source IDs are duplicated or absent. Its dataset namespace incorporates source
content, mapping, and interpretation options. A row-content fingerprint and
occurrence number distinguish duplicate records. IDs are stable for unchanged
source content and import settings; changing interpretation creates a new dataset
identity. Original IDs, leading zeros, all rows, and all raw columns are retained.

## Validation decisions

**Errors block activation:** conflicting mappings, absent analytical values,
unresolved ambiguous dates, an unconfirmed usable rating scale, or invalid scale
bounds. A rating-only dataset with no usable numeric scores is also blocked.

**Warnings allow activation:** missing/empty fields, duplicate records and IDs,
invalid dates, invalid/out-of-range ratings, unsupported timeliness flags,
unrecognized locations, surrounding whitespace, inconsistent label capitalization,
and unexpected categorical formatting. Optional expected-label lists allow a PM
to flag values outside their own known categories, intents, status, sentiment, or
priority labels. The app does not invent an industry taxonomy or delete outliers.

Missing Values counts empty cells in mapped original fields; Records Requiring
Review counts unique rows with at least one row-level warning/error, not the sum
of warning occurrences. Literal values such as `NA` and `NULL` are preserved as
text because they may be meaningful codes. Whitespace-only values count as empty.

Raw values stay unchanged. A separate standardized frame trims categorical edges,
parses dates in UTC, and converts valid numeric ratings. Original feedback text,
including punctuation and negations, is preserved. Invalid date/rating values are
unavailable only for the relevant calculations; the original record remains.
Unknown timely flags are not treated as late. Label capitalization variants are
flagged without being merged.

Dates such as `04/05/2026` require day-first/month-first preference or an explicit
format. Ratings never automatically assume 1–5. You may confirm an unbounded source
scale or supply bounds. Out-of-bounds ratings are flagged and excluded from numeric
summaries, with originals retained. Response breakdown requires confirmation that
the supplied statuses actually describe responses/workflow.

## How the dashboard adapts

The capability service checks usable values and confirmed meanings rather than
assuming a header guarantees a working feature. Filter changes also recalculate
what is useful in the current selection. Helpful explanations replace unsupported
charts. Uploaded rows are called records or feedback, rather than complaints.

| Available information | Enabled features |
| --- | --- |
| Feedback | Literal search, table/card exploration, details, word lengths, local word/phrase frequencies, evidence saving. |
| Category/subcategory | Separate distributions and filters; no automatic intent inference. |
| Intent | Intent filters, distribution, drill-down, and two-intent comparison. |
| Valid dates | Inclusive UTC date filtering, monthly counts, cautious period comparisons. |
| Company | Company filter; comparisons require at least two companies. |
| Confirmed numeric rating | Average rating, distribution, and rating filter. |
| Confirmed response status | Supplied response-status distribution. |
| Location | Location distribution; maps require confirmed US state codes. |
| Supplied sentiment | Distribution of those existing labels. |
| Validated timely-response values | Recognized yes/no rate; unknowns excluded. |

Overview chooses up to four relevant cards and uses fewer cards when less
information is available. No blank cards are inserted to fill space. Monthly
charts retain zero-count interior months and disclose incomplete boundaries.
Period comparisons exclude source boundaries and selected partial months, require
two eligible interior months, and avoid percentage growth with baselines below
20. These rules do not certify that a source month is complete.

Maps use the existing local 50-state geometry without remote tiles or tokens.
DC, territories, cities, and unsupported/missing locations remain in tables and
are accounted for separately. Map availability is not permission to infer geographic
identifiers from arbitrary strings. Company volumes are not quality rankings;
training examples are not market demand.

## Storage, evidence, and privacy

Uploads and drafts live only in this Streamlit session's server memory. They are
not written to disk, committed to Git, logged as raw messages, or passed to external
APIs. Uploaded text uses uncached local frequency calculations; it never enters
the shared cache used for the bundled samples. Streamlit usage statistics are
disabled in `.streamlit/config.toml`. The upload UI warns against sensitive data.

Session state means temporary memory associated with the current browser session.
It survives filters, tabs, and application-page navigation, but is not a permanent
database. Connection loss, reload, or server restart may clear it. This is a local
Week 1 workflow, not durable multi-user storage.

Evidence is separated by dataset identity. BANKING77 retains its existing store
and source IDs for compatibility; other sources use a dataset-keyed collection.
Uploaded IDs include their dataset namespace. Saving the same ID twice does not
replace notes or create duplicates. Switching filters or datasets does not delete
saved records. Saved records retain original feedback, supplied intent/category,
source name, stable ID, and PM note. Missing intent/category is left missing.

Removing or replacing an upload warns that its associated evidence, notes,
opportunities, and PRD handoff will be removed and requires confirmation. Export
opportunities first to keep them. Sample data and other evidence collections
remain available. Download evidence to retain a copy beyond the current session.
Product Opportunities now reads `evidence_store(st.session_state, dataset_id)`
to link the same saved records and notes to dataset-isolated opportunities.

Every CSV download, including existing evidence/complaint exports, uses a shared
spreadsheet-safe exporter. Strings beginning with formula operators or risky
control prefixes receive a leading apostrophe in the exported copy. Original
values and stored research notes are unchanged. Numeric ratings remain numeric.
This intentionally changes how risky strings appear in the downloaded CSV.

## Files created and changed

| Location | Role |
| --- | --- |
| `pages/data_sources.py` | New utility page entry point. |
| `components/import_workspace.py` | Dataset cards, four-step wizard, previews, validation, confirmation controls. |
| `components/dataset_controls.py` | Shared selector and source-selection callbacks. |
| `components/adaptive_workspace.py` | Shared capability-aware dashboards, exploration, comparison, and evidence UI. |
| `services/csv_ingestion.py` | Strict in-memory CSV reader and actionable errors. |
| `services/standard_schema.py` | Field descriptions, configurable aliases, conservative suggestions. |
| `services/data_validation.py` | Quality checks, standardized frame, row flags, stable IDs. |
| `services/dataset_capabilities.py` | Reusable feature availability and explanations. |
| `services/dataset_manager.py` | Session upload registry, activation, switching, removal, sample adapters. |
| `services/safe_export.py` | Spreadsheet-safe in-memory CSV downloads. |
| `tests/test_csv_import.py` | Synthetic ingestion, validation, state, and application tests. |
| `app.py`, `utils/navigation.py` | Utility navigation, import-state preservation, shared selector. |
| `pages/dashboard.py`, `pages/complaint_analytics.py`, `pages/customer_explorer.py` | Route non-native selections to adaptive views while preserving original sample screens. |
| `services/evidence.py` | Dataset-separated stores and protected downloads. |
| `services/customer_explorer.py` | Extracts an uncached frequency function; original sample path remains cached. |
| `services/complaint_analytics.py` | Routes existing exports through the safe exporter. |
| `components/ui.py` | Reuses KPI cards with small new field-appropriate icons. |
| `.streamlit/config.toml` | Disables usage statistics; existing design tokens remain. |
| `tests/test_app.py`, project guides | Six-route expectations and current architecture documentation. |

## Validation and remaining limits

The Prompt 8A suite passed **90 tests**: the previous 72 plus 18 import/adaptive
checks. Synthetic scenarios include feedback-only, feedback/ratings,
feedback/date/company, category-only, unrelated headers with manual mapping,
missing and duplicate values, invalid/ambiguous dates, ambiguous fields,
Unicode/punctuation, multiline messages, empty/headerless/duplicate-header CSVs,
no analytical fields, and spreadsheet formulas. UI checks cover upload through
activation, combined filtering, explicit source selection, rejection of missing
uploads, filter resets, switching back to original samples, comparisons/maps,
evidence isolation/notes/clearing, and original Overview/Complaint Analytics/
BANKING77 regressions. All four raw/processed dataset fingerprints match the
previous recorded values; their Git ignore rules remain effective.

The installed Streamlit test runner uses its legacy multipage path after
`switch_page`, so entrypoint sidebar controls are tested separately as well as
source-card actions across pages. The browser tool could list Chrome but refused
to attach, reporting that attachment requires a network policy and an updated
Codex desktop app. Final visual layout, native browser file-picking, laptop
scrolling/overflow, real-client map rendering, and a formal accessibility review
remain unverified.

Other limits: one upload per session; memory-based processing rather than streaming
large files; automatic encoding limited to UTF-8/BOM; no reliable automatic detection
of arbitrary text-only headerless files; exact local keyword matching rather than
semantic search; confirmed US-state maps only; and no automatic diagnosis of
industry-specific label meanings. No RAG, embeddings, model calls, agents, sentiment
generation, PRD generation, or future-week functionality was added.

## Run

```sh
uv run streamlit run app.py
```

Tests:

```sh
uv run python -m unittest discover -s tests -v
```

Choose Data Sources, download the synthetic template if helpful, and complete
Upload → Map Columns → Validate → Activate. No API key is required.
