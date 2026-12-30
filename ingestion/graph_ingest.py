from langchain_community.document_loaders import CSVLoader
from collections import Counter
from neo4j import GraphDatabase
from pathlib import Path
import csv
import json
import os
from rich import print
import re
import config  # loads .env


def _verify_neo4j_movies(neo4j_graph, expected_movie_keys):
    """
    Compare expected composite movieKey identities from the CSV against all
    Movie nodes in Neo4j. Never deletes records. Returns a structured report.
    """
    rows = neo4j_graph.query(
        """
        MATCH (m:Movie)
        RETURN m.movieKey AS movieKey, m.title AS title, m.releaseYear AS releaseYear
        """
    ) or []

    key_counts = Counter()
    invalid_nodes = []
    for row in rows:
        mk = row.get("movieKey")
        if mk is None or not str(mk).strip():
            invalid_nodes.append({
                "title": row.get("title"),
                "releaseYear": row.get("releaseYear"),
            })
        else:
            key_counts[str(mk).strip()] += 1

    existing_keys = set(key_counts.keys())
    duplicate_keys = sorted([k for k, c in key_counts.items() if c > 1])
    matching_keys = expected_movie_keys & existing_keys
    missing_keys = expected_movie_keys - existing_keys
    extra_keys = existing_keys - expected_movie_keys

    is_clean = (
        len(missing_keys) == 0
        and len(extra_keys) == 0
        and len(invalid_nodes) == 0
        and len(duplicate_keys) == 0
    )

    return {
        "expected": len(expected_movie_keys),
        "existing": len(rows),
        "matching": len(matching_keys),
        "missing": len(missing_keys),
        "extra": len(extra_keys),
        "invalid": len(invalid_nodes),
        "duplicates": len(duplicate_keys),
        "missing_keys": sorted(missing_keys),
        "extra_keys": sorted(extra_keys),
        "duplicate_keys": duplicate_keys,
        "invalid_nodes": invalid_nodes,
        "is_clean": is_clean,
    }


def _print_neo4j_verification_report(report):
    print(
        f"Neo4j MovieKey Verification -> Expected: {report['expected']} | "
        f"Existing: {report['existing']} | Matching: {report['matching']} | "
        f"Missing: {report['missing']} | Extra/Stale: {report['extra']} | "
        f"Invalid: {report['invalid']} | Duplicates: {report['duplicates']}"
    )
    if report["extra_keys"]:
        preview = ", ".join(report["extra_keys"][:10])
        suffix = "..." if len(report["extra_keys"]) > 10 else ""
        print(f"Extra/stale movieKey records (NOT deleted automatically): {preview}{suffix}")
    if report["invalid_nodes"]:
        print(f"Nodes missing valid movieKey (NOT deleted automatically): {len(report['invalid_nodes'])}")
    if report["duplicate_keys"]:
        print(f"Duplicate movieKey values detected: {', '.join(report['duplicate_keys'][:10])}")


def run_relationship_repair():
    import datetime

    repair_csv_path = Path("data/wiki_movie_plots_deduped.csv")
    if not repair_csv_path.is_file():
        raise SystemExit(f"CSV not found: {repair_csv_path.resolve()}")

    neo4j_uri = os.getenv("NEO4J_URI")
    neo4j_username = os.getenv("NEO4J_USERNAME")
    neo4j_password = os.getenv("NEO4J_PASSWORD")
    neo4j_database = os.getenv("NEO4J_DATABASE") or "neo4j"
    if not all([neo4j_uri, neo4j_username, neo4j_password]):
        raise SystemExit("Missing NEO4J_URI, NEO4J_USERNAME, or NEO4J_PASSWORD in .env")

    repair_limit = 1000
    repair_loader = CSVLoader(
        file_path=str(repair_csv_path),
        encoding="utf-8",
        content_columns=["Plot"],
        metadata_columns=[
            "Release Year", "Title", "Origin/Ethnicity",
            "Director", "Cast", "Genre", "Wiki Page"
        ],
    )
    repair_docs = repair_loader.load()
    repair_docs = [
        doc for doc in repair_docs
        if doc.metadata.get("Origin/Ethnicity") == "Bollywood"
    ][:repair_limit]

    # Match the existing main-file parsing and movieKey rules exactly.
    def _repair_year(value):
        if value is None or isinstance(value, bool):
            return None
        raw = str(value).strip()
        if not raw or raw.casefold() in {"none", "null", "unknown", "nan"}:
            return None
        if re.fullmatch(r"\d+(?:\.0+)?", raw):
            try:
                return int(float(raw))
            except (TypeError, ValueError, OverflowError):
                return None
        return None

    def _repair_key(title, year):
        normalized_title = re.sub(r"\s+", " ", (title or "Unknown").strip().casefold())
        normalized_year = _repair_year(year)
        return f"{normalized_title}::{normalized_year if normalized_year is not None else 'unknown'}"

    expected_by_key = {}
    for doc in repair_docs:
        meta = doc.metadata
        title = (meta.get("Title") or "Unknown").strip()
        if not title:
            continue
        year = _repair_year(meta.get("Release Year"))
        movie_key = _repair_key(title, year)
        item = expected_by_key.setdefault(movie_key, {
            "movieKey": movie_key,
            "title": title,
            "year": year,
            "source_rows": 0,
            "actors": set(),
            "directors": set(),
            "genres": set(),
            "actors_source_present": False,
            "directors_source_present": False,
        })
        item["source_rows"] += 1

        cast_raw = (meta.get("Cast") or "").strip()
        if cast_raw and cast_raw.casefold() != "unknown":
            item["actors_source_present"] = True
            item["actors"].update(
                name.strip() for name in cast_raw.split(",")
                if name.strip() and name.strip().casefold() != "unknown"
            )

        director_raw = (meta.get("Director") or "").strip()
        if director_raw and director_raw.casefold() != "unknown":
            item["directors_source_present"] = True
            item["directors"].update(
                name.strip() for name in director_raw.split(",")
                if name.strip() and name.strip().casefold() != "unknown"
            )

        # Preserve original ingestion semantics: Genre is one complete string,
        # lowercased; do not split comma-separated genre text.
        genre = (meta.get("Genre") or "Unknown").strip().lower() or "unknown"
        item["genres"].add(genre)

    driver = GraphDatabase.driver(
        neo4j_uri,
        auth=(neo4j_username, neo4j_password),
    )

    def _read_relationships(session, movie_key):
        result = session.run(
            """
            MATCH (m:Movie {movieKey: $movieKey})
            OPTIONAL MATCH (a:Person)-[:ACTED_IN]->(m)
            WITH m, collect(DISTINCT a.name) AS actors
            OPTIONAL MATCH (d:Person)-[:DIRECTED]->(m)
            WITH m, actors, collect(DISTINCT d.name) AS directors
            OPTIONAL MATCH (m)-[:HAS_GENRE]->(g:Genre)
            RETURN m.title AS title, m.releaseYear AS releaseYear,
                   actors, directors, collect(DISTINCT g.name) AS genres
            """,
            movieKey=movie_key,
        ).single()
        if result is None:
            return None
        return {
            "title": result["title"],
            "releaseYear": result["releaseYear"],
            "actors": sorted(x for x in (result["actors"] or []) if x is not None),
            "directors": sorted(x for x in (result["directors"] or []) if x is not None),
            "genres": sorted(x for x in (result["genres"] or []) if x is not None),
        }

    try:
        with driver.session(database=neo4j_database) as session:
            discrepancy_keys = []
            audit_rows = []
            snapshots = {}

            for movie_key, expected in sorted(expected_by_key.items()):
                actual = _read_relationships(session, movie_key)
                if actual is None:
                    audit_rows.append({
                        "movieKey": movie_key,
                        "title": expected["title"],
                        "relationship": "MOVIE_NODE",
                        "status": "MISSING_MOVIE_NODE",
                        "expected": expected["title"],
                        "actual": "",
                        "extra_in_neo4j": "",
                        "missing_from_neo4j": expected["title"],
                        "source_rows": expected["source_rows"],
                    })
                    continue

                snapshots[movie_key] = {
                    "title": actual["title"],
                    "releaseYear": actual["releaseYear"],
                    "actors": actual["actors"],
                    "directors": actual["directors"],
                    "genres": actual["genres"],
                }

                category_specs = [
                    ("ACTORS", "actors", expected["actors"], actual["actors"], expected["actors_source_present"]),
                    ("DIRECTORS", "directors", expected["directors"], actual["directors"], expected["directors_source_present"]),
                    ("GENRES", "genres", expected["genres"], actual["genres"], True),
                ]
                has_repairable_mismatch = False
                for label, key, expected_values, actual_values, source_present in category_specs:
                    expected_set = set(expected_values)
                    actual_set = set(actual_values)
                    missing = sorted(expected_set - actual_set)
                    extra = sorted(actual_set - expected_set)
                    if not source_present:
                        status = "SKIPPED_SOURCE_EMPTY_PRESERVE_EXISTING"
                    elif missing or extra:
                        status = "MISMATCH_REPAIRABLE"
                        has_repairable_mismatch = True
                    else:
                        status = "MATCH"
                    audit_rows.append({
                        "movieKey": movie_key,
                        "title": expected["title"],
                        "relationship": label,
                        "status": status,
                        "expected": " | ".join(sorted(expected_set)),
                        "actual": " | ".join(sorted(actual_set)),
                        "missing_from_neo4j": " | ".join(missing),
                        "extra_in_neo4j": " | ".join(extra),
                        "source_rows": expected["source_rows"],
                    })
                if has_repairable_mismatch:
                    discrepancy_keys.append(movie_key)

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            audit_path = Path(f"neo4j_relationship_repair_audit_{timestamp}.csv")
            fieldnames = [
                "movieKey", "title", "relationship", "status", "expected",
                "actual", "missing_from_neo4j", "extra_in_neo4j", "source_rows"
            ]
            with audit_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(audit_rows)

            backup_path = Path(f"neo4j_relationship_backup_{timestamp}.json")
            backup_payload = {
                "created_at": datetime.datetime.now().isoformat(),
                "database": neo4j_database,
                "scope": "All existing relationships for the first 1000 Bollywood CSV rows",
                "movie_count": len(snapshots),
                "relationships": snapshots,
            }
            backup_path.write_text(
                json.dumps(backup_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            apply_requested = os.getenv("APPLY_RELATIONSHIP_REPAIR", "").strip() == "YES"
            print("\nRELATIONSHIP REPAIR AUDIT COMPLETE")
            print(f"CSV Bollywood rows checked: {len(repair_docs)}")
            print(f"Unique movieKeys checked: {len(expected_by_key)}")
            print(f"Movies with repairable relationship mismatches: {len(discrepancy_keys)}")
            print(f"Audit report: {audit_path.resolve()}")
            print(f"Pre-repair backup: {backup_path.resolve()}")

            if not apply_requested:
                print("READ-ONLY DRY RUN: no Neo4j writes were executed.")
                print("Review the audit CSV and backup JSON. Apply only after explicit approval.")
            else:
                # Reconcile only categories with non-empty source metadata.
                # Empty/Unknown Cast or Director fields are treated as unknown,
                # so existing relationships in those categories are preserved.
                repaired_movies = 0

                def _repair_movie_transaction(tx, movie_key, expected):
                    # Each Movie's relationship reconciliation is atomic.
                    if expected["actors_source_present"]:
                        tx.run(
                            "MATCH (p:Person)-[r:ACTED_IN]->(m:Movie {movieKey:$movieKey}) DELETE r",
                            movieKey=movie_key,
                        )
                        for actor in sorted(expected["actors"]):
                            tx.run(
                                "MATCH (m:Movie {movieKey:$movieKey}) "
                                "MERGE (p:Person {name:$name}) MERGE (p)-[:ACTED_IN]->(m)",
                                movieKey=movie_key, name=actor,
                            )
                    if expected["directors_source_present"]:
                        tx.run(
                            "MATCH (p:Person)-[r:DIRECTED]->(m:Movie {movieKey:$movieKey}) DELETE r",
                            movieKey=movie_key,
                        )
                        for director in sorted(expected["directors"]):
                            tx.run(
                                "MATCH (m:Movie {movieKey:$movieKey}) "
                                "MERGE (p:Person {name:$name}) MERGE (p)-[:DIRECTED]->(m)",
                                movieKey=movie_key, name=director,
                            )
                    # Genre follows the original ingestion fallback semantics,
                    # so even 'unknown' is a source value and can be reconciled.
                    tx.run(
                        "MATCH (m:Movie {movieKey:$movieKey})-[r:HAS_GENRE]->(:Genre) DELETE r",
                        movieKey=movie_key,
                    )
                    for genre in sorted(expected["genres"]):
                        tx.run(
                            "MATCH (m:Movie {movieKey:$movieKey}) "
                            "MERGE (g:Genre {name:$name}) MERGE (m)-[:HAS_GENRE]->(g)",
                            movieKey=movie_key, name=genre,
                        )

                for movie_key in discrepancy_keys:
                    session.execute_write(
                        _repair_movie_transaction,
                        movie_key,
                        expected_by_key[movie_key],
                    )
                    repaired_movies += 1

                print(f"REPAIR EXECUTED for {repaired_movies} Movie nodes.")
                print("Person, Genre, and Movie nodes were not deleted; only targeted relationships were reconciled.")
                print("Run the repair mode again WITHOUT APPLY_RELATIONSHIP_REPAIR=YES to verify the result.")
    finally:
        driver.close()

    raise SystemExit(0)


if __name__ == "__main__" and os.getenv("RELATIONSHIP_REPAIR_MODE", "0").strip() == "1":
    run_relationship_repair()
