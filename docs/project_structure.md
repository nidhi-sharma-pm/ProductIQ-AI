# Project foundation

ProductIQ AI follows a fully code-based approach throughout the course. There
is no n8n dependency or integration.

| Location | Purpose |
| --- | --- |
| `app.py` | Streamlit entry point, five workspace pages, Data Sources utility, and active-source selector. |
| `data/raw/` | Original customer datasets, stored locally. |
| `data/processed/` | Cleaned or transformed datasets, stored locally. |
| `demo_data/` | Hand-authored synthetic CSVs and origin/integrity manifest, safe for the public repository. |
| `scripts/prepare_public_copy.py` | Creates an allowlisted public copy without Git or deployment actions. |
| `pages/` | Overview, Complaint Analytics, Customer Explorer, Product Opportunities, PRD Studio, and Data Sources; older unregistered files are not exposed in navigation. |
| `services/` | EDA, preprocessing, sample loading, calculations, CSV ingestion/mapping/validation/capabilities, session datasets/evidence, and opportunity scoring/storage/PRD handoff. |
| `components/` | Reusable headers, cards, filters, import wizard, adaptive views, research workspace, placeholders, and Plotly figures. |
| `utils/` | Navigation registry, design tokens, and shared CSS. |
| `assets/` | Original local SVG brand mark/wordmark and local public US-state map geometry. |
| `prompts/` | Versioned PRD generation and challenger prompts. |
| `tests/` | Automated checks for application behavior. |
| `docs/` | Project guides and design decisions. |
| `.streamlit/config.toml` | Light-gray background, white cards, navy text, and teal accents. |

Empty folders contain `.gitkeep`, an empty placeholder that lets Git retain the
folder. Screens live in `pages/`. `st.navigation` explicitly registers these
pages and disables automatic folder navigation, avoiding duplicate menus.

## Preserved setup

`pyproject.toml`, `uv.lock`, `.python-version`, and `main.py` are preserved.
`main.py` remains the original terminal greeting; use `app.py` for the web app.
Prompt 10 adds the four requested OpenAI/schema/environment/Word packages through
UV; existing dependencies are preserved. `.env.example` contains empty placeholders.

## Local secrets and customer data

`.gitignore` excludes environment files, common credential filenames, private
keys, Streamlit secrets, and dataset contents under `data/`. Both raw and
processed datasets stay out of Git because processed data can still identify
customers. Keep real datasets under `data/` and never place API keys in Python
source files. `.env.example` may be committed only with placeholder values.

Ignore rules prevent new matching files from being tracked; they do not remove
previously committed data. They also cannot recognize credentials saved under
arbitrary filenames. The app reads processed datasets locally. PRD AI actions use
optional local credentials and send only reviewed context after confirmation.

## Six-week direction

1. Customer feedback analytics, product opportunities, and PRD generation.
2. A RAG knowledge assistant: answering questions using retrieved documents.
3. Multi-agent research and product decisions, implemented in Python.
4. AI evaluation and observability: checking quality and understanding execution.
5. Model optimization and fine-tuning.
6. Security and production deployment.

The Week 1 Overview, Complaint Analytics, and Customer Explorer are implemented.
Data Sources now imports custom CSVs in session memory and adapts these three
analytical pages to their mapped fields. See [the CSV import guide](data_sources.md).
Product Opportunities now provides discovery, an editable backlog, prioritization,
and explicit JSON export/import. PRD Studio now supports manual/optional AI drafts,
editing, versions, review, library restoration, and Word/Markdown export. See
[PRD Studio](prd_studio.md), [the QA report](qa_report.md), [the opportunity guide](product_opportunities.md),
[the dashboard guide](dashboard_ui.md), [Complaint Analytics](complaint_analytics.md),
and [Customer Explorer](customer_explorer.md) for details. Customer Explorer's
stable-ID evidence collection is reused without mixing source datasets.

Deployment defaults use synthetic datasets and disable paid AI independently of
key presence. The original local datasets require an explicit owner mode. See
[deployment preparation](deployment.md) and [readiness results](deployment_readiness.md).
