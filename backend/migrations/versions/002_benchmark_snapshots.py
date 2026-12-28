"""Isolated competition snapshots

Revision ID: 002_benchmark_snapshots
Revises: 001_core_schema
Create Date: 2026-12-25 00:05:29.481764
"""

import sqlalchemy as sa
from alembic import op

revision = "002_benchmark_snapshots"
down_revision = "001_core_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "benchmark_datasets",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("t_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "data_source_type", sa.String(length=16), server_default="BENCHMARK_CSV", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("data_source_type = 'BENCHMARK_CSV'", name="benchmark_dataset_only"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "t_end"),
    )
    op.create_table(
        "benchmark_posts",
        sa.Column("dataset_id", sa.String(length=64), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("creator_id", sa.String(length=255), nullable=False),
        sa.Column("creator_name", sa.String(length=255), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("caption", sa.String(), nullable=False),
        sa.Column("performance", sa.BigInteger(), nullable=False),
        sa.Column("followers", sa.BigInteger(), nullable=False),
        sa.Column(
            "data_source_type", sa.String(length=16), server_default="BENCHMARK_CSV", nullable=False
        ),
        sa.Column("t_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "split",
            sa.String(length=10),
            sa.Computed(
                "CASE WHEN t_end - published_at <= interval '56 days' THEN 'FINAL_TEST' "
                "WHEN t_end - published_at <= interval '112 days' THEN 'TUNING' ELSE 'TRAIN' END",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.CheckConstraint("data_source_type = 'BENCHMARK_CSV'", name="benchmark_post_only"),
        sa.CheckConstraint("performance >= 0 AND followers >= 0", name="benchmark_counts"),
        sa.CheckConstraint("published_at <= t_end", name="benchmark_time"),
        sa.ForeignKeyConstraint(
            ["dataset_id", "t_end"],
            ["benchmark_datasets.id", "benchmark_datasets.t_end"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("dataset_id", "position"),
    )
    op.create_index(
        "ix_benchmark_split_time",
        "benchmark_posts",
        ["dataset_id", "split", "published_at"],
        unique=False,
    )
    # Neither an edited timestamp nor a moved cutoff may relabel a stored observation.
    op.execute("""
        CREATE FUNCTION reject_benchmark_update() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Benchmark snapshots cannot be edited. Import a new snapshot.';
        END;
        $$
    """)
    for table in ("benchmark_datasets", "benchmark_posts"):
        op.execute(
            f"CREATE TRIGGER freeze_snapshot BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_benchmark_update()"
        )


def downgrade() -> None:
    op.drop_index("ix_benchmark_split_time", table_name="benchmark_posts")
    op.drop_table("benchmark_posts")
    op.drop_table("benchmark_datasets")
    op.execute("DROP FUNCTION reject_benchmark_update()")
