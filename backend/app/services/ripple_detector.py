"""Directed links point from the responding post back to its predecessor."""

import re
from datetime import timedelta
from typing import Annotated
from uuid import UUID

import numpy as np
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from backend.app.graph import Edge

TAG = re.compile(r"(?<!\w)#[\w]{1,120}(?!\w)")
HANDLE = re.compile(r"(?<![\w@])@[\w.]{1,120}")
LINK = re.compile(r"https://[^\s<>\"']+")
Key = Annotated[str, Field(min_length=1, max_length=150)]


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)
    event_id: Key
    post_id: UUID
    occurred_at: AwareDatetime
    campaign_id: Key
    brand_id: Key
    brand_name: Key
    brand_handle: str | None = Field(default=None, pattern=r"^@[\w.]{1,120}$")
    creator_handle: str | None = Field(default=None, pattern=r"^@[\w.]{1,120}$")
    original: bool = Field(default=False, strict=True)
    hashtags: list[Annotated[str, Field(pattern=r"^#\w{1,120}$")]] = []
    tracked_links: list[Annotated[str, Field(pattern=r"^https://\S{1,2000}$")]] = []
    product: Key | None = None
    audience: Key | None = None
    competitor_ids: list[Key] = []
    submitted_parent_id: UUID | None = None
    converted_from_post_id: UUID | None = None
    predicted: float | None = Field(default=None, ge=0, allow_inf_nan=False, strict=True)
    predicted_at: AwareDatetime | None = None
    embedding: list[FiniteFloat] | None = Field(default=None, min_length=2, max_length=4096)
    encoder: Key | None = None

    @model_validator(mode="after")
    def paired(self):
        if (self.predicted is None) != (self.predicted_at is None):
            raise ValueError("A forecast requires a timestamp")
        if (self.embedding is None) != (self.encoder is None):
            raise ValueError("Embeddings require an encoder identity")
        if self.original and self.submitted_parent_id:
            raise ValueError("An original cannot be a reply")
        if self.post_id in (self.submitted_parent_id, self.converted_from_post_id):
            raise ValueError("Post references must point to a different post")
        return self


def markers(text):
    text = text or ""
    links = {url.rstrip(".,!?)") for url in LINK.findall(text)}
    plain = LINK.sub(" ", text)
    return (
        {tag.casefold() for tag in TAG.findall(plain)},
        {tag.casefold().rstrip(".") for tag in HANDLE.findall(plain)},
        links,
    )


def similarity(left, right):
    if not left or not right or not left.embedding or not right.embedding:
        return None
    if left.encoder != right.encoder or len(left.embedding) != len(right.embedding):
        return None
    a, b = np.array(left.embedding), np.array(right.embedding)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if not denom or not np.isfinite(denom):
        return None
    return float(np.clip((a @ b) / denom, -1, 1))


def detect_ripples(posts, events: list[Observation]) -> tuple[list[Edge], list[dict]]:
    ordered = sorted(posts, key=lambda p: (p.published_at, str(p.id)))
    by_id = {p.id: p for p in ordered}
    tokens = {p.id: markers(p.caption) for p in ordered}
    observed = {(e.campaign_id, e.post_id): e for e in events}
    edges = {}
    reviews = {}
    for root in events:
        if not root.original or root.post_id not in by_id:
            continue
        campaign = root.campaign_id
        start = by_id[root.post_id]
        tags = {tag.casefold() for tag in root.hashtags}
        links = set(root.tracked_links)
        chain = [start]
        for child in ordered:
            if child.published_at <= start.published_at:
                continue
            if child.published_at > start.published_at + timedelta(days=14):
                break
            info = observed.get((campaign, child.id))
            if info and info.original:
                continue
            hashtags, mentions, urls = tokens[child.id]
            parent = None
            if info and info.submitted_parent_id:
                parent = next((p for p in chain if p.id == info.submitted_parent_id), None)
            evidence, score = "CREATOR_SUBMITTED", 1.0
            if not parent:
                for p in reversed(chain):
                    event = observed.get((campaign, p.id))
                    if (
                        p.platform == child.platform
                        and event
                        and event.creator_handle
                        and event.creator_handle.casefold() in mentions
                        and p.published_at < child.published_at
                    ):
                        parent, evidence, score = p, "MENTION", 0.9
                        break
            if not parent and urls & links:
                parent, evidence, score = start, "LINK", 0.95
            if not parent and hashtags & tags:
                parent, evidence, score = start, "HASHTAG", 0.75
            if parent and parent.published_at < child.published_at:
                # Reference the original observation without exposing tracked URLs.
                origin = root
                if evidence == "CREATOR_SUBMITTED":
                    origin = info
                elif evidence == "MENTION":
                    origin = observed[campaign, parent.id]
                edge = Edge(
                    source=f"Content:{child.id}",
                    target=f"Content:{parent.id}",
                    kind="RIPPLED_FROM",
                    confidence=score,
                    evidence_source=evidence,
                    properties={
                        "campaign_id": campaign,
                        "evidence_event_id": origin.event_id,
                        "original": str(start.id),
                        "responding_creator": str(child.creator_id),
                        "parent_creator": str(parent.creator_id),
                    },
                )
                edges[edge.key] = edge
                chain.append(child)
            elif (sim := similarity(root, info)) is not None and sim >= 0.90:
                reviews[campaign, child.id] = {
                    "kind": "SEMANTIC_REVIEW",
                    "cosine": sim,
                    "post_id": str(child.id),
                    "parent_id": str(start.id),
                    "campaign_id": campaign,
                    "encoder": root.encoder,
                }
    return list(edges.values()), list(reviews.values())
