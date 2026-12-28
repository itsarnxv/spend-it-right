"""Shared object constraints for dashboard, intelligence and campaign queries."""

from fastapi import HTTPException
from sqlalchemy import exists, select, true

from backend.app.models import Role
from backend.app.models.campaigns import Campaign
from backend.app.models.campaigns import CampaignAllocation as A
from backend.app.models.trustgate import AgencyEngagement as Engagement
from backend.app.models.trustgate import Product


def product_scope(user):
    if user.role == Role.ADMIN:
        return true()
    if user.role == Role.BRAND:
        return Product.brand_id == user.id
    if user.role == Role.AGENCY:
        return exists().where(
            Engagement.agency_id == user.id,
            Engagement.brand_id == Product.brand_id,
            Engagement.campaign_id == Product.campaign_id,
            Engagement.status == "ACTIVE",
        )
    raise HTTPException(403, "Product access denied")


def campaign_scope(user):
    if user.role == Role.ADMIN:
        return true()
    if user.role == Role.BRAND:
        return Campaign.brand_id == user.id
    if user.role == Role.AGENCY:
        return (Campaign.agency_id == user.id) & Campaign.product_id.in_(
            select(Product.id).where(product_scope(user))
        )
    if user.role == Role.INFLUENCER:
        return Campaign.id.in_(select(A.campaign_id).where(A.creator_id == user.id))
    raise HTTPException(403, "Campaign access denied")
