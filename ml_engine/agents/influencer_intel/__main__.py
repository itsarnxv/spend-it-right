"""Train and evaluate Influencer Intel using an existing Trend Scout workspace."""

import argparse
from pathlib import Path

from ml_engine.data.ingest import read_csv

from .pipeline import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument(
        "--metric", choices=["performance", "views", "likes"], default="performance"
    )
    args = parser.parse_args()
    dataset = read_csv(args.csv, demo=args.demo)
    if not dataset.report.valid:
        parser.error(", ".join(e.message for e in dataset.report.errors.values()))
    snapshot = run(dataset, args.root, metric=args.metric)
    print(snapshot.evaluation.model_dump_json(indent=2))
    for report in (snapshot.evaluation.history_only, snapshot.evaluation.with_draft):
        if not report.tuning.in_coverage_band or not report.final_test.in_coverage_band:
            raise SystemExit("Coverage outside the strict 75% to 85% band. See the saved report.")


if __name__ == "__main__":
    main()
