from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import create_async_engine

from .api.v1.admin.benchmarks import router as benchmark_router
from .api.v1.agency import router as agency_router
from .api.v1.authentication.routes import router as auth_router
from .api.v1.campaign_auditor import router as campaign_auditor_router
from .api.v1.campaigns.analytics import router as analytics_router
from .api.v1.campaigns.routes import router as campaigns_router
from .api.v1.copilot import router as copilot_router
from .api.v1.influencer_intel import router as influencer_intel_router
from .api.v1.intelligence import router as intelligence_router
from .api.v1.marketplace import router as marketplace_router
from .api.v1.operations import router as operations
from .api.v1.overview import router as overview_router
from .api.v1.planner import router as planner_router
from .api.v1.privacy import router as privacy_router
from .api.v1.settings import router as settings_router
from .api.v1.social import router as social_router
from .api.v1.tracking import router as tracking_router
from .api.v1.trend_scout import router as trend_scout_router
from .api.v1.trustgate import router as trustgate_router
from .api.v1.users.routes import router as users_router
from .config import SecuritySettings, Settings
from .health import router
from .services.authentication.email import DisabledEmail, EmailAdapter


def create_app(settings: Settings | None = None, *, email: EmailAdapter | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        config = settings or Settings()
        security = SecuritySettings()
        engine = create_async_engine(config.database_url, pool_pre_ping=True, hide_parameters=True)
        try:
            async with Redis.from_url(config.redis_url) as redis:
                yield {
                    "db": engine,
                    "redis": redis,
                    "security": security,
                    "email": email or DisabledEmail(),
                }
        finally:
            await engine.dispose()

    api = FastAPI(title="Spend It Right", version="0.1.0", lifespan=lifespan)
    api.include_router(router, prefix="/api/v1")
    api.include_router(copilot_router, prefix="/api/v1")
    api.include_router(auth_router, prefix="/api/v1")
    api.include_router(users_router, prefix="/api/v1")
    api.include_router(benchmark_router, prefix="/api/v1")
    api.include_router(trend_scout_router, prefix="/api/v1")
    api.include_router(influencer_intel_router, prefix="/api/v1")
    api.include_router(campaign_auditor_router, prefix="/api/v1")
    api.include_router(planner_router, prefix="/api/v1")
    api.include_router(intelligence_router, prefix="/api/v1")
    api.include_router(trustgate_router, prefix="/api/v1")
    api.include_router(marketplace_router, prefix="/api/v1")
    api.include_router(agency_router, prefix="/api/v1")
    api.include_router(social_router, prefix="/api/v1")
    api.include_router(privacy_router, prefix="/api/v1")
    api.include_router(campaigns_router, prefix="/api/v1")
    api.include_router(analytics_router, prefix="/api/v1")
    api.include_router(tracking_router)
    api.include_router(overview_router, prefix="/api/v1")
    api.include_router(operations, prefix="/api/v1")
    api.include_router(settings_router, prefix="/api/v1")

    @api.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request bodies or untrusted field names in validation errors.
        if (
            request.url.path == "/api/v1/auth/register"
            and isinstance(exc.body, dict)
            and isinstance(exc.body.get("role"), str)
            and exc.body["role"].strip().upper() == "ADMIN"
        ):
            return JSONResponse(
                {"detail": "Administrators must be provisioned by CLI"}, status_code=403
            )
        return JSONResponse({"detail": "Invalid request"}, status_code=422)

    @api.middleware("http")
    async def no_store(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    return api


app = create_app()
