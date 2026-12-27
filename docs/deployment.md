# Streamlit Community Cloud deployment preparation

Nothing has been published or deployed. These instructions describe the prepared
application and the exact steps you can choose to run later.

## Ready-to-publish defaults

- **Entrypoint:** repository-root `app.py` (not `main.py`). It registers the six
  existing pages, theme, dataset selector, and state handling.
- **Python:** choose **3.14** in Community Cloud Advanced settings. The project
  requires Python >=3.14 and `.python-version` specifies 3.14. Do not leave the
  Cloud default at 3.12; that would conflict with this project's requirement.
- **Dependencies:** commit both `pyproject.toml` and `uv.lock` at the repository
  root. Community Cloud recognizes `uv.lock` before the other dependency formats.
  A separate requirements file or OS package list is not needed for this app.
- **Data:** default `PRODUCTIQ_DATA_MODE=demo` uses only `demo_data/`. No private
  CSV, laptop path, local database, API key, or external dataset download is needed.
- **AI:** default `PRODUCTIQ_ENABLE_PAID_AI=false` disables generation, AI review,
  and regeneration at the service boundary, even if an API key exists. Visitors
  cannot enable paid calls through the UI. Manual PRD workflows remain available.

## What changed

`services/runtime_config.py` supplies fail-safe owner settings. Any missing/invalid
data-mode value chooses demo. Only an explicit owner `local` setting reads the
original ignored processed files. Demo source namespaces are `demo_cfpb` and
`demo_banking77`, preventing evidence/opportunity/PRD collections from mixing with
original research data. The dropdowns, data cards, provenance, and source badges
identify built-ins as fictional.

`demo_data/complaints_cleaned.csv` contains **96 fictional records**, six months,
two invented companies, and three issues, in a compatible complaint schema.
`demo_data/queries_cleaned.csv` contains **24 fictional queries and six intents**
using the existing taxonomy. They are not CFPB complaints or BANKING77 records.
Together the CSVs are about 49 KB. The generator in `services/demo_data.py` uses
hand-authored examples and never reads the original datasets. A manifest records
origin, row/column counts, and fingerprints. Runtime charts calculate from these
rows; no business metrics are hardcoded to match the original datasets.

Existing local datasets were not modified. To use them privately on your own
computer, set `PRODUCTIQ_DATA_MODE=local` in your ignored `.env`, then restart.
Leave the public deployment in demo mode. Custom CSV upload remains available
with its existing in-session mapping/validation and privacy warnings.

Paths are derived from the repository location, using `Path(__file__)`; no runtime
module contains a hardcoded `/Users/...` dependency. Assets, styles, prompts, and
both demo CSVs are part of the public copy. Linux filename casing is checked.

The AI settings still support environment variables and Streamlit secrets. An
additional owner flag is now mandatory before any paid SDK call. A key alone,
a selected model, or visitor confirmation does not enable billing. Existing
request-specific consent/redaction and token/output limits still apply when an
owner deliberately enables AI for trusted use.

`.gitignore` excludes credentials, `.env`, Streamlit secrets, private/raw/processed
data, exports, local databases/logs, editor/OS files, local agent/config folders,
and the EDA/cleaning reports derived from the original customer data. The new
`prepare_public_copy.py` uses an allowlist rather than copying your whole working
folder or existing Git history. It rejects a nonempty destination, symlinks,
missing required assets, and live-key-looking literals. This is a safeguard, not
a guarantee that arbitrary private text can be recognized automatically; review
what you publish.

## Clean-environment checks

A separate public copy was created under a temporary directory with **no private
CSVs, `.env`, Streamlit secrets, `.git`, or original virtual environment**. UV
created a fresh Python 3.14.6 environment and installed **48 locked packages**.
The public tests exercise all six routes, synthetic integrity/types, evidence →
opportunity → manual PRD, local review/Word export, custom upload, session isolation,
secrets configuration, and the paid-call guard. No paid API request was made.

Historical local-data regression modules explicitly request local-fixture mode.
They run when the original CSVs exist; a public clone skips those modules with an
explanation because private fixtures are deliberately absent. Portable deployment
tests run independently. See the deployment readiness report for final results.

A non-mutating UV dry run for Linux x86-64/manylinux_2_28 resolved the locked
platform packages successfully. No package versions were changed. Docker was not
running, so an actual Linux container was not executed. The clean installation
and functional tests ran on macOS; this is not a claim of a completed Cloud build.
No browser or live Community Cloud deployment was performed.

## Exact GitHub publishing instructions — run only when ready

First, create a new **empty** repository called `ProductIQ-AI` on GitHub. Do not
initialize it with a README, license, or Git ignore file: this project supplies the
files below. Use your own GitHub username in the remote URL.

From your existing ProductIQ project directory:

```sh
uv run python scripts/prepare_public_copy.py --output ../ProductIQ-public
cd ../ProductIQ-public
```

The output must be a new or empty directory. This creates a reviewed public copy;
it does not change your original research folder, stage files, or contact GitHub.
Inspect this copy before continuing. It contains synthetic CSVs only. Private EDA
reports remain in the original project and are intentionally absent from GitHub.

Validate the copy:

```sh
uv sync --locked --no-dev
uv run python -m unittest discover -s tests -p test_cloud_deployment.py -v
uv run streamlit run app.py
```

Stop the local preview with Ctrl+C. Then publish from **this clean copy**:

```sh
git init
git branch -M main
git add app.py main.py README.md pyproject.toml uv.lock .python-version .gitignore .env.example
git add .streamlit/config.toml services components utils pages prompts assets demo_data tests scripts docs
git status --short
git diff --cached --stat
git diff --cached --name-only
```

Review the staged file names and content. Expected data files are only the two
synthetic CSVs under `demo_data/`. No `.env`, real secrets, raw/processed customer
CSVs, original EDA reports, local databases, or old Git history should be present.
The secret example and `.env.example` contain placeholders only.

When the review is complete, replace `YOUR_GITHUB_USERNAME` below:

```sh
git commit -m "Prepare ProductIQ AI public demo"
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/ProductIQ-AI.git
git push -u origin main
```

GitHub may ask you to authenticate through your normal configured method. Never
embed an access token in the remote URL or commit an API key. These commands are
instructions for your later decision; none has been executed by this task.

## Future Cloud setup — not performed now

When you decide to deploy:

1. Open Streamlit Community Cloud and choose Create app.
2. Select `YOUR_GITHUB_USERNAME/ProductIQ-AI`, branch `main`.
3. Set the main file path to **`app.py`**.
4. Open Advanced settings and choose **Python 3.14**.
5. Leave API credentials unset. Optional safe secrets are:

   ```toml
   PRODUCTIQ_DATA_MODE = "demo"
   PRODUCTIQ_ENABLE_PAID_AI = false
   ```

6. Review settings and deploy only when you choose to do so.

`docs/streamlit_secrets.example.toml` is a safe copyable template with no real key.
For a public portfolio, keep paid AI false and leave the key blank. A future trusted
private installation can explicitly set the flag true plus an API key/model, but
Week 1 does not provide public-user authentication, billing controls, or user quotas.
Keep the public demo in manual mode.

## Compatibility and operational limits

- Community Cloud uses Linux; local macOS-only wheel files and your `.venv` must
  not be committed. UV installs target-platform dependencies from the lock.
- Cloud filesystem/session memory is not a permanent database. Uploads, saved
  evidence, opportunities, and drafts may reset when sessions end or the app sleeps
  or restarts. Download structured JSON before leaving.
- The existing local map geometry requires no remote tiles or API token. Word
  export writes DOCX directly and does not require Word or LibreOffice installed.
- Streamlit Cloud may override configuration, including usage-statistics settings.
  The repository requests statistics off, but cannot guarantee the hosted platform
  honors it. Do not use the public demo for sensitive data. Unhandled error details
  are hidden by configuration; friendly application validation remains visible.
- Native browser UX, Linux execution, actual hosted resource limits, and the first
  Community Cloud build remain to be verified after your publishing/deployment
  decision. No paid model quality or billing test was run.

Official references checked for this preparation:
[dependency-file priority](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies),
[entrypoint, Python selection, and secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), and
[platform configuration/limitations](https://docs.streamlit.io/deploy/streamlit-community-cloud/status).
