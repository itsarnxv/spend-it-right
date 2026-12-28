"""Competition snapshots have no login, OAuth identity or inferred platform."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class BenchmarkDataset(Base):
    __tablename__ = "benchmark_datasets"
    __table_args__ = (
        sa.UniqueConstraint("id", "t_end"),
        sa.CheckConstraint("data_source_type = 'BENCHMARK_CSV'", name="benchmark_dataset_only"),
    )
    id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    t_end: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    data_source_type: Mapped[str] = mapped_column(sa.String(16), server_default="BENCHMARK_CSV")
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class BenchmarkPost(Base):
    __tablename__ = "benchmark_posts"
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["dataset_id", "t_end"],
            ["benchmark_datasets.id", "benchmark_datasets.t_end"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("data_source_type = 'BENCHMARK_CSV'", name="benchmark_post_only"),
        sa.CheckConstraint("performance >= 0 AND followers >= 0", name="benchmark_counts"),
        sa.CheckConstraint("published_at <= t_end", name="benchmark_time"),
        sa.Index("ix_benchmark_split_time", "dataset_id", "split", "published_at"),
    )
    dataset_id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    creator_id: Mapped[str] = mapped_column(sa.String(255))
    creator_name: Mapped[str] = mapped_column(sa.String(255))
    published_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    caption: Mapped[str]
    performance: Mapped[int] = mapped_column(sa.BigInteger)
    followers: Mapped[int] = mapped_column(sa.BigInteger)
    data_source_type: Mapped[str] = mapped_column(sa.String(16), server_default="BENCHMARK_CSV")
    t_end: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    split: Mapped[str] = mapped_column(
        sa.String(10),
        sa.Computed(
            "CASE WHEN t_end - published_at <= interval '56 days' THEN 'FINAL_TEST' "
            "WHEN t_end - published_at <= interval '112 days' THEN 'TUNING' ELSE 'TRAIN' END",
            persisted=True,
        ),
    )
