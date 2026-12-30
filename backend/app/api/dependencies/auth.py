from fastapi import HTTPException, Request
from redis.exceptions import RedisError

from backend.app.services.authentication.sessions import client_ip


async def throttle(request: Request) -> None:
    """Fixed windows per route and IP. Never trust forwarded IP headers here."""
    route = request.scope["route"].name
    budget = {
        "login": 20,
        "google_login": 20,
        "google_link": 10,
        "google_challenge": 60,
        "register": 15,
        "forgot_password": 5,
        "setup_totp": 5,
        "verify_totp": 8,
        "secure_change": 8,
        "invite": 15,
        "refresh": 60,
    }.get(route)
    if not budget:
        return
    # Test databases and development each have their own Redis namespace.
    key = f"sir:auth:{request.state.db.url.database}:{route}:{client_ip(request)}"
    try:
        async with request.state.redis.pipeline() as pipe:
            count, _ = await pipe.incr(key).expire(key, 60, nx=True).execute()
    except RedisError:
        raise HTTPException(503, "Authentication temporarily unavailable") from None
    if count > budget:
        raise HTTPException(429, "Try again later", headers={"Retry-After": "60"})


async def empty_body(request: Request) -> None:
    if await request.body():
        raise HTTPException(422, "No request body expected")


async def same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin in request.state.allowed_origins:
        return
    if (origin and origin != str(request.base_url).rstrip("/")) or (
        request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise HTTPException(403, "Cross-origin request denied")
