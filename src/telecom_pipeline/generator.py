"""Generate local synthetic telecom sources with an auditable manifest."""

import csv
import hashlib
import json
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from random import Random

from telecom_pipeline.contracts import CUSTOMER_FIELDS, PLAN_FIELDS, USAGE_FIELDS
UNITS = ("MB", "GB", "MiB", "GiB")
ICT = timezone(timedelta(hours=7))
PLANS = (
    {"plan_id": "P01", "plan_name": "Starter", "quota_gib": "20"},
    {"plan_id": "P02", "plan_name": "Plus", "quota_gib": "100"},
)
AREAS = (
    {"area_id": "A01", "area_name": "Zone A", "network_type": "5G"},
    {"area_id": "A02", "area_name": "Zone B", "network_type": "4G"},
)
ANOMALIES = (
    ("missing_required", "customer_id", ""),
    ("negative_usage", "usage_amount", "-5"),
    ("invalid_timestamp", "event_time", "not-a-date"),
    ("invalid_unit", "usage_unit", "XYZ"),
    ("unknown_customer", "customer_id", "C9999"),
    ("unknown_area", "network_area_id", "A99"),
)


def generate(
    output: Path, *, seed: int, event_count: int, start_date: date,
    end_date: date, inject_anomalies: bool = False,
) -> dict:
    """Write a new source directory and return its generation manifest."""
    if end_date < start_date:
        raise ValueError("end date must be on or after start date")
    if event_count < 1:
        raise ValueError("events must be at least 1")
    if inject_anomalies and event_count <= len(ANOMALIES):
        raise ValueError("anomaly injection requires at least 7 events")

    random = Random(seed)
    customers = [
        {
            "customer_id": f"C{number:04d}",
            "plan_id": random.choice(PLANS)["plan_id"],
            "signup_date": start_date.isoformat(),
            "status": random.choice(("ACTIVE", "INACTIVE")),
        }
        for number in range(1, 21)
    ]
    rows_by_day = defaultdict(list)
    anomaly_counts = {name: 0 for name, _, _ in ANOMALIES}
    anomaly_counts["exact_duplicate"] = 0

    for index in range(event_count):
        day = start_date + timedelta(days=random.randrange((end_date - start_date).days + 1))
        timestamp = datetime.combine(day, time(), tzinfo=ICT)
        timestamp += timedelta(seconds=random.randrange(86400))
        row = {
            "usage_event_id": f"EVT{index + 1:06d}",
            "customer_id": random.choice(customers)["customer_id"],
            "network_area_id": random.choice(AREAS)["area_id"],
            "event_time": timestamp.isoformat(),
            "usage_amount": str(random.randint(1, 1024)),
            "usage_unit": random.choice(UNITS),
        }
        if inject_anomalies and index < len(ANOMALIES):
            name, field, value = ANOMALIES[index]
            row[field] = value
            anomaly_counts[name] += 1
        rows_by_day[day].append(row)
        if inject_anomalies and index == len(ANOMALIES):
            rows_by_day[day].append(row.copy())
            anomaly_counts["exact_duplicate"] += 1

    output.mkdir(parents=True)
    (output / "usage").mkdir()
    files = {}

    write_csv(output / "customers.csv", CUSTOMER_FIELDS, customers)
    files["customers.csv"] = file_metadata(output / "customers.csv", len(customers))
    write_csv(output / "plans.csv", (*PLAN_FIELDS, "quota_gib"), PLANS)
    files["plans.csv"] = file_metadata(output / "plans.csv", len(PLANS))
    write_json(output / "areas.json", {"areas": AREAS})
    files["areas.json"] = file_metadata(output / "areas.json", len(AREAS))
    for day, rows in sorted(rows_by_day.items()):
        relative_path = f"usage/usage_{day.isoformat()}.csv"
        write_csv(output / relative_path, USAGE_FIELDS, rows)
        files[relative_path] = file_metadata(output / relative_path, len(rows))

    manifest = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "configuration": {
            "seed": seed,
            "event_count": event_count,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "inject_anomalies": inject_anomalies,
        },
        "usage_row_count": event_count + anomaly_counts["exact_duplicate"],
        "injected_anomaly_counts": anomaly_counts,
        "files": files,
    }
    write_json(output / "manifest.json", manifest)
    return manifest


def write_csv(path, fields, rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: dict) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(payload, file, indent=2)
        file.write("\n")


def file_metadata(path: Path, row_count: int) -> dict:
    with path.open("rb") as file:
        sha256 = hashlib.file_digest(file, "sha256").hexdigest()
    return {"row_count": row_count, "sha256": sha256}
