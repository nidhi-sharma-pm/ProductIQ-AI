# Deployment readiness results

Prepared for Streamlit Community Cloud. **Nothing was published or deployed.**

## Executed checks

| Check | Result |
| --- | --- |
| Entrypoint | `app.py` registers all six pages and is the deployment entrypoint. `main.py` is not the web app. |
| Dependencies | All seven direct dependencies are declared; existing requirements and lock preserved. Fresh UV sync installed 48 locked packages successfully. |
| Python selection | Project uses 3.14; Cloud Advanced settings must explicitly select 3.14 instead of its documented 3.12 default. |
| Public data | 96 synthetic complaint records and 24 synthetic queries across six intents load with schema-restored strings, UTC dates, booleans, and stable IDs. |
| No private-data dependency | Demo mode ignores private processed paths even if they exist; the prepared copy contains no original customer CSVs or secret files. |
| Provenance | UI badges/cards identify fiction; demo evidence/opportunities/PRDs have distinct source namespaces. |
| Paid AI defaults | Service-level guard blocks paid requests with a key and request consent unless the owner explicitly enables the flag. No UI setting enables billing. |
| Streamlit secrets | Owner flags/model/key are supported through environment or Streamlit secrets; key remains optional for manual mode. |
| Manual mode | Public-copy tests cover PRD creation, local review, Word/Markdown export, and the saved-evidence → opportunity → PRD flow. |
| Custom CSVs | Upload/map/validate/activate and session isolation pass in public mode. |
| Original regression suite | 124 previous tests still pass using explicit local fixture mode. |
| New portable tests | Nine deployment tests pass without private fixtures or paid API requests. |
| Complete development suite | 133 tests pass, no failures. |
| Fresh public-copy suite | Nine tests pass; eleven legacy fixture-dependent modules skip with explicit reasons. No missing-private-fixture failures. |
| Linux dependency planning | Non-mutating locked UV dry run for x86-64/manylinux_2_28 succeeds; platform-specific replacements resolve from the existing lock. |
| Filename/path checks | Runtime modules contain no hardcoded `/Users/` paths; registered page file casing is checked. Paths derive from the deployed repository. |
| Publication safety | Allowlisted copy excludes `.git`, `.venv`, `.env`, actual Streamlit secrets, raw/processed CSVs, editor/private files, and source-data EDA reports. Includes CSS, prompts, logo, map geometry, and demo assets. |
| Original datasets | Unmodified. Synthetic generator reproduces bundled bytes/manifest without reading private inputs. |
| Publishing/deployment actions | None. No Git staging, commit, push, repository creation, or Cloud deploy was performed. |

## Clean environment method

The test copy was created in a separate temporary directory through the new
allowlist script. It contained no original `.venv`, private CSVs, `.env`, actual
Streamlit secrets, or existing Git history. UV created a new Python 3.14.6 virtual
environment and installed the locked packages from distributions. Tests then ran
against that copy and interpreter, rather than reusing the developer environment.

This was a fresh **macOS** environment. Docker was checked but its daemon was not
running; an actual Linux container was not executed. The Linux dry run validates
dependency planning only. Real Cloud build/runtime behavior remains unverified
until the user chooses to publish and deploy.

## Compatibility decisions and limits

- Keep the existing Python 3.14/UV stack: current official Cloud documentation
  supports `uv.lock` and Python-version selection. No conflicting requirements or
  Poetry file was added. No external OS package is needed for DOCX creation.
- Demo mode is the default, not a fallback that might accidentally load private
  files. `PRODUCTIQ_DATA_MODE=local` is a deliberate owner-only research setting.
- Paid AI is disabled by default for generation, review, and regeneration. Keep it
  disabled on a public portfolio deployment; Week 1 has no public-user quotas or
  authentication/billing controls.
- Uploaded data and draft/evidence libraries remain session-specific and temporary.
  Export JSON to retain work; filesystem/session persistence is not guaranteed on
  Community Cloud.
- Community Cloud may override repository settings, including usage statistics.
  The code requests statistics off but cannot guarantee platform-level telemetry
  configuration. Use synthetic/non-sensitive information in the public demo.
- Browser layout, actual Linux execution, live Cloud resource limits, account
  permissions, hosted secrets configuration, and live API access/billing were not
  tested. No hosted-success claim is made.
- Publication allowlisting and key-pattern checks are safeguards, not a general
  detector of arbitrary private information. Review staged contents before push.

## How to publish later

Follow [the exact GitHub and future Cloud instructions](deployment.md). Publish
from the clean allowlisted copy, use branch `main`, main file `app.py`, Python
3.14, and demo/paid-off defaults. The optional placeholder-only settings are in
[the secrets example](streamlit_secrets.example.toml).
