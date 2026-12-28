"""Audit a validated CSV using matching frozen Trend Scout topics."""

import argparse
from pathlib import Path

from ml_engine.data.ingest import read_csv

from .pipeline import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    dataset = read_csv(args.csv, demo=args.demo)
    if not dataset.report.valid:
        parser.error(", ".join(e.message for e in dataset.report.errors.values()))
    report = run(dataset, args.root, args.seed).evaluation
    print(report.model_dump_json(indent=2))
    a, b = report.overall.campaign_auditor, report.overall.largest_jump_baseline
    if not (a.f1 > b.f1 and a.roc_auc > b.roc_auc):
        raise SystemExit("Overall F1 and ROC-AUC did not both exceed the largest-jump baseline.")


if __name__ == "__main__":
    main()
