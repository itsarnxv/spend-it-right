from contextlib import asynccontextmanager

from neo4j import AsyncGraphDatabase

from backend.app.config import IntelligenceSettings

from .contracts import Edge, GraphRepository, Node, Subgraph
from .neo import Neo4jGraphRepository
from .postgres import PostgresGraphRepository

__all__ = [
    "GraphRepository",
    "Neo4jGraphRepository",
    "PostgresGraphRepository",
    "Node",
    "Edge",
    "Subgraph",
    "repository",
]


@asynccontextmanager
async def repository(db, config: IntelligenceSettings):
    if config.graph_backend == "postgres":
        yield PostgresGraphRepository(db)
        return
    async with AsyncGraphDatabase.driver(
        config.neo4j_url,
        auth=(config.neo4j_user, config.neo4j_password.get_secret_value()),
        connection_timeout=5,
        connection_acquisition_timeout=10,
        max_connection_pool_size=4,
        max_transaction_retry_time=5,
    ) as driver:
        yield Neo4jGraphRepository(driver, config.graph_namespace)
