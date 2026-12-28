"""Local, operator-only import of public ad snapshots or verified tracking records."""

import argparse
import asyncio
import json
from pathlib import Path

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.config import Settings
from backend.app.models import Post, Source
from backend.app.models.intelligence import CampaignEvent
from backend.app.models.scoping import scoped_session
from backend.app.services.ad_intelligence import import_snapshot
from backend.app.services.ripple_detector import Observation


async def import_events(db, rows):
    events = TypeAdapter(list[Observation]).validate_python(rows)
    for event in events:
        published = await db.scalar(
            select(Post.published_at).where(
                Post.id == event.post_id, Post.data_source_type == Source.OAUTH_VERIFIED
            )
        )
        if (
            not published
            or event.occurred_at < published
            or (event.predicted_at and event.predicted_at >= published)
        ):
            raise ValueError("Expected a verified post and chronological tracking data")
        await db.execute(
            insert(CampaignEvent)
            .values(
                event_id=event.event_id,
                post_id=event.post_id,
                occurred_at=event.occurred_at,
                payload=event.model_dump(
                    mode="json", exclude={"event_id", "post_id", "occurred_at"}
                ),
            )
            .on_conflict_do_nothing(index_elements=["event_id"])
        )


async def run(source, rows):
    engine = create_async_engine(Settings().database_url, hide_parameters=True)
    try:
        async with scoped_session(engine, Source.OAUTH_VERIFIED) as db, db.begin():
            await (import_events if source == "events" else import_snapshot)(db, rows)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["ads", "events"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        asyncio.run(run(args.source, json.loads(args.file.read_text(encoding="utf-8"))))
    except ValueError:
        parser.error("Invalid import. Check the schema, source and timestamps.")
