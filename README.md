# Telecom Data Engineering Platform

A local ETL project for synthetic network usage events, customer and plan data,
and network area reference data. The eventual warehouse will support usage
analytics and traceable data quality results. All records are fictional.

## Architecture and current milestone

```mermaid
flowchart LR
    A[Seed, date range, event count] --> B[Python generator]
    B --> C[Usage CSV and reference CSV/JSON]
    B --> D[Generation manifest]
    F[Fixed test fixture] --> E[Extract and snapshot]
    C --> E
    E --> R[Raw batch manifest and run record]
    E -.-> G[Validate and transform]
    G -.-> H[PostgreSQL warehouse and SQL analytics]
```

Stages 0–2 implement the bootstrap, generator, fixed fixture and file extract.
Dashed edges show planned processing. See the [data dictionary](docs/data_dictionary.md)
for source contracts and the generation manifest.

## Run locally on Windows

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these
commands from the project root in PowerShell. `uv sync` uses the pinned Python
version, creates `.venv`, and installs the project and locked test dependencies.

```powershell
uv sync --locked
uv run --locked python -m telecom_pipeline.cli generate --seed 42 --events 1000
uv run --locked python -m telecom_pipeline.cli generate --events 1000 --inject-anomalies --output data/source-anomaly-demo
uv run --locked python -m telecom_pipeline.cli extract --source tests/fixtures/demo
uv run --locked python -m pytest
```

Each `--output` must be a new directory. The default is `data/source` and the
default date range is December 1–3, 2026, inclusive in UTC+07:00. The anomaly
example replaces six fields across six rows and adds one exact duplicate, for
1,001 usage rows. Use `--help` after `generate` to see all options.

## How it works

`cli.py` parses command-line values and calls `generator.generate`. The generator
builds related master records and groups usage events by the local date assigned
when generated. It writes source files, computes SHA-256 from their actual bytes,
and writes `manifest.json` last. The same seed and configuration reproduce the
source bytes with the pinned Python runtime. The manifest's generation timestamp
records each invocation and can differ.

The generator holds the daily groups in memory for local batches. If a write
fails, an incomplete output directory may remain. A completed run writes the
manifest after all source files, and its hashes can be used to verify them.

## Extract a source batch

`extract` reads `data/source` by default. The fixture command above extracts
eight usage rows. It stages byte-for-byte copies, checks required CSV headers,
record widths and the `areas.json` structure, then publishes the batch directory
after verification. If the source has a generation manifest, extraction checks
its file list, counts and SHA-256 digests. The checked-in fixture is a standalone
set of source files.

- `data/raw/batches/<batch_id>/manifest.json` indexes the original copies by
  source-relative path and records row counts, hashes and the first capture time.
  Batch identity is the SHA-256 of a canonical mapping of relative paths to
  payload digests and the source format version. The source root and timestamps
  are excluded, so relocating the same file set preserves its identity.
- `data/raw/runs/<run_id>.json` records one extract attempt, with a UUID and
  `RUNNING`, `SUCCEEDED`, or `FAILED` status. Rerunning the same inputs verifies
  and reuses the raw snapshot, then writes a new run record. A process crash
  can leave a run at `RUNNING`. Failure to write the raw store itself can also
  prevent the final status from being saved.
- `read_csv_records` provides the original value strings and each record's
  1-based physical starting line. Combine this number with the file's relative
  path and `batch_id` to trace a row. Empty cells, duplicate events, and invalid
  business values remain available for Transform.

The full ETL is expected to turn the fixed fixture into three accepted events
totaling 3.5 GiB, four rejects, and one duplicate. Current tests cover source
generation and extraction. Transform and warehouse results remain to be verified.
