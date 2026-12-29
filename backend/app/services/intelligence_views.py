"""Role-aware projections. No social secrets or merchant identifiers cross this boundary."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, exists, func, or_, select

from backend.app.graph import Edge, Node, Subgraph
from backend.app.models import CreatorProfile, Post, Role, Source, User
from backend.app.models import SocialAccount as Account
from backend.app.models.campaigns import Campaign, ConversionEvent, TrackingLink
from backend.app.models.social import SocialSyncRun
from backend.app.services.campaigns import grants
from backend.app.services.workspace_scope import campaign_scope


def active_public_posts(db):
    # Match the cycle's legacy account handling for posts imported before Social Connect.
    account = exists().where(
        Account.creator_id == Post.creator_id,
        Account.platform == Post.platform,
        Account.revoked_at.is_(None),
        Account.sync_status.in_(["ACTIVE", "SYNCED", "OK"]),
        or_(
            Account.id == Post.social_account_id,
            and_(Account.connected_at.is_(None), Post.social_account_id.is_(None)),
        ),
    )
    return (
        select(Post.id, Post.creator_id)
        .join(User, Post.creator_id == User.id)
        .join(CreatorProfile, CreatorProfile.id == Post.creator_id)
        .where(
            User.is_active,
            CreatorProfile.visibility == "PUBLIC",
            Post.data_source_type == db.sync_session.post_source,
            Post.published_at <= datetime.now(UTC),
            account,
        )
    )


async def collection(db, user):
    last = (
        select(SocialSyncRun.id)
        .where(SocialSyncRun.account_id == Account.id)
        .order_by(SocialSyncRun.recorded_at.desc())
        .limit(1)
        .correlate(Account)
        .scalar_subquery()
    )
    accounts = (
        select(
            Account.platform,
            Account.display_name,
            Account.sync_status,
            Account.last_synced_at,
            SocialSyncRun.restriction,
            SocialSyncRun.recorded_at,
        )
        .outerjoin(SocialSyncRun, SocialSyncRun.id == last)
        .where(Account.revoked_at.is_(None))
        .order_by(Account.last_synced_at.desc().nullslast(), Account.id)
    )
    posts = active_public_posts(db)
    if user.role == Role.INFLUENCER:
        accounts = accounts.where(Account.creator_id == user.id)
        # The owner's private profile is also eligible for their own feed.
        posts = (
            select(Post.id, Post.creator_id)
            .join(Account, Account.id == Post.social_account_id)
            .where(
                Post.creator_id == user.id,
                Account.creator_id == user.id,
                Account.revoked_at.is_(None),
                Post.data_source_type == db.sync_session.post_source,
                Post.published_at <= datetime.now(UTC),
            )
        )
    elif user.role != Role.ADMIN:
        accounts = accounts.where(
            or_(
                Account.brand_id == user.id,
                Account.agency_id == user.id,
                Account.creator_id.in_(await grants(db, user.id)),
            )
        )
    posts = (
        posts.add_columns(
            Post.media_format,
            Post.platform,
            Post.published_at,
            func.left(Post.caption, 360).label("caption"),
        )
        .order_by(Post.published_at.desc(), Post.id)
        .limit(12)
    )
    items = [dict(r) for r in (await db.execute(posts)).mappings()]
    if db.sync_session.post_source == Source.DEMO_SEED:
        from backend.app.services.showcase import public_posts

        items = await public_posts(db) + items
    return dict(
        posts=items,
        accounts=[dict(r) for r in (await db.execute(accounts.limit(50))).mappings()],
    )


def ids(view, kind):
    result = []
    for n in view.nodes:
        if n.kind == kind:
            try:
                result.append(UUID(n.id.split(":", 1)[1]))
            except (ValueError, IndexError):
                continue
    return result


async def graph_view(db, user, view, limit, root):
    """Recheck current post visibility and active client relationships at read time."""
    admin = user.role == Role.ADMIN
    public = active_public_posts(db)
    post_ids = ids(view, "Content")
    creator_ids = ids(view, "Creator")
    live = set()
    for kind, column, keys in (
        ("Content", Post.id, post_ids),
        ("Creator", Post.creator_id, creator_ids),
    ):
        if keys:
            rows = await db.scalars(
                public.with_only_columns(column).where(column.in_(keys)).distinct()
            )
            live.update(f"{kind}:{key}" for key in rows)
    scope = campaign_scope(user)
    campaigns = {
        f"Campaign:{key}": name
        for key, name in await db.execute(
            select(Campaign.id, Campaign.name).where(scope, Campaign.id.in_(ids(view, "Campaign")))
        )
    }
    nodes = {}
    for node in view.nodes:
        if node.kind in ("Creator", "Content") and node.id not in live:
            continue
        if node.kind == "Campaign" and not admin and node.id not in campaigns:
            continue
        if node.kind == "Audience" and not admin:
            continue
        if node.kind == "Conversion":
            continue
        props = (
            node.properties
            if admin
            else {
                k: v
                for k, v in node.properties.items()
                if k in ("platform", "media_format", "published_at", "data_source_label")
            }
        )
        nodes[node.id] = node.model_copy(
            update={"properties": props, "label": campaigns.get(node.id, node.label)}
        )
    edges = [
        e if admin else e.model_copy(update={"properties": {}})
        for e in view.edges
        if e.source in nodes and e.target in nodes
    ]
    selected = ids(view, "Campaign")
    if root and root not in nodes:
        # A tracked purchase can arrive before the cycle has projected its campaign.
        if not root.startswith("Campaign:"):
            return Subgraph(nodes=[], edges=[])
        try:
            selected = [UUID(root.split(":", 1)[1])]
        except ValueError:
            return Subgraph(nodes=[], edges=[])
        nodes.clear()
        edges.clear()
    if root and not selected:
        return Subgraph(nodes=list(nodes.values()), edges=edges, truncated=view.truncated)
    # Distinguish tracked purchases from content attribution. Only expose aggregate counts.
    event = ConversionEvent
    query = (
        select(Campaign.id, Campaign.name, func.count(event.id))
        .join(TrackingLink, TrackingLink.campaign_id == Campaign.id)
        .join(event, event.tracking_id == TrackingLink.id)
        .where(
            scope,
            event.event_type == "PURCHASE",
            event.attribution_type == "TRACKED_DIRECT",
            event.occurred_at <= datetime.now(UTC),
        )
    )
    if root:
        query = query.where(Campaign.id.in_(selected))
    truncated = view.truncated
    for cid, name, total in await db.execute(
        query.group_by(Campaign.id, Campaign.name).order_by(Campaign.id).limit(limit)
    ):
        parent = f"Campaign:{cid}"
        key = f"Conversion:{cid}"
        if len(nodes) + 1 + int(parent not in nodes) > limit:
            truncated = True
            continue
        nodes.setdefault(parent, Node(id=parent, kind="Campaign", label=name))
        nodes[key] = Node(
            id=key,
            kind="Conversion",
            label=f"{total} tracked purchase" + ("s" if total != 1 else ""),
            properties={"purchases": total, "attribution_type": "TRACKED_DIRECT"},
        )
        edges.append(Edge(source=key, target=parent, kind="CONVERTED_FROM"))
    return Subgraph(nodes=list(nodes.values()), edges=edges, truncated=truncated)
