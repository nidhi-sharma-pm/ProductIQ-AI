# ProductIQ AI — Week 1 QA Report

Audit date: 26 December 2026. Scope: Prompts 10 and 11, plus regression checks for
the existing Week 1 application. No RAG, autonomous agents, vector databases,
fine-tuning, or advanced evaluation infrastructure was added.

## Result

**124 automated tests passed; 0 failed.** The final complete run took **56.683
seconds** locally. This includes the existing 103 checks, 19 PRD/AI/privacy tests,
and two end-to-end user journeys. All AI responses in tests were mocked. No paid
API call was executed. Syntax parsing passed for all 61 application/test Python
files. UV's locked offline sync succeeded, checking 48 installed packages.

The application was launched on `127.0.0.1:8502`. Browser attachment failed with
the tool's network-policy/desktop-update requirement. Therefore no final browser
screenshots, laptop viewport audit, or live model-quality result is claimed.

## Test cases

Each Pass below describes an executed automated/service check, not an unperformed
browser test. Tests live in `tests/`; these IDs summarize related checks.

| ID | Feature | Expected behavior | Actual behavior | Result |
| --- | --- | --- | --- | --- |
| QA-01 | Launch/navigation | Six registered destinations render without exceptions. | AppTest routes Overview, Complaint Analytics, Customer Explorer, Product Opportunities, PRD Studio, and Data Sources successfully. Local server startup also logged. | Pass |
| QA-02 | CFPB baseline | Loaded totals match EDA; production values remain calculated. | 21,694 rows, 2 companies, 16 issues; complaint IDs unique. | Pass |
| QA-03 | Timely response | Recognized Yes/No denominator; missing is not late. | 21,650 Yes and 44 No; rate 99.80% rounded. Missing/unknown synthetic flags handled separately. | Pass |
| QA-04 | Percentages | Issue, company, monthly, and geographic denominators reconcile. | Existing distribution/share reconciliation tests pass, including within-company percentages. | Pass |
| QA-05 | Monthly trends | Inclusive UTC dates, zero months, incomplete boundaries, cautious comparisons. | Existing boundary/partial-month/growth-baseline tests pass; incomplete months are not ranked as complete. | Pass |
| QA-06 | BANKING77 baseline | Match EDA and preserve training-data terminology. | 10,003 examples, 77 intents, 9 mapped groups, zero missing text/intents. | Pass |
| QA-07 | Complaint controls | Combined/cascading filters, reset, tabs, and record search function. | Existing AppTest and calculation tests pass, including no results and literal punctuation. | Pass |
| QA-08 | Customer queries | Search, sort/pagination, table/cards, detail, and source isolation work. | Existing explorer suite passes. No CFPB/BANKING77 merge occurs. | Pass |
| QA-09 | Saved evidence | Stable IDs, duplicate prevention, notes, removal, navigation persistence. | Existing and journey tests save original examples and reuse them in opportunities. | Pass |
| QA-10 | Opportunities | Create, edit, confirm deletion, filter/sort, retain source evidence. | Existing opportunity suite passes; overlapping groups count each source row once. | Pass |
| QA-11 | Prioritization | Validate 1–5 inputs; score `(impact × confidence) / effort`. | Bounds, zero effort rejection, unscored drafts, score 6 for 4×3/2, and KPI threshold checks pass. | Pass |
| QA-12 | Approval/handoff | Evidence review required; IDs and dataset provenance retained. | Approved opportunity navigation to PRD Studio and source payload checks pass. | Pass |
| QA-13 | Sample journey | Dashboard → complaint filter → query → save → opportunity → score/approve → PRD → review/export. | Real sample UI journey completes with saved evidence and a manual PRD; no live API client allowed. | Pass |
| QA-14 | Custom journey | Upload/map/validate/activate → explore/save → opportunity/PRD/review/export. | Synthetic CSV journey completes, then removal purges its evidence, opportunities, PRDs, and export cache. | Pass |
| QA-15 | CSV edge cases | Empty/malformed files, missing/duplicate headers, delimiters, encodings, multiline text handled. | Existing ingestion tests reject invalid files and preserve supported text/cells/rows. | Pass |
| QA-16 | Mapping | Conservative aliases, manual corrections, ambiguous fields, no conflicting mappings. | Alias/fuzzy/manual/collision tests pass; generic label/score/type are not silently interpreted. | Pass |
| QA-17 | Data quality | Missing values, duplicates, invalid/ambiguous dates, rating scales preserved/flagged. | Existing validation tests pass; no silent row deletion or 1–5 rating assumption. | Pass |
| QA-18 | Adaptive dashboards | Only supported capabilities are displayed. | Feedback-only/category-only/rich uploaded datasets render appropriately; missing features are explained. | Pass |
| QA-19 | Missing API key | Complete manual document workflow stays available. | Template, editor, version history, local review, library, import, Word, and Markdown work without credentials. | Pass |
| QA-20 | PRD schema | All 22 sections and typed statement/story/requirement lists required. | Missing sections, invalid list types, and invalid basis/types rejected. | Pass |
| QA-21 | Evidence citations | All structured/canonical inline references belong to selected source IDs. | Unknown IDs and uncited Evidence-labelled statements rejected; dataset/source ID checks pass. | Pass |
| QA-22 | Exact consent | No call before confirmation; changed context resets it. | UI consent-reset test passes; stale fingerprints rejected before client calls. | Pass |
| QA-23 | Redaction/untrusted data | Only reviewed text sent; IDs retained; no execution of feedback instructions. | Literal cross-context redaction and preview checks pass; prompts mark all supplied text untrusted and expose no tools. This is not a factual/prompt-injection immunity guarantee. | Pass (bounded checks) |
| QA-24 | Generation | Explicit, structured Responses request; no automatic rerun requests. | Mocked UI generation creates one document; another rerun makes no extra API call. | Pass (mocked) |
| QA-25 | Section regeneration | Candidate does not replace content without approval. | Mocked candidate preserves current content until confirmation, then appends a version. | Pass (mocked) |
| QA-26 | AI Challenger | Six perspectives, severity/findings, pre-mortem, consent, no automatic editing. | Mocked structured service/UI review and local six-perspective review pass; document unchanged. | Pass (mocked/local) |
| QA-27 | Human recommendations | Accept/reject are decisions; manual application requires saving. | Decision leaves content intact; preparing a recommendation opens an Assumption for explicit confirmed version save. | Pass |
| QA-28 | Editing/history | Confirmed saves append versions and preserve previous content. | Version/duplicate/restore/import checks pass; committed inputs survive tab/page navigation. | Pass |
| QA-29 | Completeness | Ten transparent content checks, excluding blank/TBD; no accuracy claim. | Known fixtures produce expected 20%/30%; absent evidence and missing non-goals stay incomplete. | Pass |
| QA-30 | Library/import | List/open/duplicate/export/confirmed delete; validate source before atomic restoration. | Valid draft round-trip and malformed/foreign/missing-ID/conflict rejection pass. | Pass |
| QA-31 | Word/Markdown | Generate 22 sections, preserve references, handle export failure safely. | DOCX ZIP/XML contains headings and IDs; Markdown structure and escaped embedded image syntax checked; failures friendly. | Pass (structure; appearance unverified) |
| QA-32 | API failure modes | Missing/invalid credentials, limits, timeout, refusal, malformed output are friendly. | Mocked failures produce safe messages, keep drafts intact, and do not retry automatically. | Pass (mocked) |
| QA-33 | Usage/cost | Actual returned usage or unavailable; prices never guessed. | Mocked known usage reconciles; missing usage stays unavailable; explicit matching-model prices alone enable estimates. | Pass (mocked) |
| QA-34 | Privacy/isolation | Session/source separation, ignored private files, no global upload cache. | Source/session tests, export-cache scoping, Git ignore checks, and upload-removal cleanup pass. | Pass |
| QA-35 | Fresh session/restart | No accidental permanent storage; restoration needs explicit exported JSON. | New state/AppTest instances start with empty stores and JSON restoration works. Server restarted. Native browser reconnection behavior still needs manual verification. | Pass (simulation/server); browser unverified |
| QA-36 | Dependencies/configuration | Requested packages installed, lock reproducible, invalid limits safe. | UV locked offline sync passes; bounds/fallbacks, official endpoint, closed client, and zero automatic retry settings checked. | Pass |
| QA-37 | Source integrity | Raw and processed data remain unchanged and untracked. | All four SHA-256 fingerprints match prior values; `git ls-files data` is empty and ignore checks pass. | Pass |
| QA-38 | Contrast tokens | Normal white-on-primary token contrast at least 4.5:1. | Static calculation improved from 3.74:1 to 5.47:1 using darker teal; caption/background is 4.55:1. Not a rendered accessibility certification. | Pass (static) |
| QA-39 | Live OpenAI/account | Validate real account/model access, billing, latency, output quality. | Not executed; tests deliberately mock responses and forbid paid requests. | Unverified |
| QA-40 | Browser/Word visual UX | Inspect every page at laptop sizes, keyboard use, charts, and Word pages. | Browser tool could not attach; no raster/desktop Word review performed. | Unverified |

## Bugs identified and changes implemented

B-01/B-02 were observed automated-test failures and are now fixed. B-05/B-09
were static code/style findings. The other entries include preventive hardening
and regression protections verified by the stated tests, rather than claims of
observed live API or browser failures.

| Bug ID | Finding | Fix and verification |
| --- | --- | --- |
| B-01 | Generic PRD state preservation tried to reassign read-only button state, breaking a rerun. | Restrict preservation to editable controls; UI creation/edit tests now pass. |
| B-02 | Committed PRD input could disappear across page navigation in the multipage test runner. | Keep input/editor drafts in dataset-scoped session stores as well as native widget state; navigation test passes. |
| B-03 | Candidate/recommendation application could have overwritten a document implicitly. | Stage candidates and manual recommendations; explicit confirmation appends immutable versions. Tests assert unchanged originals before approval. |
| B-04 | Existing-context AI review/regeneration offered no convenient final redaction step. | Add literal phrase redaction across the outgoing copy, with exact preview and fingerprint reset. Original data stays unchanged. |
| B-05 | Rendering untrusted Markdown as document preview could load embedded remote images. | Use safe text/Markdown-source preview and escape embedded image/HTML syntax in exports; regression fixture passes. |
| B-06 | Uploaded-source removal needed to include the newly added PRD library and transient export data. | Purge those dataset namespaces and update confirmation warnings; custom journey verifies removal. |
| B-07 | Evidence catalog repeatedly scanned the complete frame for already-grouped examples. | Build examples directly from their group rows, preserving results; source and evidence tests pass. |
| B-08 | Word documents were prepared repeatedly for editor/library on reruns. | Small content-keyed session-local export cache, with current structured JSON generated separately; test verifies one Word build across unchanged reruns. |
| B-09 | White-on-light-teal primary token contrast was below 4.5:1. | Darken the primary token to `#0F766E`; chart palette/identity otherwise preserved. Static ratio is 5.47:1. |
| B-10 | Deleted draft content could survive in editor/candidate/export transient state. | Clear associated editor backups, pending candidates, and export-cache material on confirmed deletion; library cleanup test passes. |
| B-11 | Imported/arbitrary references and API errors could produce unreliable or revealing output. | Strict schemas, separate source/citation checks, atomic import, static friendly API messages, no raw response logging, and configuration-only pricing. Tests cover rejection paths. |

No original datasets or EDA/preprocessing logic were changed. Existing working
pages were not redesigned. The dependency additions are exactly the four requested
packages plus their necessary transitive dependencies. The project description
was updated from its placeholder for portfolio presentation.

## Actual measured performance

These are local Python service measurements, not browser interaction latency.
Source input: the supplied 21,694-row CFPB processed dataset.

| Measurement | Observed value | Method |
| --- | --- | --- |
| Cold schema-aware CFPB loading | 262.7 ms | One load after clearing the sample cache. |
| Warm CFPB loading | 3.0 ms median | Five cached loads; callers still receive independent copies. |
| Evidence grouping before refinement | 278.3 ms median | Three calls using the original repeated lookup path. |
| Evidence grouping after refinement | 126.3 ms median | Three calls using examples directly from group rows; about 55% lower median time. |
| Complete automated suite | 56.683 seconds | 124 tests, API responses mocked. |
| Word export reuse | One build for unchanged version | Instrumented AppTest checks editor plus library and another unchanged rerun. |

Uploads/drafts remain session-specific; no global cache was introduced for private
customer data. AI actions remain synchronous, bounded, explicit, and without
automatic retry. No real model latency or API cost was measured.

## Accuracy against EDA and source integrity

CFPB checks match the existing EDA: 21,694 records, two companies, sixteen issue
labels, unique complaint IDs, and 21,650 timely versus 44 late flags. Existing
monthly-boundary, parent/sub-issue, selected-month denominator, company-normalized
share, geography accounting, and growth-baseline tests remain passing.

BANKING77 checks match its EDA: 10,003 examples, 77 intents, nine ProductIQ business
groups, and no missing text/intent. Frequencies are training coverage, not demand.
Evidence counts use the union of original source IDs, and priority inputs remain
manual PM estimates. Completeness is section presence, not correctness.

Verified unchanged fingerprints:

| File | SHA-256 |
| --- | --- |
| `data/raw/customer_complaints.csv` | `e204aa5f2967f547b7a3e80ef468b59b55f9baf731f12fef29cea132baf4686c` |
| `data/raw/train.csv` | `b06e26ac675513959a63135f11b94ea7786ed02da65db93a5650d8838cbc664b` |
| `data/processed/cfpb_cleaned.csv` | `65cd3e5980e52c0a00895cbf3f9f4d82529a19244328d50ed2b131c6f12a96e5` |
| `data/processed/banking77_cleaned.csv` | `96a6df6befc61406d477130862e8df3e8feaf13bce09243b44e8fe551b73c9df` |

## Remaining limitations and risks

- Live OpenAI credentials, account access, model behavior, provider retention,
  actual usage/cost, rate limits, and network latency were not exercised.
- Schema/reference checks do not establish factual accuracy, valid quotes, causal
  explanations, financial benefits, or immunity to prompt injection. Human review
  is required before sharing or implementing a generated document.
- Completeness uses a simple three-alphanumeric-token presence rule and TBD
  exclusion; short/non-English content can need manual interpretation.
- Literal redaction is not automatic de-identification. Identifiers remain exact
  for citations; create a draft without a record if its identifier must be omitted.
- Session state is temporary. Restart/connection loss may clear it. Export JSON
  before a demo; there is no durable database or authentication system in Week 1.
- Structured import restores document versions/context, but does not authenticate
  historical API usage or reviews as live results; rerun review after importing.
- One uploaded dataset per session, in-memory CSV limits, confirmed US-state maps,
  literal search, and all previously documented source limitations remain.
- No visual claim is made about laptop overflow, focus behavior, contrast of every
  rendered component, chart hover details, mobile layouts, or Word pagination.

## Manual testing checklist

Run these checks before a public portfolio demonstration. None is marked complete
by the automated results above.

- [ ] At **1366×768** and **1440×900**, inspect all six pages: headings, card
      alignment, navigation, charts, controls, empty states, and scroll density.
- [ ] Collapse/expand the sidebar; switch datasets on every analytical page;
      inspect long category/intent/document titles and no-result states.
- [ ] Use keyboard-only navigation, visible focus, native tab switching, screen
      reader labels, and tooltip access. Check actual rendered contrast.
- [ ] Try native file picking/drag-and-drop with the synthetic template; complete
      upload/map/validate/activate and confirm removal warnings.
- [ ] Inspect table checkboxes/card selection across pages and source switches;
      verify corresponding evidence remains isolated.
- [ ] Edit long PRD sections, switch tabs/pages after committing text, save and
      restore versions, duplicate/delete drafts, and import an exported JSON.
- [ ] Open exported Word files in Word/LibreOffice and inspect every page for
      overflow, headings, bullets, Unicode, margins, and missing glyphs. Check the
      Markdown export in the intended viewer.
- [ ] With a locally configured key and **explicit consent**, send only synthetic
      data in a small live generation/review/section request. Check account/model
      access, actual usage, semantic accuracy, evidence faithfulness, and latency.
- [ ] Restart the server after exporting, reconnect in a browser, and restore the
      original source plus JSON drafts to verify the real demo recovery workflow.

The browser tool failure was: attachment requires a network policy and an updated
Codex desktop app. It was not a completed visual test or a failed application
business workflow. No claim is made that an unexecuted check passed.

## Launch and reproduce

```sh
uv sync --locked
uv run streamlit run app.py
```

```sh
uv run python -m unittest discover -s tests -v
```

See [PRD Studio setup and usage](prd_studio.md) for optional local API credentials,
model settings, safe consent, and manual mode. No key is needed for the manual demo.
