# Product Opportunities and Prioritization — Prompt 9

## What is built

The existing Product Opportunities page now offers three tabs: Discover
Opportunities, Opportunity Backlog, and Prioritization Matrix. The original six
navigation items and navy/teal design are preserved. PRD Studio now extends the
approved-opportunity handoff into manual or optional AI drafts, editing, review,
and exports. See [PRD Studio](prd_studio.md) and the current [QA report](qa_report.md).

The page follows the existing Active Dataset selector. Until a source is explicitly
selected, Product Opportunities and PRD Studio use the CFPB page default. Select
BANKING77 to use its saved Customer Explorer examples, or select an activated
upload for your own data. Each dataset has its own opportunity backlog, evidence,
and PRD handoff. Nothing is merged across sources.

## Beginner workflow

1. Choose a dataset. In Discover Opportunities, explore saved examples, supplied
   categories/issues, supplied intents, or a manual idea. The initial discovery
   method uses an available source: saved examples first, otherwise categories,
   intents, or manual entry. This is navigation convenience, not prioritization.
2. Select supporting evidence and choose Create Opportunity from Evidence, or use
   Create Opportunity for a manual idea. Review evidence and the source records.
3. Enter a title and customer problem. Complete the other PM fields as useful.
   Observed records are shown separately from PM problem framing, potential causes,
   proposed solutions, assumptions, and expected outcomes.
4. Optionally enter Impact, Confidence, and Effort, then check Use these scores as
   my PM estimates. Otherwise the opportunity remains unscored. Save Opportunity
   adds it to the backlog with a unique ID.
5. Search/filter/sort the backlog, inspect an opportunity, and use Edit Opportunity
   to update it. Review evidence before changing status to Approved for PRD and
   explicitly confirm the review. A manual idea without source evidence can be
   saved but cannot be approved for PRD.
6. Use Create PRD on an approved opportunity. PRD Studio displays the opportunity,
   PM hypotheses, source identity, and evidence bundle, ready for the next prompt.
7. Use Export Opportunities and download JSON to retain and restore the full work.
   CSV is available for spreadsheet review. The app does not save it permanently.

## Evidence means source records, not demand

Discovery uses deterministic Pandas groups from actual category, subcategory, and
intent fields, plus existing saved evidence. It does not invent labels, feedback,
root causes, solutions, sentiment, customer demand, or score inputs.

- **CFPB:** supporting counts are complaint rows, not unique customers or
  population-adjusted complaint rates. This supplied export has no narratives.
  Structured issue/company/product/date examples remain available; no substitute
  narrative is generated.
- **BANKING77:** counts/shares describe labelled training examples. Business
  categories remain ProductIQ's existing grouping. Frequencies are not estimates
  of market demand or the number of customers with a problem.
- **Custom uploads:** discovery adapts to the mapped fields. Category-only files
  support grouped evidence; feedback-only files can use saved customer examples or
  manual ideas. Subcategory is never substituted for intent. Missing capabilities
  have helpful explanations.

Each evidence item records its dataset ID/name, source field and label, actual
record membership, source-row count, denominator, share, up to five original
examples, and optional PM research note. Shares use the whole active source as
the denominator, not a forecast. A saved example contributes one source row.

An opportunity's Evidence Count is the union of linked source IDs. Linking a
category, its intent group, and an already-included saved example does not count
the same row three times. Distinct rows containing duplicate text remain distinct
source records, not distinct customers. Snapshots survive removal of the original
saved item from Customer Explorer. Original datasets are never changed.

Review evidence snapshots and original examples shows the linked facts and labels
PM notes separately. All linked source records can be inspected in a scrollable
table and downloaded safely. Before saving/approving, evidence membership and
example content are checked against the current source; stale or foreign evidence
is rejected. Changing the evidence resets the approval-review confirmation.

A transparent investigation question can be assembled from selected labels. It is
explicitly a research prompt, not a generated product recommendation.

## Opportunity fields and workflow

Required fields are opportunity title and customer problem. Optional fields are
target segment, backlog category, potential root cause, proposed solution,
alternative solution, expected customer benefit, expected business impact,
proposed success metric, assumptions, risks, and owner. Category is a PM backlog
label and does not relabel the source data.

Statuses are Discovered, Under Review, Validate Further, Approved for PRD, and
Deferred. Approval requires at least one linked source record plus the explicit
review checkbox. This records the PM's review; it does not prove a root cause or
validate a proposed solution. Editing an approved item requires another explicit
review to retain approval.

Each opportunity has an `OPP-…` ID, dataset provenance, UTC timestamps, and a
revision number. Editing retains the ID. Delete Opportunity requires the checkbox
for that opportunity; choosing a different opportunity resets confirmation.
Deletion removes any prepared handoff for it, while retaining source data and
Customer Explorer's saved evidence. Export first if the opportunity must be kept.

The backlog has literal case-insensitive search across ID, title, category, and
owner; status and category filters; configurable sorting; and detailed evidence,
problem, hypothesis, solution, and scoring views. Native table headers also allow
sorting the displayed table. Editing uses the dedicated form rather than silently
changing calculated fields in a spreadsheet.

## Scoring in simple English

This is an adapted impact-confidence-effort framework:

`Priority Score = (Impact × Confidence) / Effort`

| Input | Low score | High score |
| --- | --- | --- |
| Impact | 1: minimal benefit | 5: significant customer/business benefit |
| Confidence | 1: weak support | 5: strong validated evidence |
| Effort | 1: very low implementation effort | 5: very high effort |

For example, Impact 4 × Confidence 3 ÷ Effort 2 gives a score of 6. Higher impact
or confidence raises the score; higher effort lowers it. All inputs must be whole
numbers from 1–5. The possible score range is 0.2–25. The app never derives
confidence or effort from complaint/example frequency.

The form starts with unchecked Use these scores as my PM estimates. Its initial
input values of 1 are controls, not assigned ratings: unconfirmed opportunities
remain unscored, sort last, and do not appear on the scatter plot. PM-confirmed
manual ideas with zero evidence can appear as hypotheses but cannot be approved.

Four KPI cards calculate active-dataset counts: total opportunities, status Under
Review, high-priority opportunities, and status Approved for PRD. High priority
means a confirmed score at or above the configured threshold, initially 9. The
threshold is a transparent operational convention, not a measured business KPI.
It can be changed in Prioritization Matrix → High-priority definition. The KPI
includes every status, including Deferred; use backlog filters for workflow work.

## Matrix

The Plotly chart uses Effort on X and Impact on Y. Bubble size reflects supporting
source rows with a visible minimum and a readability cap. Color/legend indicates
status, and hover includes title, ID, confidence, record count, and score. Exact
positions reflect PM inputs; scores are not changed to separate overlapping points.

Dashed lines at 3 divide Quick Wins (higher impact/lower effort), Major Projects
(higher impact/higher effort), Fill-ins (lower impact/lower effort), and Reconsider
(lower impact/higher effort). Points on a line are borderline. These labels guide
a discussion, not automatic implementation decisions. A ranked table below the
chart also includes unscored items, placed last.

## Export, import, and privacy

All opportunity data lives in per-session state at
`productiq_opportunities[dataset_id]`. Separate browser sessions do not share these
stores, and no database, disk persistence, global upload cache, or external API is
used. Session loss/reload/server restart can clear the work. Temporary form/filter
state resets when the dataset changes; saved backlogs remain under their source.

JSON export includes all fields, evidence snapshots/membership, dataset provenance,
column mapping/interpretation metadata, and the priority threshold. Restore uses
this ProductIQ JSON format, with a 20 MB limit and up to 1,000 opportunities per
import. Import is explicit and atomic: all records are validated before the active
backlog is changed. Existing opportunity IDs require explicit replacement
confirmation; new IDs are added without deleting unrelated opportunities. Imported
PM scores, hypotheses, and approvals remain user judgments, not independently
validated findings. Scores and supporting counts are recalculated.

The original dataset must be active before restoration. For an uploaded CSV in a
new session, first import the same source file with the same mapping and
interpretation settings; these settings are included in the opportunity JSON's
dataset metadata as a reference. The opportunity export does not contain the
complete raw dataset. Foreign dataset IDs, unavailable source IDs, altered example
text, invented counts, invalid scores/statuses, and malformed exports are rejected.
JSON is for restoration; CSV is for human review and is not an import format.

CSV downloads use the existing formula-safe exporter, which prefixes risky string
cells in the exported copy. Original stored values stay unchanged. Exported
opportunities/evidence can contain private customer data: keep downloaded files
private. Their default opportunity/PRD filenames are now Git-ignored if placed in
this workspace. No files are automatically created under `data/`.

Removing/replacing an uploaded dataset now also removes its opportunity backlog
and prepared PRD handoff, alongside saved evidence. Data Sources warns about this
before confirmation and recommends exporting opportunities first. Sample datasets
and other dataset collections remain available.

## PRD handoff

Create PRD copies the approved opportunity and evidence into
`productiq_prd_handoffs[dataset_id]`, then requests navigation to PRD Studio.
Opportunity ID, dataset ID/name/source, revision, and review provenance are retained.
PRD Studio can also load a selected approved opportunity directly and download a
JSON input bundle. This is source preparation, not a generated PRD.

If the source opportunity changes, is removed, or loses approval, the previous
bundle is hidden as stale until a current approved opportunity is loaded. Dataset
switches never show another dataset's input bundle. The opportunity page itself
makes no AI calls. [PRD Studio](prd_studio.md) now provides manual or explicitly
consented AI generation/review. No RAG, agents, or embeddings are implemented.

## Files

| File | Responsibility |
| --- | --- |
| `services/opportunities.py` | Evidence catalog/validation, session stores, CRUD, scoring, search/sort, export/import, and PRD input snapshots. |
| `components/opportunity_workspace.py` | Discovery, form, backlog, confirmation, transfers, KPI cards, and matrix presentation. |
| `components/opportunity_charts.py` | Shared-style interactive impact/effort chart. |
| `components/prd_handoff.py` | PRD Studio's reviewed-input staging screen. |
| `pages/product_opportunities.py`, `pages/prd_studio.py` | Existing page routes now call their implemented components. |
| `services/dataset_manager.py` | Clears incompatible opportunity/PRD controls on switching; removes associated collections when an upload is removed/replaced. |
| `components/import_workspace.py` | Extends upload removal/replacement warnings to cover opportunities and handoffs. |
| `tests/test_opportunities.py` | New synthetic/real-source service and application tests. |
| `tests/test_app.py` | Updated navigation expectations for the implemented pages. |
| `.gitignore`, project guides | Protect default download names and document current behavior. |

No dependencies, dataset contents, EDA/preprocessing logic, design tokens, or
navigation items were changed.

## Validation and practical limits

The Prompt 9 suite passed 103 tests: the previous 90 plus 13 opportunity tests.
Checks cover creation/editing/deletion, required fields, score limits and unscored
items, dynamic counts, literal search/filter/sort, source evidence linkage,
overlapping groups, legacy BANKING77 saved IDs, CFPB's absent narratives, import
atomicity/conflicts/tampering/foreign datasets, CSV formula safety, dataset/session
isolation, upload removal cleanup, approval, snapshots, and PRD input rendering.
Existing Overview, Complaint Analytics, Customer Explorer, CSV upload, EDA, and
preprocessing regressions remain passing. All four source/processed fingerprints
match the previously recorded values.

PRD navigation is requested after the page registry is initialized, and the
automated test clicks Create PRD and verifies the destination and payload with
the same session. The browser review attempt
was blocked by the browser tool's network-policy/desktop-update requirement.
Visual layout, laptop overflow, real chart interaction, and a formal accessibility
review also remain unverified. The same tested native components and design tokens
are reused.

## Run

```sh
uv run streamlit run app.py
```

```sh
uv run python -m unittest discover -s tests -v
```
