"""Derive the live graph only from observations the caller is authorized to read."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from backend.app.graph import Edge, Node
from backend.app.services.ripple_detector import detect_ripples, markers


@dataclass
class Projection:
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: dict[str, Edge] = field(default_factory=dict)
    topics: dict = field(default_factory=lambda: defaultdict(set))
    creators: dict = field(default_factory=lambda: defaultdict(set))
    reviews: list = field(default_factory=list)

    def node(self, kind, key, label=None, **props):
        identity = f"{kind}:{key}"
        if label or identity not in self.nodes:
            self.nodes[identity] = Node(
                id=identity, kind=kind, label=label or str(key), properties=props
            )
        return identity

    def link(self, a, kind, b, **props):
        edge = Edge(source=a, target=b, kind=kind, properties=props)
        self.edges[edge.key] = edge


def project(posts, events, ads) -> Projection:
    graph = Projection()
    brand_handles = {}
    products = {}
    for ad in ads:
        key = ad.brand_id or f"name:{ad.advertiser_name.casefold()}"
        brand = graph.node("Brand", key, ad.advertiser_name)
        item = graph.node(
            "Advertisement",
            f"{ad.platform}:{ad.ad_external_id}",
            ad.advertiser_name,
            platform=ad.platform,
            data_source_label=ad.data_source_label,
            private_spend_available=False,
        )
        graph.link(brand, "PUBLISHED", item)
        if ad.product_category:
            graph.link(item, "DISCUSSES_TREND", graph.node("Trend", ad.product_category.casefold()))

    platforms = {p.id: p.platform for p in posts}
    for event in events:
        brand = graph.node("Brand", event.brand_id, event.brand_name)
        campaign = graph.node("Campaign", event.campaign_id)
        graph.link(campaign, "MENTIONS_BRAND", brand)
        if event.brand_handle:
            brand_handles[platforms[event.post_id], event.brand_handle.casefold()] = brand
        if event.audience:
            graph.link(
                campaign,
                "SHARES_TOPIC_WITH",
                graph.node("Audience", event.audience),
                basis="campaign audience",
            )
        if event.product:
            products[event.product.casefold()] = graph.node(
                "Product", event.product.casefold(), event.product
            )
            graph.link(campaign, "PROMOTES_PRODUCT", products[event.product.casefold()])
        for other in set(event.competitor_ids) - {event.brand_id}:
            graph.link(brand, "COMPETES_WITH", graph.node("Brand", other), basis="campaign record")

    records = defaultdict(list)
    for event in events:
        records[event.post_id].append(event)
    ids = {p.id for p in posts}
    for post in posts:
        creator = graph.node("Creator", post.creator_id)
        content = graph.node(
            "Content",
            post.id,
            post.external_post_id,
            media_format=post.media_format,
            platform=post.platform.value,
            published_at=post.published_at.isoformat(),
        )
        graph.link(creator, "PUBLISHED", content)
        tags, handles, _ = markers(post.caption)
        if post.topic_id:
            tags.add(str(post.topic_id))
        for topic in sorted(tags):
            graph.topics[post.id].add(topic)
            graph.creators[topic].add(creator)
            graph.link(content, "DISCUSSES_TREND", graph.node("Trend", topic))
        for handle in sorted(handles):
            if brand := brand_handles.get((post.platform, handle)):
                graph.link(content, "MENTIONS_BRAND", brand, basis=handle)
        for event in records[post.id]:
            if event.original:
                graph.link(f"Campaign:{event.campaign_id}", "PUBLISHED", content)
                graph.link(
                    content,
                    "MENTIONS_BRAND",
                    f"Brand:{event.brand_id}",
                    basis="campaign attribution",
                )
                if event.product:
                    graph.link(content, "PROMOTES_PRODUCT", products[event.product.casefold()])
            if event.converted_from_post_id in ids:
                graph.link(
                    content,
                    "CONVERTED_FROM",
                    f"Content:{event.converted_from_post_id}",
                    event_id=event.event_id,
                )
        for term, product in products.items():
            if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", (post.caption or "").casefold()):
                graph.link(content, "SHARES_TOPIC_WITH", product, basis="product mention")
    # Skip ubiquitous topics to bound pair expansion and avoid uninformative matches.
    for topic, creators in graph.creators.items():
        if 2 <= len(creators) <= 50:
            for left, right in combinations(sorted(creators), 2):
                graph.link(left, "SHARES_TOPIC_WITH", right, topic=topic)
    ripples, graph.reviews = detect_ripples(posts, events)
    graph.edges.update({e.key: e for e in ripples})
    return graph
