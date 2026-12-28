from collections import defaultdict

from neo4j import AsyncDriver

from .contracts import Edge, GraphRepository, Node


class Neo4jGraphRepository(GraphRepository):
    def __init__(self, driver: AsyncDriver, namespace="spend-it-right"):
        self.driver = driver
        self.namespace = namespace

    async def upsert(self, nodes, edges, *, replace=False):
        vertices = {
            n.id: {"id": n.id, "kind": n.kind, "label": n.label, "data": n.model_dump_json()}
            for n in nodes
        }
        groups = defaultdict(dict)
        for e in edges:
            groups[e.kind][e.key] = {
                "key": e.key,
                "src": e.source,
                "dst": e.target,
                "confidence": e.confidence,
                "evidence": e.evidence_source,
                "data": e.model_dump_json(),
            }

        async def write(tx):
            await (
                await tx.run(
                    """
                UNWIND $batch AS row MERGE (n:Marketing {space:$space,id:row.id})
                SET n.kind=row.kind, n.label=row.label, n.data=row.data""",
                    space=self.namespace,
                    batch=list(vertices.values()),
                )
            ).consume()
            for kind, group in groups.items():
                # Relationship types come exclusively from the validated Literal union.
                query = """
                    UNWIND $batch AS row
                    MATCH (a:Marketing {space:$space,id:row.src}),
                          (b:Marketing {space:$space,id:row.dst})
                    MERGE (a)-[r:TYPE {key:row.key}]->(b)
                    SET r.data=row.data, r.evidence_source=row.evidence,
                        r.confidence=row.confidence RETURN count(r) AS n
                """.replace(":TYPE", ":" + kind)
                result = await tx.run(query, space=self.namespace, batch=list(group.values()))
                if (await result.single())["n"] != len(group):
                    raise ValueError("Missing graph endpoint")
            if replace:
                await (
                    await tx.run(
                        """
                    MATCH (:Marketing {space:$space})-[r]->(:Marketing {space:$space})
                    WHERE NOT r.key IN $keys DELETE r
                """,
                        space=self.namespace,
                        keys=[k for g in groups.values() for k in g],
                    )
                ).consume()
                await (
                    await tx.run(
                        """
                    MATCH (n:Marketing {space:$space}) WHERE NOT n.id IN $ids DELETE n
                """,
                        space=self.namespace,
                        ids=list(vertices),
                    )
                ).consume()

        async with self.driver.session() as session:
            await (
                await session.run("""
                CREATE CONSTRAINT marketing_identity IF NOT EXISTS
                FOR (n:Marketing) REQUIRE (n.space,n.id) IS UNIQUE
            """)
            ).consume()
            await session.execute_write(write)

    async def _nodes(self, ids, limit):
        async with self.driver.session() as session:
            rows = await session.run(
                """
                MATCH (n:Marketing {space:$space}) WHERE $ids IS NULL OR n.id IN $ids
                RETURN n.data AS data ORDER BY n.id LIMIT $limit
            """,
                space=self.namespace,
                ids=ids,
                limit=limit,
            )
            return [Node.model_validate_json(row["data"]) async for row in rows]

    async def _edges(self, frontier, limit):
        async with self.driver.session() as session:
            rows = await session.run(
                """
                MATCH (a:Marketing {space:$space})-[r]-(b:Marketing {space:$space})
                WHERE a.id IN $ids RETURN DISTINCT r.key AS key,r.data AS data
                ORDER BY key LIMIT $limit
            """,
                space=self.namespace,
                ids=frontier,
                limit=limit,
            )
            return [Edge.model_validate_json(row["data"]) async for row in rows]
