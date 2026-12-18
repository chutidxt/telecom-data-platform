import hashlib
import json
from datetime import date
from pathlib import Path
from shutil import copytree

import pytest

from telecom_pipeline.contracts import USAGE_FIELDS
from telecom_pipeline.extract.files import ExtractError, read_csv_records
from telecom_pipeline.extract.snapshot import extract
from telecom_pipeline.generator import generate

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "demo"
USAGE_FILE = Path("usage/usage_2026-12-01.csv")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_rerun_reuses_batch_and_keeps_distinct_attempts(tmp_path):
    first = extract(FIXTURE, tmp_path)
    snapshot = tmp_path / "batches" / first["batch_id"]
    manifest = snapshot / "manifest.json"
    original_manifest = manifest.read_bytes()
    second = extract(FIXTURE, tmp_path)

    assert first["batch_id"] == second["batch_id"]
    assert first["run_id"] != second["run_id"]
    assert list((tmp_path / "batches").iterdir()) == [snapshot]
    assert manifest.read_bytes() == original_manifest
    for run in (first, second):
        assert run["status"] == "SUCCEEDED"
        assert run["usage_row_count"] == 8
        assert load_json(tmp_path / "runs" / f"{run['run_id']}.json") == run
    for name, metadata in load_json(manifest)["files"].items():
        assert (snapshot / name).read_bytes() == (FIXTURE / name).read_bytes()
        assert hashlib.sha256((snapshot / name).read_bytes()).hexdigest() == metadata["sha256"]
    rows = dict(read_csv_records(snapshot / USAGE_FILE, USAGE_FIELDS))
    assert rows[3] == rows[4]
    assert rows[5]["customer_id"] == ""
    assert rows[6]["usage_amount"] == "-5"


def test_changed_source_produces_different_batch(tmp_path):
    source = tmp_path / "source"
    raw = tmp_path / "raw"
    copytree(FIXTURE, source)
    original = extract(source, raw)
    (source / USAGE_FILE).write_bytes((source / USAGE_FILE).read_bytes().replace(b",1024,", b",2048,"))
    changed = extract(source, raw)
    assert original["batch_id"] != changed["batch_id"]
    assert len(list((raw / "batches").iterdir())) == 2


def test_header_only_is_successful_with_zero_usage_rows(tmp_path):
    source = tmp_path / "source"
    copytree(FIXTURE, source)
    (source / USAGE_FILE).write_text(",".join(USAGE_FIELDS) + "\n", encoding="utf-8")
    result = extract(source, tmp_path / "raw")
    assert result["usage_row_count"] == 0
    assert result["status"] == "SUCCEEDED"


@pytest.mark.parametrize(("file", "content", "message"), [
    ("customers.csv", None, "Missing required source file"),
    (USAGE_FILE, "usage_event_id,customer_id\n", "missing required columns"),
    (USAGE_FILE, ",".join(USAGE_FIELDS) + '\n"unclosed\n', "malformed CSV"),
    (USAGE_FILE, ",".join(USAGE_FIELDS) + "\nEVT1,C0001\n", "incorrect number of fields"),
    ("areas.json", '{"areas": [{}]}', "missing required keys"),
])
def test_bad_source_records_failed_run_and_publishes_no_batch(tmp_path, file, content, message):
    source = tmp_path / "source"
    raw = tmp_path / "raw"
    copytree(FIXTURE, source)
    if content is None:
        (source / file).unlink()
    else:
        (source / file).write_text(content, encoding="utf-8")
    with pytest.raises(ExtractError, match=message):
        extract(source, raw)
    assert list((raw / "batches").iterdir()) == []
    run_file, = (raw / "runs").glob("*.json")
    assert load_json(run_file)["status"] == "FAILED"
    assert load_json(run_file)["batch_id"] is None


def test_generated_source_manifest_is_checked_but_generation_time_is_not_identity(tmp_path):
    source = tmp_path / "source"
    raw = tmp_path / "raw"
    day = date(2026, 12, 1)
    generate(source, seed=42, event_count=10, start_date=day, end_date=day)
    first = extract(source, raw)
    manifest = load_json(source / "manifest.json")
    manifest["generated_at_utc"] = "2026-12-02T00:00:00+00:00"
    (source / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert extract(source, raw)["batch_id"] == first["batch_id"]
    usage = source / USAGE_FILE
    usage.write_bytes(usage.read_bytes().replace(b"EVT000001", b"EVT999999"))
    with pytest.raises(ExtractError, match="SHA-256 or row count mismatch"):
        extract(source, raw)
    assert len(list((raw / "batches").iterdir())) == 1


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_provenance_uses_start_line_for_multiline_record(tmp_path, newline):
    path = tmp_path / "source.csv"
    path.write_text('first,second\n\n"two\nlines",1\nnext,2\n', encoding="utf-8", newline=newline)
    assert list(read_csv_records(path, ("first", "second"))) == [
        (3, {"first": f"two{newline}lines", "second": "1"}),
        (5, {"first": "next", "second": "2"}),
    ]


def test_damaged_existing_batch_is_detected(tmp_path):
    first = extract(FIXTURE, tmp_path)
    path = tmp_path / "batches" / first["batch_id"] / USAGE_FILE
    path.write_bytes(b"damaged")
    with pytest.raises(ExtractError, match="Existing snapshot SHA-256 mismatch"):
        extract(FIXTURE, tmp_path)
    assert path.read_bytes() == b"damaged"
