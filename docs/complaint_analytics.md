# Complaint Analytics — Prompt 7

Prompt 8A adds Data Sources and a shared source selector. This guide describes
the preserved CFPB experience; other explicitly selected sources use adaptive
views. See [the CSV import guide](data_sources.md) for current behavior and the
import validation. See [Product Opportunities](product_opportunities.md) for the
current complete 124-test result and PRD input review.

The existing navigation page now provides CFPB-only investigation, using the same
loader, design tokens, cards, chart foundations, and five-page navigation as
Overview. Overview calculations and rendering were not redesigned.

## Structure

- `services/complaint_analytics.py`: filters, KPI definitions, growth, company
  normalization, geographic accounting, search, CSV serialization, and findings.
- `components/analytics_filters.py`: cascading controls with page-specific keys.
- `components/complaint_panels.py`: Issue Analysis, Company Comparison, Response &
  Geography, active-tab findings, and the record browser.
- `components/complaint_charts.py`: readable ranked bars, issue lines, grouped
  company bars, concentration heatmap, and a local state map.
- `pages/complaint_analytics.py`: loads once and passes one filtered selection to
  every calculation and display.
- `tests/test_complaint_analytics.py`: independent baselines, edge cases, and UI
  checks. The existing navigation test was updated because this page is no longer
  a placeholder. Overview, EDA, and preprocessing tests remain active.

## Filters and definitions

Company supports multiple choices; empty selection means all companies. Date
endpoints are inclusive UTC days. Issue choices narrow by companies/date;
sub-issue choices then narrow by the parent issue. State, response, and timely
choices narrow sequentially. An unavailable downstream value is cleared before
its widget is rendered. Missing labels have explicit choices. Reset clears all
global filter keys and record search. Tab/chart display controls remain separate.

Total Complaints counts selected rows. Top Issue Share divides the leading issue
count by all selected rows. Complaints In Progress counts recorded in_progress
statuses and reports its selected-row share. Late Response Rate is No / (Yes +
No); unknown flags are excluded, and an absent denominator displays an em dash.
Unfiltered validation: 21,694 records, 2 companies, 16 issues, 53 non-missing
sub-issues, 21,650 timely, 44 late, 1,404 in progress, and 7,246 leading-issue
complaints (33.40%). These are validation observations, never display constants.

Tabs use supported, stateful Streamlit APIs. Controls stay mounted so changing
tabs does not discard filter or drill-down selections. Key Findings follows the
active tab and clearly separates calculated observations from a PM research
question. No model generates results or explanations.

## Monthly comparison

Growth compares the latest two eligible calendar months within the selected date
span. Source-boundary flags, unknown coverage, and months cut short by date
filters are excluded. Exact period names are displayed, including if a coverage
gap separates the eligible months. All comparisons use the same global filters.

Absolute change = current minus previous. Percentage change = absolute change /
previous times 100. Only issues with at least 20 previous-period records enter
the percentage ranking. Zero baselines show New / insufficient baseline;
baselines of 1–19 also remain unranked. No infinity or invented growth is shown.
Negative values are decreases, not growing issues. In the unfiltered snapshot,
the eligible comparison is October to November 2026; Trouble using your card
changes from 109 to 124 (+15, +13.76%). This is not proof of product deterioration.

Issue-trend percentages use every selected complaint in that month as their
denominator, not just the displayed issue lines. Company issue percentages use
all selected complaints for that company, not only the top eight issues shown.
Heatmap columns sum to 100% when all issue buckets are included. Timely rates use
recognized Yes/No flags; in-progress and monetary-relief rates use all complaints
for each company. Customer-population sizes are unavailable, so no company
service-quality ranking is justified.

## Geography and exports

`assets/us_states.geojson` is a public 50-state boundary asset obtained from
[Folium's examples](https://github.com/python-visualization/folium/blob/main/examples/data/us-states.json).
See [upstream licensing](https://github.com/python-visualization/folium/blob/main/LICENSE.txt).
The Plotly MapLibre figure uses a white background, local geometry, and no remote
tiles, API token, or customer-data requests. Pan/zoom reaches Alaska and Hawaii.
The asset omits DC, territories, and military-address codes; those values are
reported separately rather than guessed. Geographic shares divide by all
selected records. Unfiltered accounting: 21,331 mapped, 209 not mapped, and 154
missing = 21,694. Raw state volumes are not dissatisfaction rates.

The header download exports every processed field for the global filtered
selection. The record expander searches literal text across nine available fields
and allows column selection and native sorting. Its separate download exports
the search-matching records, again with the full processed schema. Table search
does not change charts; that scope is stated beside the result count. CSV bytes
are generated in memory; no source or processed file is written. No complaint
narratives exist in this export and none are synthesized.

## Checks and limitations

Automated tests cover EDA baselines, individual/combined/missing-value filters,
cascading resets, tab persistence, growth thresholds and zero baselines, partial
months, company normalization, geography totals, literal record search, CSV
round-trips, and existing application behavior. Run the full suite with:

```sh
uv run python -m unittest discover -s tests -v
```

The full application suite now passes 72 tests, including the subsequent Customer
Explorer checks. The initial browser-review request hit an automatic approval
usage limit; access resumed after its reset. The browser accessibility tree
confirmed the rendered Complaint Analytics metrics, tabs, issue chart labels,
and growth results. Screenshot capture returned a blank window. Final visual
layout, rendered-map, cross-browser, small-device, and formal accessibility checks
remain unverified.

Launch with `uv run streamlit run app.py`. No AI integration, RAG, agents, PRD
generation, or future-week feature is implemented here.
