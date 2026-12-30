from langchain_community.document_loaders import CSVLoader
from pathlib import Path
from langchain_text_splitters import RecursiveCharacterTextSplitter
from ingestion.vector_ingest import _compute_chunk_ids
from graph_rag.connection import _legacy_title_unique
from ingestion.graph_ingest import _print_neo4j_verification_report
from ingestion.vector_ingest import _verify_and_find_missing_vectors
from ingestion.graph_ingest import _verify_neo4j_movies
from config import csv_path
from graph_rag.connection import graph
import hashlib
from rag.vector_store import index
import json
from config import limit
from rich import print
import re
from rag.vector_store import vector_store


INGEST_STATE_FILE = Path(".ingestion_state.json")


def _load_ingestion_state():
    try:
        if INGEST_STATE_FILE.exists():
            return json.loads(INGEST_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {}


def _save_ingestion_state(state):
    try:
        INGEST_STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError as error:
        print(f"Warning: could not save ingestion state: {error}")


def _csv_fingerprint(path: str):
    """Content-based fingerprint so same-size/same-mtime edits are detected."""
    p = Path(path)
    if not p.is_file():
        return None

    digest = hashlib.sha256()
    with p.open("rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)

    return {"sha256": digest.hexdigest(), "limit": limit}


def _normalize_release_year(year):
    """Return a canonical integer year for int, float, and CSV string values."""
    if year is None or isinstance(year, bool):
        return None
    raw_year = str(year).strip()
    if not raw_year or raw_year.casefold() in {"none", "null", "unknown", "nan"}:
        return None
    if re.fullmatch(r"\d+(?:\.0+)?", raw_year):
        try:
            return int(float(raw_year))
        except (TypeError, ValueError, OverflowError):
            return None
    return None


def _make_movie_key(title: str, year) -> str:
    """Deterministic composite identity key distinguishing same-title movies by release year."""
    norm_title = re.sub(r"\s+", " ", (title or "Unknown").strip().casefold())
    norm_year = _normalize_release_year(year)
    return f"{norm_title}::{norm_year if norm_year is not None else 'unknown'}"


def run_ingestion():
    neo4j_count = graph.query("MATCH (m:Movie) RETURN count(m) AS total")[0]["total"]
    vector_count = index.describe_index_stats().total_vector_count

    current_fp = _csv_fingerprint(csv_path)
    saved_state = _load_ingestion_state()

    graph_complete = False
    vector_complete = False

    if current_fp is None:
        print(f"Warning: CSV dataset '{csv_path}' not found. Skipping ingestion check.")
    else:
        loader = CSVLoader(
            file_path=csv_path,
            encoding="utf-8",
            content_columns=["Plot"],
            metadata_columns=[
                "Release Year",
                "Title",
                "Origin/Ethnicity",
                "Director",
                "Cast",
                "Genre",
                "Wiki Page"
            ]
        )

        docs = loader.load()

        # Filter Bollywood Movies
        bollywood_docs = [
            doc for doc in docs
            if doc.metadata.get("Origin/Ethnicity") == "Bollywood"
        ][:limit]

        if bollywood_docs:
            print(bollywood_docs[-1])

        # Compute expected unique composite movie keys (title + release year)
        expected_movie_keys = {
            _make_movie_key(doc.metadata.get("Title", "Unknown"), doc.metadata.get("Release Year"))
            for doc in bollywood_docs
            if doc.metadata.get("Title", "").strip()
        }
        expected_unique_movies = len(expected_movie_keys)

        # Split documents into chunks and compute deterministic expected vector IDs
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=400,
            chunk_overlap=50
        )
        plot_chunks = text_splitter.split_documents(bollywood_docs)
        expected_ids = _compute_chunk_ids(plot_chunks)
        expected_vector_chunks = len(expected_ids)

        # 1. Verify exact expected vector IDs in Pinecone (ignores unrelated vectors)
        missing_ids = _verify_and_find_missing_vectors(index, expected_ids, batch_size=100)
        vector_complete = (len(missing_ids) == 0)

        if not vector_complete:
            print(f"Vector ingestion incomplete: {len(missing_ids)}/{expected_vector_chunks} expected vectors missing.")
            missing_set = set(missing_ids)
            batch_size = 100
            missing_pairs = [
                (doc, vid) for doc, vid in zip(plot_chunks, expected_ids)
                if vid in missing_set
            ]
            for i in range(0, len(missing_pairs), batch_size):
                batch_pairs = missing_pairs[i:i + batch_size]
                new_docs = [p[0] for p in batch_pairs]
                new_ids = [p[1] for p in batch_pairs]
                vector_store.add_documents(new_docs, ids=new_ids)
                print(f"Uploaded missing vectors: {min(i + batch_size, len(missing_pairs))}/{len(missing_pairs)}")

            # Re-verify expected IDs exist after upload
            remaining_missing = _verify_and_find_missing_vectors(index, expected_ids, batch_size=100)
            vector_complete = (len(remaining_missing) == 0)
            print(f"Vector verification: {'COMPLETE' if vector_complete else f'{len(remaining_missing)} still missing'}")
        else:
            print(f"Vector db already complete (verified all {expected_vector_chunks} expected IDs; index total={vector_count})")

        # 2. Check graph completeness independently using composite movieKey (title + year)
        # Reports missing, extra/stale, invalid, and duplicate identities without deleting data.
        neo4j_report = _verify_neo4j_movies(graph, expected_movie_keys)
        _print_neo4j_verification_report(neo4j_report)
        missing_movie_keys = set(neo4j_report["missing_keys"])
        graph_complete = (
            saved_state.get("graph_complete") is True
            and saved_state.get("fingerprint") == current_fp
            and neo4j_report["is_clean"]
            and not _legacy_title_unique
        )

        if not graph_complete:
            cypher_query = """
            UNWIND $rows AS row

            MERGE (m:Movie {movieKey: row.movieKey})
            SET m.title = row.title,
                m.releaseYear = row.year,
                m.origin = row.origin,
                m.wikiPage = row.wikiPage

            MERGE (g:Genre {name: row.genre})
            MERGE (m)-[:HAS_GENRE]->(g)

            FOREACH (dName IN row.directors |
                MERGE (d:Person {name: dName})
                MERGE (d)-[:DIRECTED]->(m)
            )

            FOREACH (aName IN row.actors |
                MERGE (a:Person {name: aName})
                MERGE (a)-[:ACTED_IN]->(m)
            )
            """

            print("Graph db starting")

            graph_rows = []
            for doc in bollywood_docs:
                meta = doc.metadata
                title_val = meta.get("Title", "Unknown").strip()
                year_val = _normalize_release_year(meta.get("Release Year"))

                directors = [
                    d.strip() for d in meta.get("Director", "").split(",")
                    if d.strip() and d.lower() != "unknown"
                ]

                actors = [
                    a.strip() for a in meta.get("Cast", "").split(",")
                    if a.strip() and a.lower() != "unknown"
                ]

                movie_key = _make_movie_key(title_val, year_val)
                if movie_key not in missing_movie_keys:
                    continue

                params = {
                    "movieKey": movie_key,
                    "title": title_val,
                    "year": year_val,
                    "origin": meta.get("Origin/Ethnicity", "Unknown"),
                    "wikiPage": meta.get("Wiki Page", ""),
                    "genre": meta.get("Genre", "Unknown").strip().lower() or "unknown",
                    "directors": directors,
                    "actors": actors
                }

                graph_rows.append(params)

            if _legacy_title_unique:
                print(
                    "[Migration Notice] Skipping composite-key MERGE until the legacy UNIQUE "
                    "constraint on Movie(title) is manually migrated to Movie(movieKey)."
                )
                graph_complete = False
            elif graph_rows:
                for i in range(0, len(graph_rows), 100):
                    graph.query(
                        cypher_query,
                        params={"rows": graph_rows[i:i + 100]}
                    )
                    print(f"Graph Processed: {min(i + 100, len(graph_rows))}/{len(graph_rows)}")

                neo4j_count = graph.query("MATCH (m:Movie) RETURN count(m) AS total")[0]["total"]
                neo4j_report = _verify_neo4j_movies(graph, expected_movie_keys)
                _print_neo4j_verification_report(neo4j_report)
                missing_movie_keys = set(neo4j_report["missing_keys"])
                graph_complete = neo4j_report["is_clean"]
                print("Graph db dumped/loading done")
            else:
                # No expected movies are missing. Keep reporting stale/invalid/duplicate
                # records, but do not repeatedly MERGE the entire expected dataset.
                graph_complete = neo4j_report["is_clean"]
                print("No missing expected Movie keys; skipped unnecessary Neo4j re-ingestion.")
        else:
            print(f"Graph db already complete g->{neo4j_count}")

        _save_ingestion_state({
            "fingerprint": current_fp,
            "expected_unique_movies": expected_unique_movies,
            "expected_vector_chunks": expected_vector_chunks,
            "graph_complete": graph_complete,
            "vector_complete": vector_complete,
            "neo4j_extra_count": neo4j_report["extra"],
            "neo4j_missing_count": neo4j_report["missing"],
            "neo4j_invalid_count": neo4j_report["invalid"],
            "neo4j_duplicate_count": neo4j_report["duplicates"],
        })
