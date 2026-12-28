import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.models import CreatorProfile, Platform, Post, Role, Source, User
from backend.app.models.scoping import scoped_session


@pytest.mark.integration
def test_demo_isolation(migrated_url):
    async def exercise():
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with scoped_session(engine, Source.DEMO_SEED) as db:
                user = User(
                    email=f"{uuid4().hex}@example.com",
                    role=Role.INFLUENCER,
                    password_hash="!",
                    is_active=False,
                )
                db.add(user)
                await db.flush()
                db.add(CreatorProfile(id=user.id))
                await db.flush()
                demo = Post(
                    creator_id=user.id,
                    platform=Platform.INSTAGRAM,
                    external_post_id=str(uuid4()),
                    published_at=datetime.now(UTC),
                    media_format="demo",
                    data_source_type=Source.DEMO_SEED,
                )
                db.add(demo)
                await db.commit()
                assert await db.scalar(select(Post).where(Post.id == demo.id)) is demo
                with pytest.raises(ValueError):
                    await db.execute(update(Post).values(caption="changed"))
            for source in (Source.BENCHMARK_CSV, Source.OAUTH_VERIFIED):
                async with scoped_session(engine, source) as db:
                    assert await db.get(Post, demo.id) is None
                    assert await db.scalar(select(Post.id).where(Post.id == demo.id)) is None
                    demo.caption = "changed"
                    db.add(demo)
                    with pytest.raises(ValueError):
                        await db.flush()
                    db.expunge(demo)
        finally:
            await engine.dispose()

    asyncio.run(exercise())
