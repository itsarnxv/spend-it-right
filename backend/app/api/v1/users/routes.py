from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from backend.app.core.permissions import Current, Principal, require_creator_access, require_roles
from backend.app.database import DB
from backend.app.models import BrandProfile, Role, User
from backend.app.schemas.auth import (
    AgencyPatch,
    BrandPatch,
    CreatorPatch,
    Onboarding,
    SettingsPatch,
    UserView,
)
from backend.app.services.authentication.accounts import PROFILES, audit

router = APIRouter(tags=["users"])


@router.get("/users/me", response_model=UserView)
async def me(principal: Current):
    return principal.user


@router.patch("/users/me/settings", response_model=UserView)
async def update_settings(changes: SettingsPatch, principal: Current, db: DB):
    user = principal.user
    for key, value in changes.model_dump(exclude_unset=True).items():
        setattr(user, key, value)
    audit(db, user.id, "settings.updated", "user", user.id)
    await db.commit()
    await db.refresh(user)
    return user


@router.patch("/users/me/onboarding", response_model=UserView)
async def onboarding(changes: Onboarding, principal: Current, db: DB):
    user = principal.user
    schemas = {Role.BRAND: BrandPatch, Role.INFLUENCER: CreatorPatch, Role.AGENCY: AgencyPatch}
    if schemas.get(user.role) is not type(changes):
        raise HTTPException(403, "Profile does not match role")
    if user.role == Role.INFLUENCER:
        await require_creator_access(db, user, user.id, write=True)
    profile = await db.get(PROFILES[user.role], user.id)
    if profile is None:
        raise HTTPException(404, "Profile missing")
    values = changes.model_dump(mode="json", exclude_unset=True)
    if "post_rate_inr" in values:
        values["custom_rates"] = {
            **profile.custom_rates,
            **values.get("custom_rates", {}),
            "post": values.pop("post_rate_inr"),
        }
    for key, value in values.items():
        setattr(profile, key, value)
    audit(db, user.id, "onboarding.updated", profile.__tablename__, user.id)
    await db.commit()
    return user


@router.get("/admin/users/count")
async def user_count(
    _: Annotated[Principal, Depends(require_roles([Role.ADMIN]))], db: DB
) -> dict[str, int]:
    return {"count": await db.scalar(select(func.count(User.id)))}


@router.get("/brands/me")
async def my_brand(
    principal: Annotated[Principal, Depends(require_roles([Role.BRAND]))], db: DB
) -> dict[str, str | None]:
    profile = await db.get(BrandProfile, principal.user.id)
    if profile is None:
        raise HTTPException(404, "Profile missing")
    return {"company": profile.company, "industry": profile.industry, "website": profile.website}
