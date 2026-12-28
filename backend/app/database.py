from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase

DEMO_DATABASE = "spend_it_right_demo"


class Base(DeclarativeBase):
    """Shared metadata for application tables and Alembic."""


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    from backend.app.models import Source
    from backend.app.models.scoping import scoped_session

    engine = request.state.db
    source = Source.DEMO_SEED if engine.url.database == DEMO_DATABASE else Source.OAUTH_VERIFIED
    async with scoped_session(engine, source) as session:
        yield session


DB = Annotated[AsyncSession, Depends(get_db)]
