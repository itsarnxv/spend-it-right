"""Run from the repository root with python -m backend.scripts.seed_demo_accounts."""

import argparse
import asyncio
import os
import secrets
import string
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import asyncpg
import httpx
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url

from backend.app.config import Settings
from backend.app.core.security import hash_password, verify_password
from backend.app.database import DEMO_DATABASE, database_engine
from backend.app.models import (
    AgencyProfile,
    BrandProfile,
    CreatorProfile,
    GoogleIdentity,
    PasswordResetToken,
    Platform,
    Post,
    Role,
    SecurityAuditLog,
    Source,
    User,
    UserSession,
)
from backend.app.models.campaigns import Campaign
from backend.app.models.scoping import scoped_session
from backend.app.models.trustgate import (
    AgencyEngagement,
    Application,
    CheckStatus,
    CheckType,
    Product,
    ProductStatus,
    SampleShipment,
    ShipmentStatus,
    TrustEvent,
    TrustGateCheck,
)
from backend.app.schemas.auth import DEMO_AGENCY_EMAIL, NewAccount
from backend.app.services.authentication.accounts import audit, create_user
from backend.app.services.authentication.sessions import revoke

EMAILS = {
    Role.BRAND: "brand.demo@spenditright.example",
    Role.INFLUENCER: "creator.demo@spenditright.example",
    Role.AGENCY: DEMO_AGENCY_EMAIL,
    Role.ADMIN: "admin.master@spenditright.example",
}
NAMES = {
    Role.BRAND: "EchoForge Audio",
    Role.INFLUENCER: "Mira Plays",
    Role.AGENCY: "Circuit Creative",
    Role.ADMIN: "Demo Administrator",
}
PRODUCT = uuid5(NAMESPACE_URL, "urn:spend-it-right:demo:headset")
CAMPAIGN = uuid5(NAMESPACE_URL, "urn:spend-it-right:demo:headset:launch")
SYMBOLS = "!@%+-_=?"


def master_password():
    supplied = os.environ.get("DEMO_MASTER_PASSWORD")
    alphabet = string.ascii_letters + string.digits + SYMBOLS
    while True:
        value = (
            supplied
            if supplied is not None
            else "".join(secrets.choice(alphabet) for _ in range(26))
        )
        if (
            18 <= len(value) <= 128
            and all(c in string.printable and not c.isspace() for c in value)
            and all(
                any(c in group for c in value)
                for group in (
                    string.ascii_uppercase,
                    string.ascii_lowercase,
                    string.digits,
                    string.punctuation,
                )
            )
        ):
            return value
        if supplied is not None:
            raise SystemExit(
                "Use 18–128 printable ASCII characters, upper/lower case, a digit "
                "and a symbol, without spaces."
            )


def local_url():
    url = make_url(Settings().database_url)
    if (
        url.drivername != "postgresql+asyncpg"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or url.query
    ):
        raise SystemExit("Demo setup requires a local PostgreSQL URL without host overrides.")
    return url.set(database=DEMO_DATABASE)


async def ensure_database(url):
    admin = url.set(database="postgres", drivername="postgresql")
    conn = await asyncpg.connect(admin.render_as_string(hide_password=False))
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname=$1", DEMO_DATABASE):
            await conn.execute('CREATE DATABASE "spend_it_right_demo"')
    finally:
        await conn.close()


async def provision(db, role, password):
    email = EMAILS[role]
    NewAccount(email=email, password=password)
    user = await db.scalar(select(User).where(User.email == email).with_for_update())
    if user is None:
        # Same service as create_admin.py, with one transaction for the whole rehearsal.
        user = await create_user(db, email, password, role, commit=False)
        audit(db, None, "demo.provisioned", "user", user.id)
    else:
        owned = await db.scalar(
            select(SecurityAuditLog.id).where(
                SecurityAuditLog.resource_id == user.id,
                SecurityAuditLog.action == "demo.provisioned",
                SecurityAuditLog.resource_type == "user",
            )
        )
        if (
            not owned
            or user.role != role
            or user.totp_enabled
            or await db.get(GoogleIdentity, user.id)
        ):
            raise SystemExit(
                f"Refusing to reset an unmarked, linked, MFA or different-role user: {email}"
            )
        if not verify_password(password, user.password_hash):
            for session in await db.scalars(
                select(UserSession)
                .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
                .with_for_update()
            ):
                await revoke(db, session)
            await db.execute(
                update(PasswordResetToken)
                .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
                .values(used_at=datetime.now(UTC))
            )
            user.password_hash = hash_password(password)
            audit(db, None, "demo.password_rotated", "user", user.id)
    user.is_active = True
    user.language = "en"
    user.timezone = "Asia/Kolkata"
    user.preferences = {**user.preferences, "name": NAMES[role]}
    return user.id


async def seed(db, password):
    if (
        await db.scalar(text("select current_database()")) != DEMO_DATABASE
        or db.sync_session.post_source != Source.DEMO_SEED
    ):
        raise SystemExit("Refusing to provision outside the dedicated DEMO_SEED database.")
    await db.execute(text("SELECT pg_advisory_xact_lock(501743820)"))
    users = {role: await provision(db, role, password) for role in EMAILS}
    brand, creator, agency, admin = (
        users[r] for r in (Role.BRAND, Role.INFLUENCER, Role.AGENCY, Role.ADMIN)
    )
    await db.merge(
        BrandProfile(
            id=brand,
            company="EchoForge Audio · Demo",
            industry="Gaming and consumer audio",
            website="https://echoforge.example/",
        )
    )
    await db.merge(
        CreatorProfile(
            id=creator,
            display_name="Mira Plays · Demo",
            bio="Bengaluru-based creator covering PC gaming, audio gear and accessible setups.",
            niche="Gaming and technology",
            location="Bengaluru, India",
            languages=["en", "hi", "kn"],
            audience_fit="PC gamers and esports fans",
            availability="Open to product testing",
            custom_rates={"post": 40000},
            publish_rate=True,
            visibility="PUBLIC",
        )
    )
    staff = await db.get(AgencyProfile, agency)
    await db.merge(
        AgencyProfile(
            id=agency,
            employee_name=NAMES[Role.AGENCY],
            employee_department="Product verification",
            provisioned_at=staff.provisioned_at or datetime.now(UTC),
            services=["Creator partnerships", "Sample logistics", "Campaign management"],
            commission_default=10,
        )
    )
    await db.flush()
    now = datetime.now(UTC)
    product = await db.get(Product, PRODUCT)
    if product is None:
        note = "DEMO_SEED scenario only. No real approval, certifications or lab tests."
        product = Product(
            id=PRODUCT,
            submitted_by_user_id=brand,
            brand_id=brand,
            campaign_id=str(CAMPAIGN),
            name="Gaming Headset · Demo",
            category="Gaming audio",
            description="DEMO_SEED · A fictional wired headset for a creator launch rehearsal.",
            manufacturer="EchoForge Audio · Demo",
            seller_info="EchoForge demo store",
            website_url="https://echoforge.example/",
            purchase_url="https://echoforge.example/headset",
            specifications_json={
                "connection": "USB-C",
                "format": "Over-ear",
                "microphone": "Detachable",
            },
            advertised_claims_json=["Detachable microphone"],
            sample_available=True,
            compensation="Competition rate card · demo only",
            deliverables="One disclosed setup video",
            eligibility="Gaming and audio creators",
            application_deadline=now + timedelta(days=30),
            status=ProductStatus.VERIFIED_WITH_LIMITATIONS,
            reviewer_id=admin,
            verified_at=now,
            review_due_at=now + timedelta(days=90),
            decision_notes=note,
        )
        db.add(product)
        await db.flush()
        db.add(TrustEvent(product_id=PRODUCT, action="demo.seeded", details={"message": note}))
        for check in CheckType:
            db.add(
                TrustGateCheck(
                    product_id=PRODUCT,
                    check_type=check,
                    status=CheckStatus.NOT_COMPLETED,
                    ai_analysis_summary=note,
                )
            )
    elif product.brand_id != brand or product.campaign_id != str(CAMPAIGN):
        raise SystemExit("Unexpected demo product ownership.")
    elif product.status == ProductStatus.VERIFIED_WITH_LIMITATIONS and product.reviewer_id == admin:
        if product.application_deadline and product.application_deadline <= now:
            product.application_deadline = now + timedelta(days=30)
        if product.review_due_at <= now and (product.decision_notes or "").startswith("DEMO_SEED"):
            product.review_due_at = now + timedelta(days=90)
    engagement = await db.scalar(
        select(AgencyEngagement).where(
            AgencyEngagement.brand_id == brand,
            AgencyEngagement.agency_id == agency,
            AgencyEngagement.campaign_id == str(CAMPAIGN),
        )
    )
    if not engagement:
        engagement = AgencyEngagement(
            agency_id=agency,
            brand_id=brand,
            campaign_id=str(CAMPAIGN),
            commission_rate_pct=10,
            negotiation_notes="DEMO_SEED · Coordinate headset samples.",
            status="ACTIVE",
        )
        db.add(engagement)
        await db.flush()
    if not await db.get(Campaign, CAMPAIGN):
        db.add(
            Campaign(
                id=CAMPAIGN,
                brand_id=brand,
                product_id=PRODUCT,
                agency_id=agency,
                name="Gaming Headset Launch · Demo",
                objective="MAXIMIZE_PERFORMANCE",
                brief="Demonstrate microphone clarity and comfort in a PC gaming setup.",
                target_audience_json={"description": "PC and console gamers in India"},
                topics_json=["Gaming", "Headsets"],
                things_to_avoid_json=["Unsupported safety claims"],
                budget_inr=1_000_000,
                pricing_mode="COMPETITION_RATE_CARD",
                platforms_json=["YOUTUBE"],
                target_locations_json=["India"],
                target_creators=4,
                start_date=now.date(),
                end_date=now.date() + timedelta(days=45),
                status="DRAFT",
            )
        )
    for model in (Application, SampleShipment):
        if not await db.scalar(
            select(model.id).where(model.creator_id == creator, model.product_id == PRODUCT)
        ):
            if model is Application:
                db.add(
                    Application(
                        product_id=PRODUCT, creator_id=creator, shortlisted_by=engagement.id
                    )
                )
            else:
                db.add(
                    SampleShipment(
                        product_id=PRODUCT,
                        creator_id=creator,
                        campaign_id=str(CAMPAIGN),
                        partner_agency_id=agency,
                        status=ShipmentStatus.REQUESTED,
                        testing_instructions="Test comfort, microphone and audio independently.",
                    )
                )
    # Only illustrative public posts, no OAuth credentials, forecasts or private analytics.
    for i, (caption, views) in enumerate(
        [
            ("Budget PC build", 14200),
            ("Desk audio setup", 15800),
            ("Gaming microphone tips", 17900),
            ("Headset comfort guide", 16700),
            ("USB microphone comparison", 18500),
            ("Multiplayer sound settings", 19700),
        ]
    ):
        key = f"demo-headset-{i}"
        if not await db.scalar(
            select(Post.id).where(
                Post.external_post_id == key,
                Post.platform == Platform.YOUTUBE,
                Post.data_source_type == Source.DEMO_SEED,
            )
        ):
            db.add(
                Post(
                    creator_id=creator,
                    platform=Platform.YOUTUBE,
                    external_post_id=key,
                    published_at=now - timedelta(days=27 - i * 5),
                    caption=f"[DEMO_SEED] {caption}",
                    media_format="VIDEO",
                    views=views,
                    performance_value=views,
                    data_source_type=Source.DEMO_SEED,
                )
            )
    await db.flush()
    return users


async def run(url, password):
    engine = database_engine(url)
    try:
        async with scoped_session(engine, Source.DEMO_SEED) as db, db.begin():
            return await seed(db, password)
    finally:
        await engine.dispose()


def verify_workspace(client, role, users):
    def get(path):
        response = client.get(path)
        response.raise_for_status()
        return response.json()

    if get("overview")["source"] != "DEMO_SEED":
        raise SystemExit("The API is not in demo mode.")
    if not get("users/me/profile"):
        raise SystemExit(f"Missing profile for {role}")
    if role in (Role.BRAND, Role.AGENCY):
        if not any(
            c["id"] == str(CAMPAIGN) and c["product_id"] == str(PRODUCT) for c in get("campaigns")
        ):
            raise SystemExit("Headset campaign is not accessible.")
    if role == Role.INFLUENCER:
        passport = get(f"creators/{users[role]}/passport")
        if passport["data_source_type"] != "DEMO_SEED" or not passport["public_activity"]:
            raise SystemExit("Sample passport missing.")
        get("marketplace/opportunities")
    if role == Role.AGENCY:
        clients = get("agency/engagements")
        match = next(c for c in clients if c["campaign_id"] == str(CAMPAIGN))
        if not get(f"agency/engagements/{match['id']}/applications"):
            raise SystemExit("Missing demo application.")
    if role == Role.ADMIN:
        get("trustgate")
        get(f"trustgate/{PRODUCT}")
        get("admin/operations")


def verify(password, users):
    for role, email in EMAILS.items():
        with httpx.Client(
            base_url="http://127.0.0.1:8000/api/v1/", trust_env=False, timeout=30
        ) as client:
            login = client.post("auth/login", json={"email": email, "password": password})
            login.raise_for_status()
            client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
            try:
                me = client.get("users/me")
                me.raise_for_status()
                identity = me.json()
                if (
                    identity["role"] != role
                    or identity["email"] != email
                    or identity["id"] != str(users[role])
                    or not identity["is_active"]
                ):
                    raise SystemExit(f"Incorrect account returned for {email}")
                verify_workspace(client, role, users)
                print(f"Verified {role}  {email}")
            finally:
                client.post("auth/logout").raise_for_status()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify", action="store_true", help="Check logins on the running local demo API"
    )
    parser.add_argument(
        "--show-password", action="store_true", help="Display the generated password once"
    )
    args = parser.parse_args()
    generated = "DEMO_MASTER_PASSWORD" not in os.environ
    if generated and not (sys.stdout.isatty() or args.show_password):
        raise SystemExit("Use an interactive terminal or supply DEMO_MASTER_PASSWORD.")
    password = master_password()
    url = local_url()
    asyncio.run(ensure_database(url))
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    users = asyncio.run(run(url, password))
    print("Provisioned four local DEMO_SEED accounts.")
    if generated:
        print("Shared password:", password)
    if args.verify:
        verify(password, users)


if __name__ == "__main__":
    main()
