import hashlib
import json
import secrets
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select

from backend.app import connectors
from backend.app.connectors import PROVIDERS, ConnectorError, SocialSettings
from backend.app.connectors.instagram import SWITCH
from backend.app.core.permissions import Principal, require_roles
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.models import Platform, Role, SocialAccount, User, UserSession
from backend.app.models.social import SocialSyncRun
from backend.app.services.authentication.accounts import audit
from backend.app.services.authentication.sessions import cookie_secure, same_site
from backend.app.services.social import OWNER, link, read_tokens, summary

router = APIRouter(prefix="/social", tags=["Social connections"])
Creator = Annotated[Principal, Depends(require_roles([Role.INFLUENCER]))]
TTL = 600
Owner = Annotated[Principal, screen(12)]


def owned(user):
    return getattr(SocialAccount, OWNER[user.role]) == user.id


def platform(name):
    try:
        return Platform(name.upper())
    except ValueError:
        raise HTTPException(404, "Unsupported platform") from None


def state_key(p, state, cookie):
    return "sir:oauth:" + hashlib.sha256(f"{p}:{state}:{cookie}".encode()).hexdigest()


@router.get("/providers", dependencies=[screen(12)])
async def providers():
    config = SocialSettings()
    async with connectors.social_client() as client:
        return [
            {
                "platform": p,
                "status": cls(config, client).status,
                "capabilities": cls.capabilities,
                "required_scopes": cls.scopes,
            }
            for p, cls in PROVIDERS.items()
        ]


@router.get("/accounts")
async def accounts(actor: Owner, db: DB):
    rows = await db.scalars(select(SocialAccount).where(owned(actor.user)))
    return [summary(a) for a in rows]


@router.get("/sync-runs")
async def runs(
    actor: Annotated[Principal, Depends(require_roles([Role.ADMIN, Role.INFLUENCER]))], db: DB
):
    r = SocialSyncRun
    q = select(
        r.account_id, SocialAccount.platform, r.recorded_at, r.status, r.restriction, r.post_count
    ).join(SocialAccount)
    if actor.user.role != Role.ADMIN:
        q = q.where(SocialAccount.creator_id == actor.user.id)
    return [
        dict(row)
        for row in (await db.execute(q.order_by(r.recorded_at.desc()).limit(100))).mappings()
    ]


@router.post("/{name}/connect")
async def connect(
    name: str, actor: Owner, request: Request, response: Response, browser: bool = False
):
    p = platform(name)
    async with connectors.social_client() as client:
        adapter = PROVIDERS[p](SocialSettings(), client)
        if adapter.status != "READY":
            return {"platform": p, "status": adapter.status}
        state, cookie, verifier = (secrets.token_urlsafe(48) for _ in range(3))
        record = {
            "creator": str(actor.user.id),
            "role": actor.user.role,
            "browser": browser,
            "session": str(actor.session.id),
            "started": datetime.now(UTC).isoformat(),
            "verifier": verifier,
        }
        await request.state.redis.set(state_key(p, state, cookie), json.dumps(record), ex=TTL)
        response.set_cookie(
            f"sir_oauth_{p}",
            cookie,
            httponly=True,
            secure=cookie_secure(request),
            samesite=same_site(request, "lax"),
            path="/api/v1/social",
            max_age=TTL,
        )
        return {
            "platform": p,
            "status": "READY",
            "authorization_url": adapter.get_auth_url(state, verifier),
        }


@router.get("/{name}/callback")
async def callback(
    name: str,
    request: Request,
    response: Response,
    db: DB,
    state: str = "",
    code: str = "",
    error: str = "",
):
    p = platform(name)
    cookie = request.cookies.get(f"sir_oauth_{p}")
    if not cookie or len(state) != 64 or len(request.query_params.getlist("state")) != 1:
        raise HTTPException(400, "Invalid OAuth state")
    raw = await request.state.redis.getdel(state_key(p, state, cookie))
    if not raw:
        raise HTTPException(400, "Invalid or expired OAuth state")
    record = json.loads(raw)
    creator = UUID(record["creator"])
    response.delete_cookie(
        f"sir_oauth_{p}",
        path="/api/v1/social",
        secure=cookie_secure(request),
        httponly=True,
        samesite=same_site(request, "lax"),
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    role = Role(record.get("role", "INFLUENCER"))

    def finish(result):
        if record.get("browser"):
            status = result.get("status", "CONNECTED")
            response.status_code = 303
            response.headers["Location"] = (
                str(SocialSettings().social_return_url) + "?result=" + status
            )
        return result

    if error or not code or len(code) > 8192 or len(request.query_params.getlist("code")) != 1:
        return finish(
            {
                "platform": p,
                "status": "DENIED",
                "message": SWITCH if p == Platform.INSTAGRAM else "Authorization was not completed",
            }
        )
    session = (
        select(UserSession.id)
        .join(User)
        .where(
            User.id == creator,
            User.is_active,
            User.role == role,
            UserSession.id == UUID(record["session"]),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > func.clock_timestamp(),
        )
    )
    if not await db.scalar(session):
        raise HTTPException(401, "Authorization session expired")
    await db.rollback()
    async with connectors.social_client() as client:
        adapter = PROVIDERS[p](SocialSettings(), client)
        try:
            creds = await adapter.exchange_code(code, record["verifier"])
            profile = await adapter.fetch_profile(creds.access)
        except ConnectorError as exc:
            return finish({"platform": p, "status": exc.status, "message": str(exc)})
        except (KeyError, ValueError, TypeError, OverflowError, AttributeError, IndexError):
            raise HTTPException(502, "Invalid provider response") from None
        if not await db.scalar(session.with_for_update()):
            raise HTTPException(401, "Authorization session expired")
        return finish(
            await link(
                db,
                creator,
                adapter,
                profile,
                creds,
                request.state.security,
                datetime.fromisoformat(record["started"]),
                role,
            )
        )


@router.post("/accounts/{account_id}/sync", status_code=202)
async def sync_now(account_id: UUID, actor: Owner, db: DB, request: Request):
    account = await db.scalar(
        select(SocialAccount).where(
            owned(actor.user),
            SocialAccount.id == account_id,
            SocialAccount.revoked_at.is_(None),
            SocialAccount.access_token_encrypted.is_not(None),
        )
    )
    if not account:
        raise HTTPException(403, "Account unavailable")
    async with connectors.social_client() as http:
        status = PROVIDERS[account.platform](SocialSettings(), http).status
    if status != "READY" or account.sync_status == "REAUTH_REQUIRED":
        raise HTTPException(409, "Authorization required")
    if (
        account.sync_status == "RATE_LIMITED"
        and account.next_sync_at
        and account.next_sync_at > datetime.now(UTC)
    ):
        raise HTTPException(429, "Retry after the provider cooldown")
    queue = ArqRedis(request.state.redis.connection_pool)
    job = await queue.enqueue_job(
        "social_sync",
        str(account.id),
        _queue_name="sir:infra:jobs",
        _job_id=f"social-sync:{account.id}",
    )
    return {"status": "QUEUED" if job else "ALREADY_QUEUED_OR_RECENT"}


@router.delete("/accounts/{account_id}")
async def disconnect(account_id: UUID, actor: Owner, db: DB, request: Request):
    row = await db.scalar(
        select(SocialAccount)
        .where(SocialAccount.id == account_id, owned(actor.user))
        .with_for_update()
    )
    if not row:
        raise HTTPException(403, "Account unavailable")
    creds = None
    try:
        if row.access_token_encrypted:
            creds = read_tokens(row, request.state.security)
    except Exception:
        # Even a lost encryption key must not prevent local disconnection.
        creds = None
    row.access_token_encrypted = row.refresh_token_encrypted = row.token_expires_at = None
    row.revoked_at = datetime.now(UTC)
    row.sync_status = "DISCONNECTED"
    row.scopes = []
    row.next_sync_at = row.audience_json = row.follower_count = row.display_name = None
    audit(db, actor.user.id, "social.disconnected", "social_account", account_id)
    await db.commit()
    remote = False
    if creds:
        try:
            async with connectors.social_client() as client:
                remote = await PROVIDERS[row.platform](SocialSettings(), client).revoke(creds)
        except (ConnectorError, ValueError, TypeError, KeyError):
            remote = False
    return {
        "status": "DISCONNECTED",
        "provider_revocation": "CONFIRMED" if remote else "UNCONFIRMED",
    }
