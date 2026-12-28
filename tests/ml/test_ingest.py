import csv
import io
import json
import subprocess
import sys
from collections import Counter
from datetime import timedelta

import pytest

from ml_engine.data.ingest import read_csv, validate_csv
from ml_engine.data.splits import Split, SplitGuard
from ml_engine.data.synthetic_benchmark import (
    ARCHETYPES,
    END,
    START,
    generate_benchmark,
    generate_csv,
)


def test_quality_thresholds_and_creator_ids(competition_format_csv):
    original = competition_format_csv
    assert validate_csv(original).valid
    missing_creator = b"\n".join(
        line.replace(b"c299,Fixture 299,", b"c298,Fixture 298,").replace(b",item ", b",extra ")
        if line.startswith(b"c299,")
        else line
        for line in original.splitlines()
    )
    report = validate_csv(missing_creator)
    assert "300" in report.errors["minimum_creators"].message
    assert report.unique_creators == 299
    assert set(report.errors) == {"minimum_creators"}

    one_short = original.splitlines(keepends=True)
    removed = one_short.pop()
    result = read_csv(b"".join(one_short) + one_short[1])
    assert result.report.noncompliant_creators == {"c299": 39}
    assert "40" in result.report.errors["posts_per_creator"].message
    assert "12,000" in result.report.errors["minimum_posts"].message
    assert result.report.total_posts == 11999 and result.report.duplicates_removed == 1
    assert result.rows == () and result.dataset_id is None

    redistributed = b"".join(one_short) + removed.replace(
        b"c299,Fixture 299,", b"c0,Fixture 0,"
    ).replace(b"item 0", b"another item")
    report = validate_csv(redistributed)
    assert report.total_posts == 12000 and set(report.errors) == {"posts_per_creator"}


def test_calendar_months_not_fixed_365_days(competition_format_csv):
    short = competition_format_csv.replace(b"2024-01-01", b"2024-01-02")
    report = validate_csv(short)
    assert set(report.errors) == {"minimum_span"}
    assert "12 calendar months" in report.errors["minimum_span"].message


def test_creator_with_no_valid_metrics_still_flagged(competition_format_csv):
    header = competition_format_csv.splitlines()[0]
    report = validate_csv(header + b"\na,A,2024-01-01,first,-1,0\n")
    assert report.noncompliant_creators == {"a": 0}


def test_normalization_dedup_and_no_future_backfill(competition_format_csv):
    baseline = read_csv(competition_format_csv)
    head, *rows = competition_format_csv.splitlines()
    duplicate = rows[0].replace(b"2024-01-01", b"2024-01-01T03:00:00+03:00")
    reordered = b"\xef\xbb\xbf" + b"\r\n".join([head, duplicate, *reversed(rows)])
    second = read_csv(reordered)
    assert second.report.valid and second.report.duplicates_removed == 1
    assert second.dataset_id == baseline.dataset_id
    assert all(r.record.data_source_type == "BENCHMARK_CSV" for r in second.rows)
    conflict = read_csv(competition_format_csv + duplicate.replace(b",0,10", b",1,10"))
    assert "conflicting_duplicate" in conflict.report.errors
    assert not conflict.rows

    future = read_csv(
        competition_format_csv.replace(b"2025-01-01,item 0,0,10", b"2025-01-01,item 0,500,700")
    )
    assert future.dataset_id != baseline.dataset_id

    def train(dataset):
        return SplitGuard.training_rows(r for r in dataset.rows if r.split == Split.TRAIN)

    assert train(future) == train(baseline)


@pytest.mark.parametrize(
    ("record", "issue"),
    [
        ("c1,,2024-01-01,abc,1,3", "missing_creator_name"),
        ("c1,A,2024-01-01, ,1,3", "missing_caption"),
        ("c1,A,2023-02-29,abc,1,3", "invalid_date"),
        ("c1,A,2024-01-01,abc,-1,3", "invalid_performance"),
        ("c1,A,2024-01-01,abc,NaN,-3", "invalid_followers"),
        ("c1,A,2024-01-01,abc,3,9223372036854775808", "invalid_followers"),
        ("c1,A,2024-01-01,abc,3", "column_count"),
        ("DEMO_SEED:001,A,2024-01-01,abc,3,99", "source_mismatch"),
    ],
)
def test_bad_rows_have_line_numbers(competition_format_csv, record, issue):
    report = validate_csv(competition_format_csv.splitlines()[0] + b"\n" + record.encode())
    assert not report.valid
    assert report.errors[issue].sample_lines == [2]


def test_bad_headers_and_provenance(competition_format_csv):
    assert "missing_columns" in validate_csv(b"creator_id,date\n").errors
    assert "malformed_csv" in validate_csv(b"\xff").errors
    header = competition_format_csv.splitlines()[0] + b",data_source_type\n"
    for source in (b"OAUTH_VERIFIED", b"DEMO_SEED"):
        assert (
            "source_mismatch" in validate_csv(header + b"1,A,2025-01-01,abc,1,3," + source).errors
        )


def test_demo_generator_is_deterministic_valid_and_offline(tmp_path):
    path = generate_benchmark(tmp_path / "demo.csv")
    data = path.read_bytes()
    assert data == generate_csv() == generate_benchmark(path).read_bytes()
    with pytest.raises(FileExistsError):
        generate_benchmark(path, seed=100)
    demo = read_csv(data, demo=True)
    assert demo.report.valid and "source_mismatch" in validate_csv(data).errors
    assert demo.report.unique_creators == 320 and demo.report.total_posts == 16800
    assert (demo.rows[0].published_at, demo.rows[-1].published_at) == (START, END)
    assert all(r.record.data_source_type == "DEMO_SEED" for r in demo.rows)
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    counts = Counter(row["creator_id"] for row in rows)
    assert (min(counts.values()), max(counts.values())) == (45, 60)
    assert {row["archetype"] for row in rows} == set(ARCHETYPES)
    assert len({row["topic"] for row in rows}) == 72
    assert set(demo.report.split_counts) == {"TRAIN", "TUNING", "FINAL_TEST"}
    assert all(demo.report.split_counts.values())
    assert all(
        r.published_at < END - timedelta(days=112) for r in demo.rows if r.split == Split.TRAIN
    )


def test_cli_reports_validation_failure(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_bytes(b"date,caption\n")
    run = subprocess.run(
        [sys.executable, "-m", "ml_engine.data.ingest", "validate", str(path)],
        capture_output=True,
        check=False,
    )
    assert run.returncode == 1 and "missing_columns" in json.loads(run.stdout)["report"]["errors"]
