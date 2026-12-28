from typing import Any

from arq import cron
from arq.connections import RedisSettings
from pydantic_settings import BaseSettings, SettingsConfigDict

from workers.tasks.intelligence_cycle import intelligence_cycle
from workers.tasks.social_sync import schedule_social_sync, social_sync


class QueueSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    redis_url: str


async def check_stream(ctx: dict[str, Any]) -> int:
    """Read the diagnostic stream length without adding or acknowledging events."""
    return await ctx["redis"].xlen("sir:infra:diagnostics")


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(QueueSettings().redis_url)
    queue_name = "sir:infra:jobs"
    functions = [check_stream, intelligence_cycle, social_sync, schedule_social_sync]
    cron_jobs = [
        cron(intelligence_cycle, minute={0, 15, 30, 45}, unique=True),
        cron(schedule_social_sync, minute=set(range(0, 60, 5)), unique=True),
    ]
    on_startup = check_stream
