# ProductIQ AI

Turn customer feedback into evidence-backed product decisions.

The default public demo runs entirely on bundled synthetic data: **96 fictional
complaint records and 24 fictional queries**. No private CSV or API key is needed.
Paid AI calls are disabled by default, even when a key is configured. See
[deployment preparation and exact publishing steps](docs/deployment.md).

ProductIQ AI is a fully code-based product management intelligence application,
built over a six-week Agentic AI course. The current version has a professional
Week 1 Overview and Complaint Analytics with filtered CFPB metrics, issue trends,
company comparisons, geography, and CSV exports. Customer Explorer provides
BANKING77 query search, intent analysis, and a session evidence collection.
Data Sources adds session-only CSV uploads through Upload → Map Columns → Validate
→ Activate, with a shared source selector and dashboards that adapt to available
fields. The five workspace pages plus this utility make six registered pages.
Product Opportunities now supports evidence-backed discovery, an editable backlog,
PM scoring, an impact/effort matrix, and JSON export/import. Approved opportunities
pass their source evidence to PRD Studio for manual or optional OpenAI generation,
section editing, version history, six-perspective review, and Word/Markdown/JSON
exports. Datasets, evidence, and PRD libraries stay separate. AI calls require
explicit request preview and consent; manual mode needs no API key.

## Run locally

From the project directory, run:

```sh
uv run streamlit run app.py
```

Open the local URL printed in the terminal (usually http://localhost:8501).
Stop the application with Ctrl+C. UV uses the project's virtual environment.

The existing environment already contains the required packages. On a fresh
checkout, run `uv sync --locked` to recreate it from `uv.lock`.

## Run checks

```sh
uv run python -m unittest discover -s tests -v
```

See [the project guide](docs/project_structure.md) for folder purposes and data
handling. No API key is needed for local analytics or the manual PRD workflow.

See [the dashboard guide](docs/dashboard_ui.md) for the UI architecture, metric
definitions, caching, refresh behavior, and validation details. Place the existing
processed CFPB and BANKING77 files in `data/processed/`; missing files display an
actionable empty state. The app reads these files without changing them.

See [Complaint Analytics](docs/complaint_analytics.md) and
[Customer Explorer](docs/customer_explorer.md) for feature behavior, calculation
definitions, evidence storage, and validation limits. BANKING77 frequencies
describe labelled training examples, not real-world market demand.

See [Data Sources and CSV import](docs/data_sources.md) for supported formats,
mapping rules, validation, adaptive features, session storage, privacy, and limits.
The default upload limit is 20 MB, adjustable to 100 MB. Uploads are not permanently
saved; download evidence to retain it beyond the current session.

See [Product Opportunities and prioritization](docs/product_opportunities.md) for
the workflow, scoring rules, provenance, exports/restoration, and PRD handoff.
Opportunity records remain session-only until exported.

See [PRD Studio and API setup](docs/prd_studio.md) for optional credentials,
privacy controls, the 22-section schema, completeness rules, and draft restoration.
See [the Week 1 QA report](docs/qa_report.md) for all **124 passing tests**, actual
performance measurements, fixes, and the browser/live-API checks still unverified.

Deployment preparation adds nine portable tests. With the original local fixtures,
the current complete suite passes **133 tests**. A public clone runs the nine demo
deployment tests and explicitly skips eleven legacy modules that require excluded
private datasets. See [deployment readiness results](docs/deployment_readiness.md).

Owners can use `PRODUCTIQ_DATA_MODE=local` privately to restore the original research
datasets. Public deployments should keep `PRODUCTIQ_DATA_MODE=demo` and
`PRODUCTIQ_ENABLE_PAID_AI=false`. There is no visitor control to enable paid calls.
