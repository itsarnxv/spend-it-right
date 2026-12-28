"""Account-bound authenticated encryption. Never serialize ORM accounts into responses."""

from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.connectors.base import Tokens
from backend.app.core.security import decrypt_field, encrypt_field
from backend.app.models import Role, SocialAccount
from backend.app.services.authentication.accounts import audit


def store_tokens(account, creds, config):
    def seal(text, field):
        return encrypt_field(text, config, context=f"social:{account.id}:{field}") if text else None

    account.access_token_encrypted = seal(creds.access, "access")
    account.refresh_token_encrypted = seal(creds.refresh, "refresh")
    account.token_expires_at = creds.expires


def read_tokens(account, config):
    def unseal(data, field):
        return decrypt_field(data, config, context=f"social:{account.id}:{field}") if data else None

    return Tokens(
        unseal(account.access_token_encrypted, "access"),
        unseal(account.refresh_token_encrypted, "refresh"),
        account.token_expires_at,
    )


def summary(account):
    return {
        "id": account.id,
        "platform": account.platform,
        "display_name": account.display_name,
        "sync_status": account.sync_status,
        "has_credentials": bool(
            account.access_token_encrypted and account.connected_at and not account.revoked_at
        ),
        "last_synced_at": account.last_synced_at,
        "next_sync_at": account.next_sync_at,
        "scopes": account.scopes,
        "revoked_at": account.revoked_at,
    }


OWNER = {Role.BRAND: "brand_id", Role.AGENCY: "agency_id", Role.INFLUENCER: "creator_id"}


async def link(db, creator, provider, profile, creds, config, started, role=Role.INFLUENCER):
    account = await db.scalar(
        select(SocialAccount)
        .where(
            SocialAccount.platform == provider.platform,
            SocialAccount.external_account_id == profile.id,
        )
        .with_for_update()
    )
    if account is None:
        account = SocialAccount(
            id=uuid4(),
            **{OWNER[role]: creator},
            platform=provider.platform,
            external_account_id=profile.id,
        )
        db.add(account)
    elif getattr(account, OWNER[role]) != creator or any(
        d and d >= started for d in (account.connected_at, account.revoked_at)
    ):
        raise HTTPException(409, "Account already linked or authorization superseded")
    account.display_name = profile.name
    account.follower_count = profile.followers
    account.connected_at = datetime.now(UTC)
    account.revoked_at = account.last_synced_at = None
    account.next_sync_at = account.audience_json = None
    account.sync_status = "CONNECTED"
    account.scopes = creds.scopes + (
        ["read_insights"] if "read_insights" in provider.capabilities else []
    )
    store_tokens(account, creds, config)
    audit(db, creator, "social.connected", "social_account", account.id)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Social identity conflict") from None
    return summary(account)
