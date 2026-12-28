"""Time-only partitioning. Only the unsplit, complete input defines the cutoffs."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Literal, Protocol, TypeVar


class Split(StrEnum):
    TRAIN = "TRAIN"
    TUNING = "TUNING"
    FINAL_TEST = "FINAL_TEST"


class DataLeakageError(ValueError):
    """The proposed training inputs violate a source or time boundary."""


Source = Literal["BENCHMARK_CSV", "DEMO_SEED"]
WINDOW = timedelta(days=56)


@dataclass(frozen=True, slots=True)
class Record:
    creator_id: str
    creator_name: str
    published_at: datetime
    caption: str
    performance: int
    followers: int
    data_source_type: Source

    def __post_init__(self):
        if self.published_at.utcoffset() is None:
            raise ValueError("Publication timestamps must have a timezone")
        object.__setattr__(self, "published_at", self.published_at.astimezone(UTC))
        if self.data_source_type not in ("BENCHMARK_CSV", "DEMO_SEED"):
            raise ValueError("Unsupported offline source")


@dataclass(frozen=True, slots=True)
class SplitRow:
    record: Record
    t_end: datetime

    @property
    def published_at(self) -> datetime:
        return self.record.published_at

    @property
    def split(self) -> Split:
        age = self.t_end - self.published_at
        if age < timedelta(0):
            raise DataLeakageError("Row exceeds dataset end")
        if age <= WINDOW:
            return Split.FINAL_TEST
        if age <= 2 * WINDOW:
            return Split.TUNING
        return Split.TRAIN


def partition(records: Iterable[Record]) -> tuple[SplitRow, ...]:
    """Compute one end for the entire dataset, never per creator or batch."""
    rows = tuple(records)
    if not rows:
        raise ValueError("Cannot partition an empty dataset")
    if any(not isinstance(row, Record) for row in rows):
        raise DataLeakageError("Only original records may be partitioned")
    if len({row.data_source_type for row in rows}) != 1:
        raise DataLeakageError("Cannot partition multiple sources together")
    end = max(row.published_at for row in rows)
    return tuple(SplitRow(row, end) for row in rows)


T = TypeVar("T", covariant=True)


class Estimator(Protocol[T]):
    def fit(self, rows: tuple[Record, ...], /) -> T: ...


class SplitGuard:
    """Validate the whole batch before allowing a trainer to see any input."""

    def __init__(self, estimator: Estimator):
        self.estimator = estimator

    @staticmethod
    def training_rows(rows: Iterable[SplitRow]) -> tuple[Record, ...]:
        batch = tuple(rows)
        if not batch:
            raise ValueError("Training requires at least one row")
        for row in batch:
            if not isinstance(row, SplitRow):
                raise DataLeakageError("Unlabelled rows are forbidden in fit()")
            if row.split != Split.TRAIN:
                raise DataLeakageError(f"{row.split.value} is forbidden in fit()")
        if len({(row.t_end, row.record.data_source_type) for row in batch}) != 1:
            raise DataLeakageError("Mixed dataset cutoffs or sources in fit()")
        # Cutoffs describe the full corpus and must not become training features.
        return tuple(row.record for row in batch)

    def fit(self, rows: Iterable[SplitRow]):
        return self.estimator.fit(self.training_rows(rows))
