"""Common, bounded, bidirectional exploration with directed edges in the response."""

from abc import ABC, abstractmethod
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator

Entity = Literal[
    "Creator",
    "Content",
    "Brand",
    "Advertisement",
    "Trend",
    "Audience",
    "Campaign",
    "Product",
    "Conversion",
]
Relationship = Literal[
    "PUBLISHED",
    "DISCUSSES_TREND",
    "MENTIONS_BRAND",
    "PROMOTES_PRODUCT",
    "RIPPLED_FROM",
    "SHARES_TOPIC_WITH",
    "COMPETES_WITH",
    "CONVERTED_FROM",
]
Evidence = Literal["HASHTAG", "MENTION", "LINK", "CREATOR_SUBMITTED"]


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(min_length=1, max_length=512)
    kind: Entity
    label: str
    properties: dict = Field(default_factory=dict)


class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source: str
    target: str
    kind: Relationship
    evidence_source: Evidence | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    properties: dict = Field(default_factory=dict)

    @property
    def key(self):
        return str(
            uuid5(
                NAMESPACE_URL,
                repr((self.source, self.kind, self.target, self.properties.get("campaign_id"))),
            )
        )

    @model_validator(mode="after")
    def check_evidence(self):
        if self.kind == "RIPPLED_FROM" and (
            self.evidence_source is None or self.confidence is None
        ):
            raise ValueError("A ripple needs evidence and confidence")
        if self.source == self.target:
            raise ValueError("Self links are not supported")
        return self


class Subgraph(BaseModel):
    nodes: list[Node]
    edges: list[Edge]
    truncated: bool = False


class GraphRepository(ABC):
    @abstractmethod
    async def upsert(self, nodes: list[Node], edges: list[Edge], *, replace=False): ...

    @abstractmethod
    async def _nodes(self, ids: list[str] | None, limit: int) -> list[Node]: ...

    @abstractmethod
    async def _edges(self, frontier: list[str], limit: int) -> list[Edge]: ...

    async def explore(self, node_id: str | None = None, depth=2, limit=100) -> Subgraph:
        if not 1 <= depth <= 4 or not 1 <= limit <= 250:
            raise ValueError("Invalid exploration bounds")
        roots = await self._nodes([node_id] if node_id else None, limit + 1)
        nodes = {n.id: n for n in roots[:limit]}
        frontier = sorted(nodes)
        edges = {}
        truncated = len(roots) > limit
        for _ in range(depth):
            if not frontier:
                break
            adjacent = await self._edges(frontier, 4 * limit + 1)
            truncated |= len(adjacent) > 4 * limit
            new = sorted({i for e in adjacent for i in (e.source, e.target)} - nodes.keys())
            room = limit - len(nodes)
            truncated |= len(new) > room
            frontier = new[:room]
            if frontier:
                nodes.update({n.id: n for n in await self._nodes(frontier, room)})
            for e in adjacent:
                if e.source in nodes and e.target in nodes:
                    edges[e.key] = e
        return Subgraph(
            nodes=list(nodes.values()),
            edges=list(edges.values())[: 4 * limit],
            truncated=truncated or len(edges) > 4 * limit,
        )
