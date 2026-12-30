from neo4j import Query
from langchain_neo4j.chains.graph_qa.cypher import extract_cypher
import json
import os
from rich import print
import re
from graph_rag.connection import read_driver
from langchain_core.tools import tool


# Graph Tool

@tool
def graph_tool(cypher_query: str) -> str:
    """
    Retrieve structured movie facts, counts and cross-movie relationships.
    For specific named movie lookups prefer movie_tool.
    Schema:
    (:Person {name})-[:DIRECTED]->(:Movie {title, releaseYear, origin, wikiPage})
    (:Person {name})-[:ACTED_IN]->(:Movie {title, releaseYear, origin, wikiPage})
    (:Movie)-[:HAS_GENRE]->(:Genre {name})
    Generate a single read-only MATCH query. No CALL, writes or external
    resources. Use specific aliases and avoid huge result sets. For counts,
    count DISTINCT movies if the pattern can produce duplicates.
    """
    print("Graph Tool Calling .....")

    try:
        clean_cypher = extract_cypher(cypher_query).strip().rstrip(";").strip()

        # For Cypher Guardrails

        if not re.match(r"^(?:MATCH|OPTIONAL\s+MATCH|WITH|UNWIND)\b",
                        clean_cypher, re.I):
            return "Error executing Cypher query: Only read query patterns are allowed."

        # Conservative clause restriction; EXPLAIN also checks the query type.
        if re.search(r"\b(?:CALL|LOAD\s+CSV|USE|CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|ALTER|GRANT|DENY|REVOKE|FOREACH|INSERT)\b",
                     clean_cypher, re.I):
            return "Error executing Cypher query: Unsupported or potentially mutating clause."

        database = os.getenv("NEO4J_DATABASE") or "neo4j"
        _, summary, _ = read_driver.execute_query(
            Query("EXPLAIN " + clean_cypher, timeout=10),
            database_=database,
            routing_="r"
        )

        if summary.query_type != "r":
            return "Error executing Cypher query: Query is not read-only."

        print(f"Executing Cypher -> {clean_cypher}")
        records, _, _ = read_driver.execute_query(
            Query(clean_cypher, timeout=15),
            database_=database,
            routing_="r"
        )

        rows = [record.data() for record in records]
        if not rows:
            return "No graph records found for this query."

        # For Complete Graph Retrieval Without Silent Truncation

        return json.dumps(
            {"records": rows, "returned": len(rows)},
            ensure_ascii=False,
            default=str
        )

    except Exception as e:
        print(f"Neo4j Error: {e}")
        return f"Error executing Cypher query: {e}"
