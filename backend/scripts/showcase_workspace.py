"""Deterministic, synthetic fixtures for the local filming workspace."""

import base64
import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import select

from backend.app.config import EncryptionSettings
from backend.app.core.security import encrypt_field, hash_password
from backend.app.models import (
    ConsentPermission,
    CreatorProfile,
    Platform,
    Post,
    Role,
    Scope,
    SocialAccount,
    Source,
    User,
)
from backend.app.models.campaigns import (
    Campaign,
    CampaignAllocation,
    CampaignDeliverable,
    ConversionEvent,
    TrackingLink,
)
from backend.app.models.intelligence import CampaignEvent, PublicAdvertisement
from backend.app.models.trustgate import (
    AgencyEngagement,
    Application,
    CheckStatus,
    CheckType,
    CreatorTruthReview,
    DocumentType,
    Product,
    ProductEvidenceDocument,
    ProductStatus,
    SampleShipment,
    ShipmentStatus,
    TrustAttachment,
    TrustEvent,
    TrustGateCheck,
)
from backend.app.services import campaigns
from backend.app.services.showcase import PREFIX, key
from backend.scripts.seed_demo_accounts import CAMPAIGN, PRODUCT
from backend.scripts.showcase_ml import CITIES, PEOPLE, history, outcome
from ml_engine.planner.optimizer import DECAY

WINTER = key("winter")
ITEMS = [
    (
        "headset",
        "EchoForge Pro X1 Gaming Headset",
        "Gaming audio",
        "Detachable USB-C microphone",
        "game streaming",
    ),
    (
        "keyboard",
        "KeyCraft 75% Hall-Effect Mechanical Keyboard",
        "Peripherals",
        "75% layout with magnetic switches",
        "controller",
    ),
    (
        "microphone",
        "PulseCast USB-C Studio Microphone",
        "Recording",
        "USB-C cardioid recording",
        "laptop",
    ),
    (
        "chair",
        "AeroDesk Ergonomic Creator Chair",
        "Studio furniture",
        "Adjustable armrests",
        "fitness",
    ),
    (
        "watch",
        "NovaTrack Fitness & Sleep Smartwatch",
        "Wearables",
        "Replaceable sport band",
        "smart watches",
    ),
    (
        "light",
        "LumaBar Pro Monitor Light & Ring Kit",
        "Studio lighting",
        "Prevents all eye strain",
        "plant",
    ),
]
PIDS = [PRODUCT] + [key(x[0]) for x in ITEMS[1:]]
NOTICE = "DEMO_SEED · Fictional rehearsal only. No real verification, certification or lab results."


def image(slug):
    return f"/demo-products/{slug}.jpg"


async def products(db, roles, now, reset):
    brand, agency, admin = roles[Role.BRAND], roles[Role.AGENCY], roles[Role.ADMIN]
    security = EncryptionSettings()
    result = []
    for i, (slug, name, category, claim, topic) in enumerate(ITEMS):
        pid = PIDS[i]
        cid = str(CAMPAIGN if i == 0 else WINTER if i == 2 else key("brief:" + slug))
        p = await db.get(Product, pid)
        if p and (
            p.brand_id != brand
            or p.campaign_id != cid
            or not (p.description or "").startswith("DEMO_SEED")
        ):
            raise ValueError("Unmarked product or unexpected owner")
        if not p:
            p = Product(id=pid, brand_id=brand, campaign_id=cid, submitted_by_user_id=brand)
            db.add(p)
        elif p.name == name and not reset:
            result.append(p)
            continue
        approved = i in [0, 2, 4]
        p.name = name
        p.description = NOTICE + " " + claim + "."
        p.category = category
        p.manufacturer = "EchoForge Audio · Demo"
        p.seller_info = "EchoForge demo store"
        p.website_url = "https://echoforge.example/"
        p.purchase_url = p.website_url + slug
        p.specifications_json = {
            "Design": claim if i != 5 else "Dimmable LED ring",
            "Model": slug.upper(),
            "Context": topic,
        }
        p.advertised_claims_json = [claim, "Suitable for all-day use"]
        p.image_url = image(slug)
        p.sample_available = True
        p.compensation = "Per post · Competition rate card"
        p.deliverables = "Disclosed setup video and a short follow-up"
        p.eligibility = category + " and creator studio channels"
        p.application_deadline = now + timedelta(days=45)
        p.status = (
            ProductStatus.VERIFIED_WITH_LIMITATIONS
            if approved
            else ProductStatus.REJECTED
            if i == 5
            else ProductStatus.HUMAN_REVIEW
        )
        p.reviewer_id = admin if approved or i == 5 else None
        p.verified_at = now - timedelta(days=45) if approved else None
        p.review_due_at = now + timedelta(days=120) if approved else None
        p.decision_notes = (
            "Unsupported medical benefit. Remove the eye strain guarantee." if i == 5 else NOTICE
        )
        p.created_at = now - timedelta(days=50 + i)
        await db.flush()
        refs = []
        for kind in [DocumentType.BUSINESS_ID, DocumentType.PRODUCT_DOC, DocumentType.SPEC_SHEET]:
            did = key(slug + kind)
            refs.append(str(did))
            if await db.get(ProductEvidenceDocument, did):
                continue
            raw = (
                f"{NOTICE}\n{kind} · {name}\n{p.manufacturer}\n"
                f"{p.specifications_json['Design']}\nIllustrative text fixture, no legal validity."
            ).encode()
            location = f"trustgate/{pid}/{did}"
            db.add(
                ProductEvidenceDocument(
                    id=did,
                    product_id=pid,
                    doc_type=kind,
                    uploaded_by=brand,
                    storage_key=location,
                    sha256_hash=hashlib.sha256(raw).hexdigest(),
                    encrypted_file=encrypt_field(
                        base64.b64encode(raw).decode(), security, context=location
                    ),
                )
            )
        for j, kind in enumerate(CheckType):
            state = CheckStatus.NOT_COMPLETED
            if j < 3:
                state = CheckStatus.VERIFIED
            if j in (4, 5):
                state = CheckStatus.UNVERIFIED
            if i in (1, 3) and j in (2, 3):
                state = CheckStatus.IN_REVIEW
            if i == 5 and j == 2:
                state = CheckStatus.FAILED
            ref = refs[j : j + 1] if j < 3 else []
            await db.merge(
                TrustGateCheck(
                    product_id=pid,
                    check_type=kind,
                    status=state,
                    ai_analysis_summary=NOTICE,
                    reviewer_notes=p.decision_notes if j == 2 else NOTICE,
                    human_reviewer_id=admin
                    if state not in (CheckStatus.NOT_COMPLETED, CheckStatus.IN_REVIEW)
                    else None,
                    evidence_refs_json=ref,
                    verified_claims_json=[claim]
                    if j == 2 and state == CheckStatus.VERIFIED
                    else [],
                )
            )
        if not await db.get(TrustEvent, key("record:" + slug)):
            db.add(
                TrustEvent(
                    id=key("record:" + slug),
                    product_id=pid,
                    action="demo.showcase",
                    details={"message": NOTICE + " " + p.decision_notes},
                )
            )
        if not await db.scalar(
            select(AgencyEngagement.id).where(
                AgencyEngagement.campaign_id == cid,
                AgencyEngagement.brand_id == brand,
                AgencyEngagement.agency_id == agency,
            )
        ):
            db.add(
                AgencyEngagement(
                    id=key("agency:" + slug),
                    agency_id=agency,
                    brand_id=brand,
                    campaign_id=cid,
                    commission_rate_pct=10,
                    negotiation_notes="DEMO_SEED · "
                    + (
                        "Pending product review before campaign setup"
                        if not approved
                        else "Coordinate samples and creator briefs"
                    ),
                    status="ACTIVE",
                )
            )
        result.append(p)
    await db.flush()
    return result


def account_id(i):
    return key(f"youtube:{i}")


def slot_id(i, j):
    return key(f"slot:{i}:{j}")


async def creators(db, roles, ids, now, signals, reset):
    for i, uid in enumerate(ids):
        name, niche, n, theme = PEOPLE[i]
        if i:
            email = f"showcase{i}@spenditright.example"
            user = await db.get(User, uid)
            if not user:
                db.add(
                    User(
                        id=uid,
                        email=email,
                        role=Role.INFLUENCER,
                        password_hash=hash_password(secrets.token_urlsafe(40)),
                        preferences={"name": name, "source": "DEMO_SEED"},
                    )
                )
                await db.flush()
            elif user.email != email or user.preferences.get("source") != "DEMO_SEED":
                raise ValueError("Unmarked creator")
            rate = next(
                price
                for bound, price in [
                    (10000, 5000),
                    (50000, 20000),
                    (250000, 60000),
                    (1000000, 150000),
                    (10**8, 300000),
                ]
                if n < bound
            )
            await db.merge(
                CreatorProfile(
                    id=uid,
                    display_name=name + " · Demo",
                    niche=niche,
                    bio="DEMO_SEED · " + theme,
                    location=CITIES[i % 5] + ", India",
                    audience_fit=theme,
                    languages=["en", "hi"],
                    custom_rates={"post": rate},
                    publish_rate=True,
                    visibility="PUBLIC",
                    availability="Open for reviews",
                )
            )
            await db.flush()
        for role in [Role.BRAND, Role.AGENCY]:
            for scope in Scope:
                q = select(ConsentPermission).where(
                    ConsentPermission.creator_id == uid,
                    ConsentPermission.grantee_org_id == roles[role],
                    ConsentPermission.scope == scope,
                )
                rows = list(await db.scalars(q))
                if not rows or (reset and not any(r.revoked_at is None for r in rows)):
                    await db.merge(
                        ConsentPermission(
                            id=key(f"{i}:{role}:{scope}"),
                            creator_id=uid,
                            grantee_org_id=roles[role],
                            scope=scope,
                            granted_at=now - timedelta(days=55),
                            revoked_at=None,
                        )
                    )
        for platform in [Platform.YOUTUBE, Platform.INSTAGRAM] if not i else [Platform.YOUTUBE]:
            aid = account_id(i) if platform == Platform.YOUTUBE else key("instagram")
            if await db.get(SocialAccount, aid) and not reset:
                continue
            segments = [
                dict(age_group=label, viewer_percentage=pct)
                for label, pct in zip(
                    ["18–24", "25–34", "35–44", "45+"],
                    [[55, 29, 12, 4], [8, 20, 49, 23], [29, 51, 14, 6]][i % 3],
                    strict=True,
                )
            ]
            if i == 0:
                segments.extend(
                    dict(age_group="City · " + city, viewer_percentage=v)
                    for city, v in zip(CITIES, [28, 25, 20, 15, 12], strict=True)
                )
                segments.extend(
                    [
                        dict(age_group="Device · Mobile", viewer_percentage=72),
                        dict(age_group="Device · Desktop", viewer_percentage=28),
                    ]
                )
            await db.merge(
                SocialAccount(
                    id=aid,
                    creator_id=uid,
                    platform=platform,
                    external_account_id=PREFIX + str(aid),
                    display_name=name + " · Demo sync",
                    follower_count=n if platform == Platform.YOUTUBE else n // 2,
                    audience_json={"segments": segments, "showcase": signals[str(uid)]}
                    if platform == Platform.YOUTUBE
                    else {"segments": segments},
                    connected_at=now - timedelta(days=500),
                    last_synced_at=now,
                    sync_status="SYNCED",
                    scopes=["read_insights", "demo_only"],
                    revoked_at=None,
                )
            )
        await db.flush()
        if await db.get(Post, slot_id(i, 0)):
            continue

        def post(pid, t, caption, views, platform=Platform.YOUTUBE, uid=uid, i=i, n=n):
            db.add(
                Post(
                    id=pid,
                    creator_id=uid,
                    platform=platform,
                    external_post_id=PREFIX + str(pid),
                    social_account_id=account_id(i)
                    if platform == Platform.YOUTUBE
                    else key("instagram"),
                    published_at=t,
                    caption="[DEMO_SEED] " + caption,
                    media_format="VIDEO",
                    views=views,
                    likes=views // 21,
                    comments=views // 112,
                    shares=views // 187,
                    performance_value=views,
                    follower_count_snapshot=n if platform == Platform.YOUTUBE else n // 2,
                    data_source_type=Source.DEMO_SEED,
                )
            )

        for j, row in enumerate(history(i, uid, now)):
            post(key(f"post:{i}:{j}"), row.published_at, row.caption, row.performance)
            if not i and j % 2 == 0:
                post(
                    key(f"ig:{j}"),
                    row.published_at,
                    row.caption,
                    row.performance // 2,
                    Platform.INSTAGRAM,
                )
        for j in range(3):
            result = outcome(i, j, uid, now)
            post(slot_id(i, j), result.published_at, result.caption, result.performance)
    await db.flush()


async def samples(db, roles, ids, reset):
    for index, (pi, person, state) in enumerate(
        [
            (0, 0, "REQUESTED"),
            (4, 1, "APPROVED"),
            (0, 2, "SHIPPED"),
            (4, 0, "RECEIVED"),
            (2, 0, "TESTED"),
            (2, 4, "TESTED"),
        ]
    ):
        pid = PIDS[pi]
        uid = ids[person]
        sample = await db.scalar(
            select(SampleShipment).where(
                SampleShipment.product_id == pid, SampleShipment.creator_id == uid
            )
        )
        if sample and not reset:
            continue
        if sample and sample.id != key(f"sample:{index}"):
            # The original account seeder assigned a random ID to Mira's headset request.
            if (
                index != 0
                or sample.campaign_id != str(CAMPAIGN)
                or (sample.partner_agency_id != roles[Role.AGENCY])
            ):
                raise ValueError("Refusing to reset an unrelated shipment")
        if not sample:
            sample = SampleShipment(
                id=key(f"sample:{index}"),
                product_id=pid,
                creator_id=uid,
                campaign_id=(await db.get(Product, pid)).campaign_id,
            )
            db.add(sample)
        # New shipments have no reviews. A query here would flush them before status is set.
        elif reset and state != "TESTED":
            review = await db.scalar(
                select(CreatorTruthReview).where(CreatorTruthReview.sample_shipment_id == sample.id)
            )
            if review:
                for attachment in await db.scalars(
                    select(TrustAttachment).where(
                        TrustAttachment.review_id == review.id, TrustAttachment.product_id == pid
                    )
                ):
                    await db.delete(attachment)
                await db.flush()
                await db.delete(review)
        sample.partner_agency_id = roles[Role.AGENCY]
        sample.testing_instructions = (
            "Check comfort, controls and everyday use. Report limitations independently."
        )
        sample.status = ShipmentStatus.RECEIVED if state == "TESTED" else ShipmentStatus(state)
        sample.tracking_number = (
            "DEMO-" + str(index) if state not in ("REQUESTED", "APPROVED") else None
        )
        await db.flush()
        if state == "TESTED":
            if not await db.get(CreatorTruthReview, key(f"truth:{index}")):
                db.add(
                    CreatorTruthReview(
                        id=key(f"truth:{index}"),
                        sample_shipment_id=sample.id,
                        product_id=pid,
                        creator_id=uid,
                        matches_specs=True,
                        works_as_claimed=True,
                        would_recommend=True,
                        is_paid_promotion=False,
                        strengths="Demo test · "
                        + (
                            "Voice stayed clear during multiplayer chat."
                            if not person
                            else "Clear vocals at arm’s length. Easy USB-C setup."
                        ),
                        weaknesses="Desk taps travel through the stand."
                        if not person
                        else "The cable felt short on a standing desk.",
                        supporting_evidence_urls=[],
                    )
                )
                await db.flush()
            sample.status = ShipmentStatus.TESTED
    await db.flush()


async def campaigns_and_events(db, roles, ids, now, reset):
    brand, agency = roles[Role.BRAND], roles[Role.AGENCY]
    for cid, pid in [(CAMPAIGN, PRODUCT), (WINTER, PIDS[2])]:
        winter = cid == WINTER
        c = await db.get(Campaign, cid)
        if c and (c.brand_id != brand or c.product_id != pid or c.agency_id != agency):
            raise ValueError("Campaign ownership mismatch")
        if c and c.target_audience_json.get("source") == "DEMO_SEED" and (winter or not reset):
            continue
        if c and (
            winter
            or c.target_audience_json.get("source") != "DEMO_SEED"
            and (c.status != "DRAFT" or c.name != "Gaming Headset Launch · Demo")
        ):
            raise ValueError("Refusing to change unmarked campaign")
        for i, uid in enumerate(ids):
            if not await db.scalar(
                select(Application.id).where(
                    Application.product_id == pid, Application.creator_id == uid
                )
            ):
                db.add(Application(id=key(f"app:{pid}:{i}"), creator_id=uid, product_id=pid))
        if not c:
            c = Campaign(
                id=cid,
                brand_id=brand,
                product_id=pid,
                agency_id=agency,
                created_at=now - timedelta(days=35),
            )
            db.add(c)
        c.status = "DRAFT"
        c.approved_by = c.approved_at = c.plan_id = c.activated_at = c.completed_at = None
        c.name = (
            "Creator Setup Winter Push — ₹6,50,000"
            if winter
            else "Q1 Gaming Audio Launch — ₹10,00,000"
        )
        c.brief = (
            "DEMO_SEED · Show the audio setup in a real desk walkthrough. Disclose sponsorship."
        )
        c.topics_json = ["gaming", "microphone", "tech", "desk setup"]
        c.target_audience_json = {
            "description": "PC gamers and creators in India",
            "source": "DEMO_SEED",
        }
        c.things_to_avoid_json = ["Guaranteed earnings"]
        c.target_creators = 5
        c.target_locations_json = CITIES
        c.platforms_json = ["YOUTUBE"]
        c.objective = "MAXIMIZE_PERFORMANCE"
        c.pricing_mode = "COMPETITION_RATE_CARD"
        c.budget_inr = 650000 if winter else 1000000
        c.start_date = now.date() + timedelta(days=-25 if winter else 0)
        c.end_date = now.date() + timedelta(days=-3 if winter else 40)
        await db.flush()
        if not winter:
            await campaigns.preview(db, c, brand, [1000000, 600000])
            continue
        await campaigns.plan(db, c)
        await db.flush()
        # Historical simulation, with an immutable, explicitly demo-tagged plan. Never activate.
        c.status = "PENDING_APPROVAL"
        await campaigns.approve(db, c)
        c.activated_at = now - timedelta(days=25)
        c.completed_at = now - timedelta(days=3)
        await db.flush()
        for a in await db.scalars(
            select(CampaignAllocation).where(CampaignAllocation.campaign_id == cid)
        ):
            i = ids.index(a.creator_id)
            tid = key(f"tracking:{i}")
            count = 34 + i * 3
            sales = 2 + i % 5
            db.add(
                TrackingLink(
                    id=tid,
                    campaign_id=cid,
                    creator_id=a.creator_id,
                    short_code=f"demoStudio{i}",
                    promo_code=f"DEMOCAST{i}",
                    destination_url="https://echoforge.example/microphone",
                    clicks_count=count,
                    conversions_count=sales,
                    tracked_revenue_inr=sales * 3499,
                )
            )
            await db.flush()
            for j in range(count + sales):
                db.add(
                    ConversionEvent(
                        id=key(f"conversion:{i}:{j}"),
                        tracking_id=tid,
                        event_key=f"{PREFIX}{i}:{j}",
                        event_type="CLICK" if j < count else "PURCHASE",
                        revenue_inr=0 if j < count else 3499,
                        attribution_type="TRACKED_DIRECT",
                        occurred_at=now - timedelta(days=7, minutes=100 - j),
                    )
                )
            for j in range(a.posts_purchased):
                post = await db.get(Post, slot_id(i, j))
                post.caption += " #ad @EchoForge"
                db.add(
                    CampaignDeliverable(
                        id=key(f"delivery:{i}:{j}"),
                        allocation_id=a.id,
                        creator_id=a.creator_id,
                        slot=j + 1,
                        due_date=post.published_at.date(),
                        published_at=post.published_at,
                        published_post_url=f"https://video.example/demo/{post.id}",
                        post_id=post.id,
                        ad_disclosure_verified=True,
                        disclosure_reviewer_id=brand,
                        status="VERIFIED",
                        actual_views=post.views,
                        actual_engagement=post.likes + post.comments,
                    )
                )
                db.add(
                    CampaignEvent(
                        event_id=PREFIX + str(post.id),
                        post_id=post.id,
                        occurred_at=post.published_at,
                        payload=dict(
                            campaign_id=str(cid),
                            brand_id=str(brand),
                            brand_name="EchoForge Audio · Demo",
                            brand_handle="@EchoForge",
                            original=True,
                            hashtags=["#CreatorDesk"],
                            product=ITEMS[2][1],
                            predicted=a.predicted_median
                            * DECAY[j]
                            / sum(DECAY[: a.posts_purchased]),
                            predicted_at=c.activated_at.isoformat(),
                        ),
                    )
                )
    await db.flush()


async def ads(db, brand, now):
    for i in range(8):
        slug, name, category, claim, _ = ITEMS[[0, 2, 4, 2, 0, 4, 2, 0][i]]
        await db.merge(
            PublicAdvertisement(
                platform=["INSTAGRAM", "YOUTUBE", "FACEBOOK"][i % 3],
                ad_external_id=PREFIX + str(i),
                brand_id=str(brand),
                advertiser_name="EchoForge Audio · Demo",
                ad_copy=f"[DEMO_SEED] {name} · {claim}. "
                + ["Desk tour", "Launch edit", "Creator guide"][i % 3]
                + (" · Demo placement active" if i < 5 else " · Demo placement inactive"),
                creative_url=None,
                landing_page_url="https://echoforge.example/" + slug,
                product_category=category,
                cta_text=["Learn more", "See the setup"][i % 2],
                first_seen_at=now - timedelta(days=1 + i * 2),
                last_seen_at=now - timedelta(days=0 if i < 5 else 6),
                data_source_label="PUBLIC_SNAPSHOT",
            )
        )
    await db.flush()
