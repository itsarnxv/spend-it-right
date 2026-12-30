import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal

from asyncpg import PostgresError
from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

router = APIRouter()
Check = Literal["ok", "unavailable"]


async def liveness() -> dict[str, str]:
    return {"status": "ok"}


class Health(BaseModel):
    status: Literal["healthy", "degraded"]
    postgres: Check
    redis: Check


async def check_postgres(engine: AsyncEngine) -> bool:
    async with engine.connect() as connection:
        return await connection.scalar(text("SELECT 1")) == 1


async def probe(check: Callable[[], Awaitable[bool]]) -> Check:
    try:
        async with asyncio.timeout(3):
            return "ok" if await check() else "unavailable"
    except (OSError, SQLAlchemyError, PostgresError, RedisError):
        return "unavailable"


@router.get("/health", responses={503: {"model": Health, "description": "Dependency unavailable"}})
async def health(request: Request, response: Response) -> Health:
    redis: Redis = request.state.redis
    postgres_status, redis_status = await asyncio.gather(
        probe(lambda: check_postgres(request.state.db)), probe(redis.ping)
    )
    healthy = postgres_status == redis_status == "ok"
    response.headers["Cache-Control"] = "no-store"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Health(
        status="healthy" if healthy else "degraded",
        postgres=postgres_status,
        redis=redis_status,
    )
