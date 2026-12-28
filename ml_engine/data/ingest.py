"""Validate competition files locally or persist a complete, immutable snapshot."""

import argparse
import asyncio
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from ml_engine.data.splits import Record, Source, Split, SplitRow, partition

COLUMNS = ("creator_id", "creator_name", "date", "caption", "performance", "followers")
MAX_BYTES = 32 * 1024 * 1024
MAX_ROWS = 150_000
MIN_CREATORS = 300
MIN_POSTS = 12_000
MIN_PER_CREATOR = 40
DATE = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?)?"
)


@dataclass
class Issue:
    code: str
    message: str
    count: int = 0
    sample_lines: list[int] = field(default_factory=list)


@dataclass
class ValidationReport:
    data_source_type: Source
    input_rows: int = 0
    total_posts: int = 0
    unique_creators: int = 0
    duplicates_removed: int = 0
    noncompliant_creators: dict[str, int] = field(default_factory=dict)
    start: str | None = None
    t_end: str | None = None
    split_counts: dict[str, int] = field(default_factory=dict)
    errors: dict[str, Issue] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return not self.errors

    def error(self, code: str, message: str, line: int | None = None):
        issue = self.errors.setdefault(code, Issue(code, message))
        issue.count += 1
        if line is not None and len(issue.sample_lines) < 10:
            issue.sample_lines.append(line)

    def to_dict(self) -> dict:
        return {**asdict(self), "valid": self.valid}


@dataclass(frozen=True, slots=True)
class Dataset:
    report: ValidationReport
    rows: tuple[SplitRow, ...] = ()
    dataset_id: str | None = None


def _publication(value: str) -> datetime:
    if not DATE.fullmatch(value):
        raise ValueError("Expected ISO date")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _metric(value: str) -> int:
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise ValueError("Expected non-negative integer")
    number = int(value)
    if number > 2**63 - 1:
        raise ValueError("Outside BIGINT range")
    return number


def _parse(fields: dict[str, str], line: int, report: ValidationReport) -> Record | None:
    failed = False
    for name in COLUMNS:
        if not fields[name]:
            report.error(f"missing_{name}", f"Provide a nonempty {name} on every row.", line)
            failed = True
    if failed:
        return None
    if any("\x00" in value for value in fields.values()):
        report.error("null_byte", "Remove embedded NUL characters.", line)
        return None
    if len(fields["creator_id"]) > 255 or len(fields["creator_name"]) > 255:
        report.error("creator_length", "Creator names and IDs must fit in 255 characters.", line)
        return None
    expected = report.data_source_type
    if fields.get("data_source_type", expected) != expected or (
        fields["creator_id"].casefold().startswith("demo_seed:") != (expected == "DEMO_SEED")
    ):
        report.error(
            "source_mismatch", f"Only {expected} records are permitted in this file.", line
        )
        return None
    try:
        published = _publication(fields["date"])
    except (ValueError, OverflowError):
        report.error("invalid_date", "Use YYYY-MM-DD or an ISO 8601 publication timestamp.", line)
        failed = True
    values = {}
    for name in ("performance", "followers"):
        try:
            values[name] = _metric(fields[name])
        except ValueError:
            report.error(f"invalid_{name}", f"{name} must be a non-negative 64-bit integer.", line)
            failed = True
    if failed:
        return None
    return Record(
        fields["creator_id"],
        fields["creator_name"],
        published,
        fields["caption"],
        values["performance"],
        values["followers"],
        expected,
    )


def _collect(text: str, report: ValidationReport) -> list[Record]:
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = [s.strip() for s in next(reader, [])]
    required = set(COLUMNS)
    allowed = required | {"data_source_type"}
    if report.data_source_type == "DEMO_SEED":
        required.add("data_source_type")
        allowed.update(("topic", "archetype"))
    missing = sorted(required - set(header))
    if missing:
        report.error("missing_columns", "Add required columns: " + ", ".join(missing))
    if report.data_source_type == "BENCHMARK_CSV" and {
        "topic",
        "archetype",
        "data_source_type",
    } <= set(header):
        report.error("source_mismatch", "Demo files are offline only. Use validate --demo.")
    elif len(set(header)) != len(header) or set(header) - allowed:
        report.error("unexpected_columns", "Remove duplicate or unsupported columns.")
    if not report.valid:
        return []
    records: dict[tuple[str, datetime, str], Record] = {}
    for cells in reader:
        if not cells:
            continue
        report.input_rows += 1
        if report.input_rows > MAX_ROWS:
            report.error("row_limit", f"Provide no more than {MAX_ROWS:,} rows.")
            break
        if len(cells) != len(header):
            report.error(
                "column_count", "Match the number of fields to the CSV header.", reader.line_num
            )
            continue
        fields = dict(zip(header, (cell.strip() for cell in cells), strict=True))
        # Include identifiable creators even if all of their posts fail row validation.
        creator = fields["creator_id"]
        if 0 < len(creator) <= 255 and "\x00" not in creator:
            report.noncompliant_creators.setdefault(creator, 0)
        row = _parse(fields, reader.line_num, report)
        if row is None:
            continue
        key = row.creator_id, row.published_at, row.caption
        previous = records.get(key)
        if previous is None:
            records[key] = row
        elif previous == row:
            report.duplicates_removed += 1
        else:
            # Choosing newer or higher metrics could leak information into a prior date.
            report.error(
                "conflicting_duplicate",
                "Resolve different names or metrics for the same creator, date and caption.",
                reader.line_num,
            )
    return sorted(records.values(), key=lambda r: (r.published_at, r.creator_id, r.caption))


def _quality(rows: list[Record], report: ValidationReport):
    counts = Counter(r.creator_id for r in rows)
    report.total_posts = len(rows)
    report.unique_creators = len(counts)
    report.noncompliant_creators = {
        creator: counts[creator]
        for creator in sorted(report.noncompliant_creators)
        if counts[creator] < MIN_PER_CREATOR
    }
    if len(counts) < MIN_CREATORS:
        report.error(
            "minimum_creators", f"Need {MIN_CREATORS} unique creators. Found {len(counts)}."
        )
    if report.noncompliant_creators:
        report.error(
            "posts_per_creator",
            f"Need {MIN_PER_CREATOR} posts per creator. See noncompliant_creators for counts.",
        )
    if len(rows) < MIN_POSTS:
        report.error("minimum_posts", f"Need {MIN_POSTS:,} unique posts. Found {len(rows):,}.")
    if not rows:
        report.error("minimum_span", "Need at least 12 calendar months of publication dates.")
        return
    start, end = rows[0].published_at, rows[-1].published_at
    report.start, report.t_end = start.isoformat(), end.isoformat()
    # A leap-day anniversary falls on February 28 in the following year.
    if start.year == 9999 or end < start.replace(
        year=start.year + 1, day=28 if (start.month, start.day) == (2, 29) else start.day
    ):
        report.error(
            "minimum_span", "Need at least 12 calendar months from first to last publication."
        )


def _identity(rows: list[Record]) -> str:
    digest = hashlib.sha256()
    for row in rows:
        # Length-independent framing, stable across CSV quoting, row order and time zones.
        data = [
            row.data_source_type,
            row.creator_id,
            row.creator_name,
            row.published_at.isoformat(),
            row.caption,
            row.performance,
            row.followers,
        ]
        digest.update((json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
    return digest.hexdigest()


def read_csv(source: Path | str | bytes, *, demo: bool = False) -> Dataset:
    report = ValidationReport("DEMO_SEED" if demo else "BENCHMARK_CSV")
    if isinstance(source, bytes):
        raw = source
    else:
        with Path(source).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        report.error("size_limit", "CSV exceeds the 32 MiB limit.")
        return Dataset(report)
    try:
        rows = _collect(raw.decode("utf-8-sig"), report)
    except (UnicodeDecodeError, csv.Error):
        report.error("malformed_csv", "Use UTF-8, valid CSV quoting and fields under 128 KiB.")
        return Dataset(report)
    _quality(rows, report)
    if not report.valid:
        return Dataset(report)
    labelled = partition(rows)
    counts = Counter(row.split for row in labelled)
    report.split_counts = {split.value: counts[split] for split in Split}
    return Dataset(report, labelled, _identity(rows))


def validate_csv(source: Path | str | bytes, *, demo: bool = False) -> ValidationReport:
    return read_csv(source, demo=demo).report


async def _save(dataset: Dataset) -> dict:
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from backend.app.config import Settings
    from backend.app.services.benchmarks import persist

    engine = create_async_engine(Settings().database_url, hide_parameters=True)
    try:
        async with AsyncSession(engine) as db, db.begin():
            return await persist(db, dataset)
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    validate = commands.add_parser("validate", help="Offline quality and temporal checks")
    validate.add_argument(
        "--demo", action="store_true", help="Validate tagged DEMO_SEED files only"
    )
    validate.add_argument("csv", type=Path)
    commands.add_parser("import", help="Validate and import a competition file").add_argument(
        "csv", type=Path
    )
    args = parser.parse_args()
    try:
        dataset = read_csv(args.csv, demo=getattr(args, "demo", False))
    except OSError:
        parser.error("Cannot read CSV file")
    result = {"report": dataset.report.to_dict(), "dataset_id": dataset.dataset_id}
    if args.action == "import" and dataset.report.valid:
        result.update(asyncio.run(_save(dataset)))
    print(json.dumps(result, indent=2))
    return 0 if dataset.report.valid else 1


if __name__ == "__main__":
    sys.exit(main())
