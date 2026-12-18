"""Command-line interface for the local pipeline tools."""

import argparse
from datetime import date
from pathlib import Path

from telecom_pipeline.extract.files import ExtractError
from telecom_pipeline.extract.snapshot import extract
from telecom_pipeline.generator import generate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generator = commands.add_parser("generate", help="Create synthetic source files")
    generator.add_argument("--output", type=Path, default=Path("data/source"))
    generator.add_argument("--seed", type=int, default=42)
    generator.add_argument("--events", type=int, default=1000)
    generator.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 12, 1))
    generator.add_argument("--end-date", type=date.fromisoformat, default=date(2026, 12, 3))
    generator.add_argument("--inject-anomalies", action="store_true")
    extractor = commands.add_parser("extract", help="Snapshot local source files")
    extractor.add_argument("--source", type=Path, default=Path("data/source"))
    extractor.add_argument("--raw-root", type=Path, default=Path("data/raw"))
    args = parser.parse_args()

    if args.command == "extract":
        try:
            run = extract(args.source, args.raw_root)
        except (ExtractError, OSError) as error:
            parser.exit(1, f"Extract failed: {error}\n")
        print(f"Run {run['run_id']}: {run['status']} ({run['usage_row_count']} usage rows)")
        print(f"Batch {run['batch_id']}")
        print(f"Manifest: {args.raw_root / 'batches' / run['batch_id'] / 'manifest.json'}")
        return

    try:
        manifest = generate(
            args.output, seed=args.seed, event_count=args.events,
            start_date=args.start_date, end_date=args.end_date,
            inject_anomalies=args.inject_anomalies,
        )
    except (ValueError, OSError) as error:
        parser.exit(1, f"Generation failed: {error}\n")

    print(f"Generated {manifest['usage_row_count']} usage rows in {args.output}")
    print(f"Manifest: {args.output / 'manifest.json'}")


if __name__ == "__main__":
    main()
