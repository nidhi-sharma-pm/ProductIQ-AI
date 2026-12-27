# Customer Explorer and Intent Analysis — Prompt 8

Prompt 8A adds Data Sources and dataset-separated evidence. This guide describes
the preserved BANKING77 experience. An explicitly selected upload or CFPB source
uses a capability-aware view instead; see [the CSV import guide](data_sources.md).
Prompt 9 now consumes this saved evidence in [Product Opportunities](product_opportunities.md).
The current complete suite passes 124 tests.

## What this page does

Customer Explorer is a local research workspace for reading BANKING77 queries,
understanding intent labels, and collecting examples for later product discovery.
It uses only `data/processed/banking77_cleaned.csv`. CFPB remains on Overview and
Complaint Analytics. Neither dataset is merged, edited, regenerated, or sent to
an external API. No dependency was added.

The initial dataset contains **10,003 examples, 77 original intents, nine mapped
business categories, zero missing query texts, and zero missing intent labels**.
The application calculates its cards from the loaded data; these verification
figures are not hardcoded into the interface. These are training examples, not
unique customers, complaint volumes, or estimates of market demand.

## Files and responsibilities

| File | Responsibility |
| --- | --- |
| `pages/customer_explorer.py` | Existing route: header, dynamic cards, three tabs, and research context. |
| `components/explorer_workspace.py` | Search/filter controls, table/cards, query details, intent analysis, and evidence workspace. |
| `components/explorer_charts.py` | Consistently styled count/share and language-pattern charts. |
| `services/customer_explorer.py` | Literal search, filtering, sorting, pagination, text frequencies, diverse examples, comparisons, and research questions. |
| `services/evidence.py` | Reusable evidence schema, duplicate prevention, notes, removal, confirmed clearing, and CSV export. |
| `tests/test_customer_explorer.py` | Calculation, state, evidence lifecycle, and Streamlit application checks. |
| `tests/test_app.py` | Updated expectations for the implemented Customer Explorer route. |
| `components/ui.py` | Adds the small bookmark icon used by the Saved Evidence card. |
| `utils/styles.css` | Adds a scoped filter-container treatment consistent with the other screens. |

Existing cached loaders, navigation, theme, EDA, and preprocessing are reused.
The CSV loader caches by file identity, modification time, and size. Language
pattern calculations are cached by the selected texts. Saved evidence is kept
in per-session state rather than the shared data cache.

## Search and filters in plain English

Search checks the **original query and readable intent label** for the text you
typed, ignoring capital letters. A partial string such as `refun` can match
`refund`. Punctuation is literal: `?`, `[`, or `++` are not special search commands.
Search is a substring match, so word order matters. It does not infer synonyms
or meaning. Clear search removes only the search string; Reset Filters restores
search, categories, intents, query length, and the first page.

Multiple business categories and intents can be selected. Choices within one
filter are combined as alternatives; different filters must all match. Selecting
a category narrows the available intent choices and removes incompatible intent
selections. Query length uses the existing processed word count: Short is up to
five words, Medium is 6–20, and Long is more than 20.

Readable labels are for display. For example, Card Arrival still uses the original
`card_arrival` internally. Business categories come from the existing versioned
mapping in `services/intent_mapping.py`, already applied during preprocessing.
They are ProductIQ's proposed grouping, not additional original BANKING77 labels.

The first three KPI cards and analytical charts use the current filtered rows.
Saved Evidence counts all saved records in this session, regardless of filters.
An empty selection shows an explanation and reset guidance rather than invented
results.

## Browsing and analysis

Table View is the default. Read-only source columns accompany an editable Select
checkbox. Pagination supports 10, 25, or 50 examples. The Sort by control sorts
all matching rows before pagination; native table headers sort the current page.
Full original text and IDs are available through query detail. Card View provides
the same source text, category/intent badges, selection, and save/remove actions.
Selections use stable query IDs and survive pagination, filters, and view changes.
Selecting is a temporary working list; Save Selected Evidence adds it to the
separate saved collection. Inspect a query also allows direct saving and exploring
other examples with the same original intent.

Intent Analysis shows business-category coverage and Top 10, Top 20, or All
Intents. Shares divide by all currently filtered examples. Drill-down includes
example count, share, average word count, and up to five actual source examples.
A deterministic word-overlap method avoids near-identical normalized examples
and favors different vocabulary. It is a reading aid, not semantic clustering or
a representative customer sample. A narrow selection may supply fewer than five
sufficiently different examples.

Language Patterns counts meaningful lowercase word occurrences and adjacent
two-word phrases. Common filler words and numeric-only tokens are excluded;
negations such as `not`, `cannot`, and `can't` are retained. Phrases must be
adjacent in the tokenized source; removing a filler word does not invent a new
phrase across it. Counts are occurrences, so one query can contribute a word
more than once. Tokenization is a simple reading aid and does not understand
sarcasm or context. Original text remains unchanged.

Intent Comparison shows two different available labels, their groups, example
counts, average word counts, common phrases, and three diverse examples each.
Shared top words are a signal for human review, not proof that labels should be
merged. Secondary language/comparison controls are in expanders to keep the main
workspace compact.

Research Highlights are calculated observations about the selected examples.
Questions to Investigate are explicitly hypotheses, generated from transparent
keyword rules for delivery, refunds, charges, transfers/status, or access, with a
general fallback. They are not validated findings or AI-generated recommendations.

## Saved evidence and session state

Streamlit reruns the page's Python code after an interaction. **Session state is
its memory for this browser session**, allowing saved examples to survive those
reruns, filters, tab switches, and navigation to another application page.
It is not a permanent database. Reloading or losing the browser connection,
restarting the server, or ending the session can reset it. Download evidence as
CSV to keep a copy for later use; a later session does not automatically import it.

Each record retains the stable query ID, original query, original intent,
readable intent, mapped business category, source dataset, and optional PM note.
Saving an ID twice has no effect on its existing record or note. Saved Evidence
supports grouping by intent or category, individual removal, editable notes, and
CSV download. Commit a note by leaving its text field before downloading. Clearing
all saved evidence requires the explicit confirmation checkbox. Filters never
automatically delete saved evidence. An empty collection offers Return to Customer
Explorer.

The reusable structure lives in `st.session_state["productiq_evidence"]`:

```python
{"schema_version": 1, "items": {query_id: evidence_record}}
```

Product Opportunities now calls dataset-scoped
`evidence_store(st.session_state, dataset_id)` from `services.evidence` to link
these same records and notes. CSV downloads are generated in memory; no
customer data is written back to either dataset.

## Validation and practical limits

The full existing and new suite passes **72 tests**:

```sh
uv run python -m unittest discover -s tests -v
```

Coverage includes the actual dataset baseline and mapping, case-insensitive and
partial literal searches including punctuation, combined/cascading filters,
reset and no results, pagination/sorting, table/card switching, stable-ID editor
callbacks, bulk/individual saving, duplicate prevention, notes, removal, confirmed
clearing, CSV round-trips, navigation persistence, intent comparison calculations,
and Overview/Complaint Analytics regression checks. The Streamlit test harness
does not simulate a real data-editor checkbox click; its callback and bulk-save
behavior are tested separately.

Browser access was available after an initial automatic approval usage limit
reset. Its accessibility tree confirmed the page header, source, filters, count,
and KPI labels. It also exposed an older imported UI module in the long-running
preview; the server was restarted to load the current bookmark icon. Screenshot
capture returned a blank window, so the final visual layout, actual browser
checkbox interactions, laptop overflow, cross-browser behavior, and formal
accessibility remain unverified. Automated Streamlit tests render the current
files without exceptions. These limits should be checked in a normal browser.

## Run

```sh
uv run streamlit run app.py
```

Open the terminal's local URL and choose Customer Explorer. No API key is needed.
