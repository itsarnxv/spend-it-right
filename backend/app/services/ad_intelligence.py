"""Public observations only. No pass-through API payloads or access-token URLs."""

import json
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    field_validator,
    model_validator,
)
from sqlalchemy import case, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import IntelligenceSettings
from backend.app.models.intelligence import PublicAdvertisement

Name = Annotated[str, Field(min_length=1, max_length=180)]


class PublicAd(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, from_attributes=True, hide_input_in_errors=True
    )
    advertiser_name: Name
    brand_id: Name | None = None
    platform: str = Field(pattern=r"^[A-Z0-9_]{1,40}$")
    ad_external_id: Name
    creative_url: str | None = None
    ad_copy: str | None = Field(default=None, max_length=50000)
    product_category: Name | None = None
    cta_text: Name | None = None
    landing_page_url: str | None = None
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime
    data_source_label: Literal["PUBLIC_SNAPSHOT", "META_AD_LIBRARY"] = "PUBLIC_SNAPSHOT"

    @field_validator("creative_url", "landing_page_url")
    @classmethod
    def clean_url(cls, v):
        if v is None:
            return None
        url = urlsplit(v)
        if (
            len(v) > 4096
            or url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or "\\" in v
            or "token" in v.lower()
        ):
            raise ValueError("Only public HTTPS URLs are allowed")
        return url._replace(query="", fragment="").geturl()

    @model_validator(mode="after")
    def chronology(self):
        if self.last_seen_at < self.first_seen_at:
            raise ValueError("Reversed observation dates")
        return self


class AdResponse(PublicAd):
    private_spend_available: Literal[False] = False


class Comparison(BaseModel):
    advertiser_name: str
    platform: str
    observed_ads: int
    first_seen_last_7_days: int
    first_seen_previous_7_days: int
    private_spend_available: Literal[False] = False


async def store_ads(db: AsyncSession, items: list[PublicAd]):
    for ad in items:
        statement = insert(PublicAdvertisement).values(**ad.model_dump())
        new = statement.excluded
        old = PublicAdvertisement.__table__.c
        fields = {
            k: case((new.last_seen_at >= old.last_seen_at, new[k]), else_=old[k])
            for k in (
                "advertiser_name",
                "brand_id",
                "creative_url",
                "ad_copy",
                "product_category",
                "cta_text",
                "landing_page_url",
                "data_source_label",
            )
        }
        await db.execute(
            statement.on_conflict_do_update(
                index_elements=["platform", "ad_external_id"],
                set_={
                    **fields,
                    "first_seen_at": func.least(old.first_seen_at, new.first_seen_at),
                    "last_seen_at": func.greatest(old.last_seen_at, new.last_seen_at),
                },
            )
        )


async def import_snapshot(db: AsyncSession, rows):
    ads = TypeAdapter(list[PublicAd]).validate_python(rows)
    if any(ad.data_source_label != "PUBLIC_SNAPSHOT" for ad in ads):
        raise ValueError("Snapshots cannot assert API provenance")
    await store_ads(db, ads)


class RestrictedConnector(Exception):
    pass


async def meta_ads(settings: IntelligenceSettings, now: datetime) -> list[PublicAd]:
    token = settings.meta_ad_library_token.get_secret_value()
    if not token or not settings.meta_ad_search_terms.strip():
        raise RestrictedConnector
    url = f"https://graph.facebook.com/{settings.meta_graph_version}/ads_archive"
    params = {
        "ad_reached_countries": json.dumps([settings.meta_ad_country]),
        "search_terms": settings.meta_ad_search_terms,
        "ad_type": "ALL",
        "fields": "id,page_id,page_name,ad_creative_bodies",
        "limit": "100",
    }
    items = []
    async with httpx.AsyncClient(
        timeout=10, headers={"Authorization": f"Bearer {token}"}
    ) as client:
        for _ in range(10):
            response = await client.get(url, params=params)
            if response.status_code in (401, 403):
                raise RestrictedConnector
            payload = response.json()
            if payload.get("error", {}).get("code") in (
                10,
                190,
                200,
                294,
            ):
                raise RestrictedConnector
            response.raise_for_status()
            if "error" in payload:
                raise ValueError("Connector error")
            for row in payload["data"]:
                items.append(
                    PublicAd(
                        platform="META",
                        ad_external_id=row["id"],
                        brand_id=row.get("page_id"),
                        advertiser_name=row["page_name"],
                        ad_copy="\n".join(row.get("ad_creative_bodies") or []) or None,
                        first_seen_at=now,
                        last_seen_at=now,
                        data_source_label="META_AD_LIBRARY",
                    )
                )
            paging = payload.get("paging", {})
            if not paging.get("next"):
                return items
            # Never follow a remote URL or persist a paging credential.
            params["after"] = paging["cursors"]["after"]
    raise ValueError("Narrow the search to fewer than 1000 ads")
