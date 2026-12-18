import csv
import hashlib
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from telecom_pipeline.generator import generate


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture
def config():
    return {
        "seed": 42, "event_count": 1000,
        "start_date": date(2026, 12, 1), "end_date": date(2026, 12, 3),
    }


def test_same_config_recreates_sources_and_hashes(tmp_path, config):
    first, second = tmp_path / "first", tmp_path / "second"
    first_manifest = generate(first, **config)
    second_manifest = generate(second, **config)
    assert first_manifest["files"] == second_manifest["files"]
    assert json.loads((first / "manifest.json").read_text(encoding="utf-8")) == first_manifest
    assert first_manifest["configuration"]["seed"] == 42
    assert first_manifest["usage_row_count"] == 1000
    for path, details in first_manifest["files"].items():
        payload = (first / path).read_bytes()
        assert payload == (second / path).read_bytes()
        assert hashlib.sha256(payload).hexdigest() == details["sha256"]


def test_baseline_has_valid_references_and_daily_grain(tmp_path, config):
    source = tmp_path / "source"
    manifest = generate(source, **config)
    customers = read_csv(source / "customers.csv")
    customer_ids = {row["customer_id"] for row in customers}
    plan_ids = {row["plan_id"] for row in read_csv(source / "plans.csv")}
    area_data = json.loads((source / "areas.json").read_text(encoding="utf-8"))
    area_ids = {row["area_id"] for row in area_data["areas"]}
    assert {row["plan_id"] for row in customers} <= plan_ids

    seen = set()
    for file in (source / "usage").glob("*.csv"):
        rows = read_csv(file)
        assert len(rows) == manifest["files"][f"usage/{file.name}"]["row_count"]
        for row in rows:
            timestamp = datetime.fromisoformat(row["event_time"])
            assert config["start_date"] <= timestamp.date() <= config["end_date"]
            assert file.name == f"usage_{timestamp.date()}.csv"
            assert timestamp.utcoffset() == timedelta(hours=7)
            assert row["usage_event_id"] not in seen
            assert row["customer_id"] in customer_ids
            assert row["network_area_id"] in area_ids
            assert row["usage_unit"] in {"MB", "GB", "MiB", "GiB"}
            assert int(row["usage_amount"]) > 0
            seen.add(row["usage_event_id"])
    assert len(seen) == 1000


def test_injected_anomalies_appear_in_payload_and_manifest(tmp_path, config):
    source = tmp_path / "source"
    config["event_count"] = 7
    manifest = generate(source, **config, inject_anomalies=True)
    rows = sorted(
        (row for file in (source / "usage").glob("*.csv") for row in read_csv(file)),
        key=lambda row: row["usage_event_id"],
    )
    assert len(rows) == manifest["usage_row_count"] == 8
    assert manifest["injected_anomaly_counts"] == {
        "missing_required": 1, "negative_usage": 1, "invalid_timestamp": 1,
        "invalid_unit": 1, "unknown_customer": 1, "unknown_area": 1,
        "exact_duplicate": 1,
    }
    assert rows[0]["customer_id"] == ""
    assert rows[1]["usage_amount"] == "-5"
    assert rows[2]["event_time"] == "not-a-date"
    assert rows[3]["usage_unit"] == "XYZ"
    assert rows[4]["customer_id"] == "C9999"
    assert rows[5]["network_area_id"] == "A99"
    assert rows[6] == rows[7]


@pytest.mark.parametrize("overrides", [
    {"event_count": 0}, {"start_date": date(2026, 12, 4)},
    {"event_count": 6, "inject_anomalies": True},
])
def test_bad_configuration_writes_nothing(tmp_path, config, overrides):
    source = tmp_path / "source"
    with pytest.raises(ValueError):
        generate(source, **(config | overrides))
    assert not source.exists()


def test_existing_output_is_preserved(tmp_path, config):
    sentinel = tmp_path / "existing.txt"
    sentinel.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        generate(tmp_path, **config)
    assert list(tmp_path.iterdir()) == [sentinel]
    assert sentinel.read_text(encoding="utf-8") == "keep"


def test_fixed_fixture_matches_spec_examples():
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "demo"
    rows = read_csv(fixture / "usage" / "usage_2026-12-01.csv")
    assert [row["usage_event_id"] for row in rows] == [
        "EVT1", "EVT2", "EVT2", "EVT3", "EVT4", "EVT5", "EVT6", "EVT7",
    ]
    assert rows[1] == rows[2]
    assert rows[3]["customer_id"] == ""
    assert rows[4]["usage_amount"] == "-5"
    assert rows[5]["customer_id"] == "C9999"
    assert rows[7]["network_area_id"] == "A99"
    assert [(rows[index]["usage_amount"], rows[index]["usage_unit"]) for index in (0, 1, 6)] == [
        ("1024", "MiB"), ("2", "GiB"), ("512", "MiB"),
    ]
