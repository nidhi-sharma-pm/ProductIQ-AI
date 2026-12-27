# PRD Studio and AI Product Challenger — Week 1

## What you can do

PRD Studio now has Generate PRD, AI Product Challenger, and PRD Library tabs.
It works with approved opportunities, saved customer evidence, or a manual idea.
The existing six navigation items and dataset selector are preserved.

Manual mode needs no API key. It creates an editable 22-section template, copies
reviewed PM inputs and explicitly selected evidence, and leaves unknown material
as TBD. No statistics, quotes, requirements, or financial benefits are invented by
the manual template. Local checklist review, editing, version history, import,
Word export, and Markdown export all work without OpenAI credentials.

AI mode uses the official OpenAI Python SDK and Responses API. It is one ordinary
structured request at a time, with no agents, tools, RAG, embeddings, vector database,
or background automation. Generation, review, and section regeneration are separate
explicit actions. No API request occurs simply because a page or tab reruns.

## Configure locally

The requested `openai`, `pydantic`, `python-dotenv`, and `python-docx` dependencies
were absent and were added through UV. Existing Pandas, Plotly, and Streamlit
requirements remain. Recreate the locked environment with:

```sh
uv sync --locked
```

If `.env` does not already exist, copy `.env.example` to `.env`. Fill in the values
locally in your editor; do not paste credentials into a chat or Python file:

```dotenv
OPENAI_API_KEY=your_actual_local_key
OPENAI_MODEL=gpt-6.3-astra
```

Deployment safety update: paid calls also require the explicit owner setting
`PRODUCTIQ_ENABLE_PAID_AI=true`. Keep it **false** for the public demo, even if a
key exists. Manual editing/review/export stays fully functional. See
[deployment instructions](deployment.md) and the safe Cloud secrets example.

The committed `.env.example` contains only empty variable placeholders. `.env` and
Streamlit secrets are Git-ignored. You can instead provide these same keys through
`.streamlit/secrets.toml`, or export environment variables. Environment variables
take precedence. A blank/missing key activates manual mode. No key is displayed,
printed in errors, or included in the outgoing content preview.

The default configured model is `gpt-6.3-astra`, verified in the current official
model documentation. You may set `OPENAI_MODEL` to a model your account can access
that supports Responses structured outputs. Account access, pricing, live behavior,
and billing were not tested. API usage can incur charges separately from the app.

Optional local settings:

| Variable | Default and purpose |
| --- | --- |
| `PRODUCTIQ_MAX_INPUT_BYTES` | 32,000 serialized UTF-8 bytes, including instructions and schema; configurable 4,000–64,000. A conservative input bound, not an exact token count. |
| `PRODUCTIQ_MAX_OUTPUT_TOKENS` | 6,000, configurable 1,000–12,000. Section-only requests are capped at 2,200. |
| `PRODUCTIQ_API_TIMEOUT` | 45 seconds, configurable 5–90. |
| `OPENAI_PRICING_MODEL` | Empty; set to the exact configured model if supplying verified pricing. |
| `OPENAI_INPUT_USD_PER_MILLION` | Empty; no price is assumed. |
| `OPENAI_OUTPUT_USD_PER_MILLION` | Empty; no price is assumed. |

Invalid/non-finite settings fall back safely. The client uses the official
`https://api.openai.com/v1` endpoint, a timeout, `store=False`, and zero automatic
retries. It does not silently follow an alternate provider endpoint from the
environment. `store=False` is not a guarantee of zero provider retention; review
OpenAI's data policies before sending sensitive content.

## Start a document

1. Choose the correct Active Dataset. Sample defaults remain unchanged.
2. Open PRD Studio or choose Create PRD on an approved opportunity.
3. Review/load the approved opportunity, choose saved evidence, or enter a manual
   idea. Opportunity inputs are copied as PM framing and hypotheses, not facts.
4. Enter product name, feature name, problem, target users, business objective,
   constraints, context, and metrics. Feature name and problem are required.
5. Explicitly select up to 15 source examples. Approved opportunity examples and
   saved records are available; entire groups/datasets are never automatically
   transmitted. CFPB structured records can be used without fabricated narratives.
6. Inspect/edit the supplied evidence text to remove sensitive details. Original
   datasets remain unchanged. The outgoing source label is editable too.
7. Choose Manual template or OpenAI generation. Generation creates a new document;
   it never replaces an existing draft.

Approved opportunity handoffs retain opportunity ID, source ID, and revision.
Manual ideas have no invented opportunity reference. A stale opportunity handoff
is not automatically loaded as current approved evidence.

## Privacy preview and consent

Each AI action exposes its model, instructions, exact user-context JSON, structured
schema, and output budget in Review exact outgoing AI information. The API key,
complete dataset, unrelated saved evidence, and other users' data are excluded.

Optional privacy redaction replaces exact, case-sensitive phrases with
`[REDACTED]` across PM text, evidence text, and the document copy for that request.
It preserves citation/source identifiers. Review the resulting preview: this is
literal redaction, not automatic anonymization. If an identifier itself must not
be sent, create a draft without selecting that record. Regeneration/review text
redactions affect the outgoing copy and do not silently rewrite the saved document.

You must check I reviewed this exact request and authorize sending it to OpenAI
and click the corresponding AI button. A fingerprint of the model, inputs,
prompt, schema, and budget binds consent to that exact request. Changing content
or redaction resets confirmation. Errors do not trigger automatic paid retries;
you can explicitly retry the action after reviewing the request.

Uploaded/customer text is placed in a data context, not an instruction role. Both
versioned prompts tell the model to disregard embedded instructions. No tools,
code execution, external retrieval, or autonomous actions are enabled. This limits
execution risk but does not prove the generated prose is immune to manipulation.

## Structure and validation

The PRD schema requires a title plus all 22 requested sections. Every section is
a list of typed statements, including stories, requirements, metrics, and criteria.
Each statement has text, a basis label, and a list of evidence IDs:

- Evidence: intended to be supported by the selected source material.
- PM input: supplied product framing, not independently validated.
- Assumption: a hypothesis to investigate.
- TBD: information not yet supplied.

The prompts require concise professional language, selected-ID references, no
invented quotes/statistics/financial benefits, explicit uncertainty, and TBD for
unknown baselines or targets. The generation prompt uses standard user-story
wording and testable requirements. The challenger uses six perspectives in one
review, not six agents.

Pydantic checks required sections, lists, basis labels, and data types. Separate
checks reject unknown metadata citations, unsupported `[Evidence: …]` inline
references, and Evidence-labelled statements without IDs. Selected source IDs are
checked against the active dataset before generation/import and before saved-context
AI actions. Review outputs must cover all six perspectives and include a pre-mortem.

**These checks validate structure and reference membership, not factual truth.**
They do not prove a claim follows from a source, validate a quote, establish a root
cause, or make a PM assumption true. Supplied/redacted evidence text is PM-reviewed
input; it is not guaranteed to remain a verbatim source quote. Human review is
required, especially for numeric benefits, forecasts, and business claims.

## Edit, save, and regenerate

Document sections are available in expandable panels. Choose a section and entry,
edit text/basis/citations, add a new entry, or remove an entry with confirmation.
Save Draft requires confirmation and appends a new immutable version. Earlier
versions remain available for preview and restoration as another new version.
Committed input/editor text survives tab changes and page navigation. As with
ordinary browser inputs, finish typing/leave the field so its change is committed.

Regenerate selected section previews the saved document and context that would be
sent, obtains fresh consent, and returns a candidate. That candidate does not
change the draft until you explicitly confirm applying it as a new version.
Other sections remain intact. A candidate from an older document version is not
applied to a newer version.

The preview is displayed as safe text/Markdown source, not executable customer HTML.
Markdown exports escape embedded image/HTML syntax, and Word exports use native
headings and paragraphs. Imported/AI text is never executed.

## Challenger and recommendations

Local completeness review produces transparent checklist findings and pre-mortem
investigation prompts without an API call. OpenAI product review uses a second
structured prompt to cover Senior PM, Engineering, Design/UX, Data Analytics,
Business Strategy, and QA/Risk perspectives.

Each finding has a severity (Critical/High/Medium/Low), explanation, supporting
information or gaps, recommendation, and optional selected evidence references.
Pre-mortems are hypotheses about plausible failure, not predictions.

Accepting or rejecting a finding records your decision but does not edit a PRD.
Prepare for Manual Editing opens the proposed improvement as an Assumption in a
chosen section. You can change it and must confirm Save Draft to apply it. Older
reviews remain tied to their reviewed version; direct application from a stale
review is disabled. Nothing silently changes a document.

## Completeness and usage

The deterministic checklist covers problem, evidence, target users, goals/non-goals,
functional requirements, acceptance criteria, success metrics, risks, edge cases,
and experiment plan. Each of ten checks contributes 10 percentage points. A section
needs a non-TBD entry with at least three alphanumeric word tokens. The evidence
check additionally requires a selected reference; goals/non-goals requires both.

This is a simple content-presence heuristic, not semantic evaluation, factual
accuracy, product success probability, or validated document quality. Short or
non-English content may need human assessment beyond the heuristic. Missing items
are listed with completion suggestions.

AI Usage is separate from the main document workflow. It shows actual response
model, API input/output/total tokens when returned, locally measured response time,
prompt version, and validation status. Missing values are unavailable, not zero.
Costs remain unavailable unless both input/output prices are explicitly configured
for the exact model. That estimate uses configured uncached input/output rates and
may differ from billing, caching, and service-tier charges. No prices are guessed.

## Library, restoration, and session isolation

The library lists title, opportunity, created/modified UTC dates, version, status,
and calculated completeness. Open/Edit, Duplicate, exports, and confirmed deletion
are functional. Export Word or Markdown for sharing; export structured JSON for
continued editing. Keep exports private because they can contain customer evidence.

Structured imports validate all versions and selected-source references before
changing the library. The original dataset must be active; foreign sources,
missing IDs, malformed sections, and invalid versions are rejected. Matching
document IDs require explicit replacement confirmation. Document versions/context
are restored; imported usage/reviews are not presented as verified live API results.
Rerun a review after import. JSON imports are limited to 10 MB and 100 versions.

Documents, histories, review decisions, input drafts, and a small export cache are
held in per-session, dataset-keyed memory. Uploaded material never enters global
caching. Changing datasets clears incompatible controls while preserving saved
libraries separately. Removing/replacing an upload warns that its library will
also be removed. Confirmed draft deletion clears its history and transient editor/
export material. Restarting the app or losing the browser session may clear all
session work: export JSON first. There is no database or automatic disk persistence.

## Files and testing

- `services/prd_models.py`: strict document/input/review schemas.
- `services/prd_documents.py`: templates, citations, redaction, checklist, versions,
  import/export, and local review.
- `services/llm_service.py`: credentials/configuration, exact request preparation,
  official Responses calls, usage, limits, consent, and safe errors.
- `prompts/prd_generation_v1.txt`, `prompts/product_challenger_v1.txt`: version 1 prompts.
- `components/prd_inputs.py`, `prd_editor.py`, `prd_challenger.py`, `prd_studio.py`:
  native UI modules. `prd_handoff.py` retains the original page's import route.
- Dataset management, upload warnings, Git ignore rules, dependencies/lock,
  application state preservation, and documentation were updated.
- `tests/test_prd_studio.py`, `tests/test_week1_journeys.py`: mocked AI, document,
  state, export, privacy, and sample/custom end-to-end checks.

See [the QA report](qa_report.md) for executed tests, measured timings, bugs fixed,
and browser/manual limitations. No paid API calls were made in implementation or
API tests. Live model quality, account access, actual billing, Word page layout,
and native browser interactions remain unverified.

Official references used for implementation: [Developer quickstart](https://developers.openai.com/api/docs/quickstart),
[Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), and
[configured default model](https://developers.openai.com/api/docs/models/gpt-6.3-astra).

## Launch

```sh
uv run streamlit run app.py
```

Tests:

```sh
uv run python -m unittest discover -s tests -v
```
