# Project 01 Progress

- Date: 2026-12-18 (Asia/Bangkok).
- Repository: `telecom-data-platform`, branch `main`.
- Specification: `Project_01_Telecom_Data_Engineering_Platform.md` (local Downloads directory).
- Stages 0–2 complete: project setup, source generation, fixed fixture, and file extract. See `src/telecom_pipeline/extract/` and `tests/unit/test_extract.py`.
- Verification: `uv run --locked python -m pytest` passed 20 tests on CPython 3.13.18. CLI extracted 8 fixture rows twice into one batch with distinct run IDs, extracted the generated 1,000-row dataset with its source manifest, and recorded `FAILED` for missing input.
- Explained flow: CLI → staged source copies → structural/checksum validation → raw batch manifest and run record. `batch_id` hashes source format and relative file hashes. `run_id` is new for each extract attempt. For CSV provenance use the batch ID, relative path and physical starting line returned by `read_csv_records`.
- Fixture: Extract preserves all 8 usage rows. Expected future ETL result is 3 facts, 4 rejects, 1 duplicate and 3.5 GiB. PostgreSQL and Transform outcomes are pending.
- Learner understanding: no assessment answers recorded yet.
- Limitations: local file-based sources and local extract status. A process crash can leave a `RUNNING` record. No DB run lifecycle yet.
- Next: Stage 3 Transform. Read the raw files with line provenance, normalize units and timestamps, validate master references, and split valid, duplicate and rejected usage rows.
