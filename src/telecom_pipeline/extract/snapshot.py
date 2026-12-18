"""Capture validated file bytes and record each extract attempt."""

import hashlib
import json
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from telecom_pipeline.contracts import CUSTOMER_FIELDS, PLAN_FIELDS, USAGE_FIELDS
from telecom_pipeline.extract.files import ExtractError, count_areas, read_csv_records, read_json_object

REFERENCE_FIELDS = {"customers.csv": CUSTOMER_FIELDS, "plans.csv": PLAN_FIELDS}


def extract(source: Path, raw_root: Path) -> dict:
    """Return the run record for a file-based extract into the raw layer."""
    run_id = str(uuid4())
    run = {"run_id": run_id, "stage": "extract", "status": "RUNNING", "batch_id": None,
           "started_at_utc": datetime.now(UTC).isoformat()}
    run_file = raw_root / "runs" / f"{run_id}.json"
    run_file.parent.mkdir(parents=True, exist_ok=True)
    write_metadata(run_file, run)

    try:
        batch_id, usage_count = capture_batch(source, raw_root / "batches")
    except (ExtractError, OSError) as error:
        message = str(error) if isinstance(error, ExtractError) else f"File operation failed: {error.strerror}"
        run.update(status="FAILED", error=message, ended_at_utc=datetime.now(UTC).isoformat())
        write_metadata(run_file, run)
        raise ExtractError(f"Run {run_id}: {message}") from error

    run.update(status="SUCCEEDED", batch_id=batch_id, usage_row_count=usage_count,
               ended_at_utc=datetime.now(UTC).isoformat())
    write_metadata(run_file, run)
    return run


def capture_batch(source: Path, batches: Path) -> tuple[str, int]:
    usage_paths = sorted(path.relative_to(source).as_posix()
                         for path in (source / "usage").glob("usage_*.csv"))
    if not usage_paths:
        raise ExtractError("No usage_YYYY-MM-DD.csv files found in usage/")
    for name in usage_paths:
        filename = Path(name).stem.removeprefix("usage_")
        try:
            source_date = date.fromisoformat(filename)
        except ValueError as error:
            raise ExtractError(f"{name}: expected usage_YYYY-MM-DD.csv") from error
        if source_date.isoformat() != filename:
            raise ExtractError(f"{name}: expected usage_YYYY-MM-DD.csv")

    declared = source / "manifest.json"
    generation = read_json_object(declared) if declared.exists() else None
    fields_by_csv = REFERENCE_FIELDS | dict.fromkeys(usage_paths, USAGE_FIELDS)
    paths = sorted([*fields_by_csv, "areas.json"])
    batches.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=batches, prefix=".extract-") as staging:
        staged = Path(staging) / "snapshot"
        (staged / "usage").mkdir(parents=True)
        files = {}
        for name in paths:
            original = source / name
            if not original.is_file():
                raise ExtractError(f"Missing required source file: {name}")
            copy = staged / name
            shutil.copyfile(original, copy)
            row_count = (count_areas(copy) if name == "areas.json" else
                         sum(1 for _ in read_csv_records(copy, fields_by_csv[name])))
            files[name] = {"sha256": sha256_file(copy), "row_count": row_count}

        usage_count = sum(files[name]["row_count"] for name in usage_paths)
        if generation is not None:
            verify_source_manifest(generation, files, usage_count)

        identity = {"source_format": "local-files-v1", "files": {
            name: metadata["sha256"] for name, metadata in files.items()
        }}
        batch_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
        batch_manifest = {"batch_id": batch_id, "source_format": identity["source_format"],
                          "files": files, "usage_row_count": usage_count}
        write_metadata(staged / "manifest.json", batch_manifest | {
            "ingested_at_utc": datetime.now(UTC).isoformat(),
        })

        destination = batches / batch_id
        try:
            staged.rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
            verify_existing_snapshot(destination, batch_manifest)
    return batch_id, usage_count


def verify_source_manifest(declared: dict, files: dict, usage_count: int) -> None:
    expected = declared.get("files")
    if not isinstance(expected, dict) or expected.keys() != files.keys():
        raise ExtractError("manifest.json: source file list does not match")
    for name, observed in files.items():
        if expected[name] != observed:
            raise ExtractError(f"manifest.json: SHA-256 or row count mismatch for {name}")
    if declared.get("usage_row_count") != usage_count:
        raise ExtractError("manifest.json: usage row count mismatch")


def verify_existing_snapshot(destination: Path, expected: dict) -> None:
    observed = read_json_object(destination / "manifest.json")
    if any(observed.get(key) != value for key, value in expected.items()):
        raise ExtractError("Existing batch manifest differs from the source snapshot")
    for name, metadata in expected["files"].items():
        if sha256_file(destination / name) != metadata["sha256"]:
            raise ExtractError(f"Existing snapshot SHA-256 mismatch for {name}")


def sha256_file(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_metadata(path: Path, data: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    temporary.replace(path)
