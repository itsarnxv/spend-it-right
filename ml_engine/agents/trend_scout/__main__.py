"""Run offline forecasting against one validated CSV and publish a source-specific report."""

import argparse
from datetime import datetime
from pathlib import Path

from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import Split

from .pipeline import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument(
        "--demo", action="store_true", help="Require DEMO_SEED identifiers and tags"
    )
    parser.add_argument("--tfidf", action="store_true", help="Use the lightweight CPU embedding")
    parser.add_argument("--prophet", action="store_true")
    parser.add_argument("--window", choices=["TUNING", "FINAL_TEST"], default="FINAL_TEST")
    parser.add_argument("--origins", nargs=5, type=datetime.fromisoformat)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    dataset = read_csv(args.csv, demo=args.demo)
    if not dataset.report.valid:
        parser.error(", ".join(e.message for e in dataset.report.errors.values()))
    snapshot = run(
        dataset,
        args.root,
        tfidf=args.tfidf,
        window=Split(args.window),
        dates=args.origins,
        prophet=args.prophet,
    )
    print(snapshot.metadata.model_dump_json(indent=2))
    for name, metrics in snapshot.evaluation.averages.items():
        print(name, metrics.model_dump_json())


if __name__ == "__main__":
    main()
