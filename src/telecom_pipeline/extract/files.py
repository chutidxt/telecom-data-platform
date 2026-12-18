"""Structural readers for local CSV and JSON sources."""

import csv
import json
from collections.abc import Iterator
from pathlib import Path

from telecom_pipeline.contracts import AREA_FIELDS


class ExtractError(ValueError):
    """A source or snapshot could not be read as a complete batch."""


def read_csv_records(
    path: Path, required_fields: tuple[str, ...],
) -> Iterator[tuple[int, dict[str, str]]]:
    """Yield the 1-based physical start line and original strings for each record."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        try:
            header = next(reader, [])
            if any(not column.strip() for column in header) or len(set(header)) != len(header):
                raise ExtractError(f"{path.name}: blank or duplicate column names")
            missing = sorted(set(required_fields).difference(header))
            if missing:
                raise ExtractError(f"{path.name}: missing required columns: {', '.join(missing)}")

            while True:
                start_line = reader.line_num + 1
                values = next(reader, None)
                if values is None:
                    break
                if not values:
                    continue
                if len(values) != len(header):
                    raise ExtractError(f"{path.name}:{start_line}: incorrect number of fields")
                yield start_line, dict(zip(header, values, strict=True))
        except csv.Error as error:
            raise ExtractError(f"{path.name}:{reader.line_num}: malformed CSV") from error
        except UnicodeDecodeError as error:
            raise ExtractError(f"{path.name}: invalid UTF-8") from error


def read_json_object(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8-sig") as file:
            value = json.load(file)
    except ValueError as error:
        raise ExtractError(f"{path.name}: invalid JSON") from error
    if not isinstance(value, dict):
        raise ExtractError(f"{path.name}: expected a JSON object")
    return value


def count_areas(path: Path) -> int:
    areas = read_json_object(path).get("areas")
    if not isinstance(areas, list):
        raise ExtractError(f"{path.name}: expected an areas array")
    for index, area in enumerate(areas):
        if not isinstance(area, dict) or any(field not in area for field in AREA_FIELDS):
            raise ExtractError(f"{path.name}: missing required keys in areas[{index}]")
    return len(areas)
