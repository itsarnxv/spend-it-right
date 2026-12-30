import ssl
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase

DEMO_DATABASE = "spend_it_right_demo"


def database_engine(url, **kwargs):
    target = make_url(url)
    options = {}
    if (target.host or "").endswith(".neon.tech"):
        # Use the OS trust store instead of requiring ~/.postgresql/root.crt.
        options = {"ssl": ssl.create_default_context(), "timeout": 20}
        if "-pooler." in target.host:
            options["statement_cache_size"] = 0
    return create_async_engine(
        target, connect_args=options, hide_parameters=True, pool_pre_ping=True, **kwargs
    )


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
