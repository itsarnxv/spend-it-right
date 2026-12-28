"""Transactional import for trusted local operators and authenticated administrators."""

from dataclasses import asdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import SecurityAuditLog, Source
from backend.app.models.benchmarks import BenchmarkDataset, BenchmarkPost
from ml_engine.data.ingest import Dataset
from ml_engine.data.splits import Record, Split, SplitGuard, SplitRow


async def persist(db: AsyncSession, dataset: Dataset, *, actor_id: UUID | None = None) -> dict:
    """Caller owns the transaction. The unique snapshot key serializes concurrent retries."""
    if (
        not dataset.report.valid
        or not dataset.dataset_id
        or not dataset.rows
        or dataset.report.data_source_type != Source.BENCHMARK_CSV
        or any(r.record.data_source_type != Source.BENCHMARK_CSV for r in dataset.rows)
    ):
        raise ValueError("Only validated BENCHMARK_CSV snapshots may be stored")
    key = dataset.dataset_id
    created = await db.scalar(
        insert(BenchmarkDataset)
        .values(id=key, t_end=dataset.rows[0].t_end)
        .on_conflict_do_nothing(index_elements=["id"])
        .returning(BenchmarkDataset.id)
    )
    if not created:
        return {"inserted_posts": 0, "already_imported": True}

    for start in range(0, len(dataset.rows), 1000):
        chunk = dataset.rows[start : start + 1000]
        values = [
            {**asdict(item.record), "position": pos, "t_end": item.t_end, "dataset_id": key}
            for pos, item in enumerate(chunk, start)
        ]
        await db.execute(insert(BenchmarkPost), values)
    db.add(
        SecurityAuditLog(
            actor_id=actor_id,
            action="benchmark.imported",
            resource_type="benchmark_dataset",
            metadata_json={"dataset_id": key, "posts": len(dataset.rows)},
        )
    )
    return {"inserted_posts": len(dataset.rows), "already_imported": False}


async def load_training_rows(db: AsyncSession, dataset_id: str) -> tuple[Record, ...]:
    """Filter at the database boundary, then recheck the timestamps before exposing records."""
    posts = await db.scalars(
        select(BenchmarkPost)
        .where(BenchmarkPost.dataset_id == dataset_id, BenchmarkPost.split == Split.TRAIN)
        .order_by(BenchmarkPost.position)
    )
    return SplitGuard.training_rows(
        SplitRow(
            Record(
                p.creator_id,
                p.creator_name,
                p.published_at,
                p.caption,
                p.performance,
                p.followers,
                p.data_source_type,
            ),
            p.t_end,
        )
        for p in posts
    )
