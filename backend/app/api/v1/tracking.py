"""Direct events only. Redirect destinations are pinned at approved campaign activation."""

import hmac
import time
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.app.database import DB
from backend.app.models.campaigns import Campaign, ConversionEvent, TrackingLink
from backend.app.models.trustgate import Product
from backend.app.schemas.campaigns import Conversion
from backend.app.services.trustgate import listed

router = APIRouter(tags=["Campaign tracking"])


async def resolve(db, condition):
    pair = (
        await db.execute(
            select(TrackingLink, Campaign)
            .join(Campaign, Campaign.id == TrackingLink.campaign_id)
            .where(condition)
            .with_for_update(of=TrackingLink)
        )
    ).one_or_none()
    if not pair:
        raise HTTPException(404, "Unknown tracking code")
    return pair


@router.get("/t/{short_code}", response_class=RedirectResponse, status_code=302)
@router.get("/api/v1/track/{short_code}", response_class=RedirectResponse, status_code=302)
@router.get("/api/v1/track/t/{short_code}", response_class=RedirectResponse, status_code=302)
async def redirect(short_code: str, db: DB, utm: bool = False):
    link, c = await resolve(db, TrackingLink.short_code == short_code)
    now = datetime.now(UTC)
    if (
        c.status != "ACTIVE"
        or not c.start_date <= now.date() <= c.end_date
        or not await db.scalar(select(Product.id).where(Product.id == c.product_id, listed()))
    ):
        raise HTTPException(410, "Promotion unavailable")
    db.add(
        ConversionEvent(
            tracking_id=link.id,
            event_type="CLICK",
            revenue_inr=0,
            attribution_type="TRACKED_DIRECT",
            occurred_at=now,
        )
    )
    link.clicks_count += 1
    await db.commit()
    destination = link.destination_url
    if utm:
        parts = urlsplit(destination)
        tags = {
            "utm_source": "spend_it_right",
            "utm_medium": "creator",
            "utm_campaign": str(c.id),
            "utm_content": link.short_code,
        }
        others = [
            (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in tags
        ]
        destination = urlunsplit(parts._replace(query=urlencode(others + list(tags.items()))))
    return RedirectResponse(
        destination,
        status_code=302,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post("/api/v1/webhooks/conversions")
async def conversion(request: Request, db: DB):
    key = request.state.security.conversion_webhook_secret.get_secret_value().encode()
    if len(key) < 32:
        raise HTTPException(503, "Conversion webhook not configured")
    stamp = request.headers.get("X-Timestamp", "")
    signature = request.headers.get("X-Signature", "")
    if (
        not stamp.isascii()
        or not stamp.isdigit()
        or len(stamp) != 10
        or abs(time.time() - int(stamp)) > 300
    ):
        raise HTTPException(401, "Missing or stale signature")
    raw = await request.body()
    expected = hmac.digest(key, stamp.encode() + b"." + raw, "sha256").hex()
    if not signature.isascii() or not hmac.compare_digest(expected, signature):
        raise HTTPException(401, "Invalid signature")
    try:
        body = Conversion.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, "Invalid conversion payload") from None
    link, c = await resolve(
        db,
        TrackingLink.promo_code == body.promo_code
        if body.promo_code
        else TrackingLink.short_code == body.short_code,
    )
    if body.utm and (body.utm.utm_campaign != c.id or body.utm.utm_content != link.short_code):
        raise HTTPException(409, "UTM does not match tracking code")
    if (
        c.status not in ("ACTIVE", "COMPLETED")
        or c.activated_at is None
        or body.occurred_at < c.activated_at
        or body.occurred_at > datetime.now(UTC)
        or body.occurred_at.astimezone(UTC).date() > c.end_date
        or c.completed_at
        and body.occurred_at > c.completed_at
    ):
        raise HTTPException(409, "Event outside campaign window")
    event = (
        insert(ConversionEvent)
        .values(
            event_key=body.event_id,
            tracking_id=link.id,
            event_type=body.event_type,
            revenue_inr=body.revenue_inr,
            occurred_at=body.occurred_at,
            attribution_type="TRACKED_DIRECT",
        )
        .on_conflict_do_nothing(index_elements=["event_key"])
        .returning(ConversionEvent.id)
    )
    new = await db.scalar(event)
    if not new:
        old = await db.scalar(
            select(ConversionEvent).where(ConversionEvent.event_key == body.event_id)
        )
        if (
            old.tracking_id != link.id
            or old.revenue_inr != body.revenue_inr
            or old.event_type != body.event_type
            or old.occurred_at != body.occurred_at
            or old.attribution_type != "TRACKED_DIRECT"
        ):
            raise HTTPException(409, "Conflicting event identifier")
    elif body.event_type == "PURCHASE":
        link.conversions_count += 1
        link.tracked_revenue_inr += body.revenue_inr
    await db.commit()
    return {"event_id": body.event_id, "attribution_type": "TRACKED_DIRECT", "duplicate": not new}
