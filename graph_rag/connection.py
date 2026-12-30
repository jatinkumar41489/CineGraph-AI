from neo4j import GraphDatabase
from langchain_neo4j import Neo4jGraph
import os
from rich import print


# For Graph Database Connection

graph = Neo4jGraph(
    url=os.getenv("NEO4J_URI"),
    username=os.getenv("NEO4J_USERNAME"),
    password=os.getenv("NEO4J_PASSWORD"),
    database=os.getenv("NEO4J_DATABASE")
)


# Graph Query and Constraints

# Check for legacy unique-title constraint without destructively dropping it.
# New composite key (m.movieKey) allows same-title movies from different years.
_legacy_title_unique = False


try:
    _constraints = graph.query("SHOW CONSTRAINTS")
    for _c in _constraints:
        _labels = _c.get("labelsOrTypes") or []
        _props = _c.get("properties") or []
        _ctype = str(_c.get("type", "")).upper()
        if "Movie" in _labels and _props == ["title"] and "UNIQUENESS" in _ctype:
            _legacy_title_unique = True
            print(
                "[Migration Notice] Existing Neo4j UNIQUE constraint on Movie(title) detected. "
                "It was NOT dropped automatically. To store same-title movies with different "
                "release years as separate nodes, run the documented manual migration steps "
                "after approval."
            )
            break
except Exception as _err:
    print(f"[Migration Notice] Could not inspect Neo4j constraints: {_err}")

graph.query("CREATE CONSTRAINT IF NOT EXISTS FOR (m:Movie) REQUIRE m.movieKey IS UNIQUE")
graph.query("CREATE CONSTRAINT IF NOT EXISTS FOR (p:Person) REQUIRE p.name IS UNIQUE")
graph.query("CREATE CONSTRAINT IF NOT EXISTS FOR (g:Genre) REQUIRE g.name IS UNIQUE")


# For Read-Only Graph Query Validation

# Optional separate credentials for a database read-only user.
# Existing credentials are reused when these variables are not set.

read_driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(
        os.getenv("NEO4J_READ_USERNAME") or os.getenv("NEO4J_USERNAME"),
        os.getenv("NEO4J_READ_PASSWORD") or os.getenv("NEO4J_PASSWORD")
    ),
    max_transaction_retry_time=0
)
