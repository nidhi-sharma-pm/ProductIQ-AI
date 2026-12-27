# Synthetic public demonstration data

These CSVs are deliberately safe to include in the public repository. They were
created from hand-authored fictional examples in `services/demo_data.py`, without
reading or sampling the private datasets under `data/`.

- `complaints_cleaned.csv`: 96 fictional records in a CFPB-compatible schema,
  across six months, two invented companies, and three made-up issues.
- `queries_cleaned.csv`: 24 fictional queries using six existing banking intent
  labels. This is **not** the real BANKING77 training dataset.
- `manifest.json`: origin, dimensions, and integrity fingerprints.

Counts exist only to demonstrate application controls. They are not real consumer
complaints, real company behavior, unique customers, training-set statistics, or
market demand. State codes are illustrative and ZIPs are the placeholder `00000`.

The default `PRODUCTIQ_DATA_MODE=demo` loads these files even if private data exists
on the server. `PRODUCTIQ_DATA_MODE=local` is an owner-only research setting for the
original ignored CSVs; do not enable it for the public portfolio demo.

Rebuild only these synthetic assets with:

```sh
uv run python -m services.demo_data
```
