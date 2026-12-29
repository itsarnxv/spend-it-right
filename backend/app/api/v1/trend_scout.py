"""Read-only, source-specific views of the last successfully published run."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError

from backend.app.core.permissions import Current, require_roles
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.models import Role
from backend.app.services.showcase import enrich
from ml_engine.agents.trend_scout.schemas import (
    Detail,
    Evaluation,
    Metadata,
    Snapshot,
    Top,
    TopicDetail,
)
from ml_engine.data.splits import Source

router = APIRouter(prefix="/agents/trend-scout/trends", tags=["Trend Scout"])
REPORTS = Path(__file__).resolve().parents[4] / "artifacts" / "trend_scout"
admin_only = require_roles([Role.ADMIN])


async def authorized_source(actor: Current, source: Source = "DEMO_SEED") -> Source:
    if source == "BENCHMARK_CSV":
        await admin_only(actor)
    return source


def load_snapshot(source: Annotated[Source, Depends(authorized_source)]) -> Snapshot:
    try:
        data = Snapshot.model_validate_json((REPORTS / f"{source}.json").read_bytes())
    except (OSError, ValidationError):
        raise HTTPException(503, "Trend Scout snapshot unavailable for this source") from None
    if data.metadata.data_source_type != source:
        raise HTTPException(503, "Inconsistent Trend Scout snapshot")
    return data


async def workspace_report(db: DB, data: Annotated[Snapshot, Depends(load_snapshot)]) -> Snapshot:
    await enrich(db, data)
    return data


Report = Annotated[Snapshot, Depends(workspace_report)]


class Catalog(Metadata):
    topics: list[TopicDetail]


@router.get("/catalog")
def catalog(data: Report) -> Catalog:
    """One atomic snapshot for all topic searches and comparisons, excluding evaluation results."""
    return Catalog(**data.metadata.model_dump(), topics=data.topics)


@router.get("/top")
def top(data: Report) -> Top:
    """Up to ten eligible topics with positive predicted growth, in descending order."""
    topics = [t for t in data.topics if t.eligible and t.growth_delta > 0][:10]
    return Top(**data.metadata.model_dump(), topics=topics)


@router.get("/evaluation", dependencies=[screen(23)])
def evaluation(data: Report) -> Evaluation:
    return data.evaluation


@router.get("/{topic_id}")
def detail(topic_id: int, data: Report) -> Detail:
    for topic in data.topics:
        if topic.topic_id == topic_id:
            return Detail(**data.metadata.model_dump(), topic=topic)
    raise HTTPException(404, "Unknown topic")
