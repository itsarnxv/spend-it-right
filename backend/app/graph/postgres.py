from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.intelligence import GraphEdge, GraphNode

from .contracts import Edge, GraphRepository, Node


class PostgresGraphRepository(GraphRepository):
    def __init__(self, db: AsyncSession):
        self.db = db

    async def upsert(self, nodes, edges, *, replace=False):
        for table, rows in (
            (GraphNode, {n.id: n.model_dump() for n in nodes}),
            (GraphEdge, {e.key: dict(id=e.key, **e.model_dump()) for e in edges}),
        ):
            records = list(rows.values())
            for offset in range(0, len(records), 500):
                stmt = insert(table).values(records[offset : offset + 500])
                await self.db.execute(
                    stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={k: stmt.excluded[k] for k in records[0] if k != "id"},
                    )
                )
            if replace:
                # The cycle owns this projection. Remove observations no longer authorized.
                from sqlalchemy import String, any_, bindparam
                from sqlalchemy.dialects.postgresql import ARRAY

                kept = bindparam("kept", list(rows), type_=ARRAY(String))
                await self.db.execute(
                    delete(table)
                    .where(~(table.id == any_(kept)))
                    .execution_options(synchronize_session=False)
                )

    async def _nodes(self, ids, limit):
        q = select(GraphNode).order_by(GraphNode.id).limit(limit)
        if ids is not None:
            q = q.where(GraphNode.id.in_(ids))
        return [
            Node.model_validate(n, from_attributes=True)
            for n in await self.db.scalars(q.execution_options(populate_existing=True))
        ]

    async def _edges(self, frontier, limit):
        q = (
            select(GraphEdge)
            .where(or_(GraphEdge.source.in_(frontier), GraphEdge.target.in_(frontier)))
            .order_by(GraphEdge.id)
            .limit(limit)
        )
        return [
            Edge.model_validate(e, from_attributes=True)
            for e in await self.db.scalars(q.execution_options(populate_existing=True))
        ]
