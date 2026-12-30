from chat import memory
from config import MOVIE_TITLES_CACHE_TTL
from ingestion.loader import _normalize_release_year
from utils.cache import cache_get
from utils.cache import cache_lock
from utils.cache import cache_put
import difflib
from utils.cache import entity_cache
from graph_rag.connection import graph
from chat.language import localized_text
from rich import print
import re
import time


_movie_titles_cache = {"expires": 0.0, "rows": []}


def refresh_movie_titles_cache(force: bool = True):
    """Safely fetch and cache canonical (Title, Year) pairs from Neo4j."""
    now = time.monotonic()
    with cache_lock:
        if not force and _movie_titles_cache["rows"] and now < _movie_titles_cache["expires"]:
            return list(_movie_titles_cache["rows"])

    try:
        rows = graph.query(
            """
            MATCH (m:Movie)
            RETURN DISTINCT m.title AS Title, m.releaseYear AS Year
            ORDER BY Title, Year
            """
        )
        if rows:
            with cache_lock:
                _movie_titles_cache["rows"] = list(rows)
                _movie_titles_cache["expires"] = time.monotonic() + MOVIE_TITLES_CACHE_TTL
        return list(rows) if rows else list(_movie_titles_cache["rows"])
    except Exception as error:
        print(f"Movie title cache refresh error: {error}")
        with cache_lock:
            return list(_movie_titles_cache["rows"])


def _normalize_movie_title(title: str) -> str:
    """Normalize case, extra whitespace, and punctuation for reliable movie matching."""
    text = (title or "").strip().casefold()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _find_fuzzy_movie_candidates(title: str, release_year=None, limit_results: int = 5):
    """
    Lightweight difflib-based fuzzy matching using the cached movie title list.
    Returns a single confident match only when similarity is high (>= 0.86),
    clearly separated from the runner-up (>= 0.08 gap), and unambiguous on year.
    """
    target = _normalize_movie_title(title)
    if len(target) < 3:
        return []

    rows = refresh_movie_titles_cache(force=False)
    if not rows:
        return []

    scored = []
    for row in rows:
        cand_title = str(row.get("Title", "")).strip()
        if not cand_title:
            continue
        if release_year is not None and row.get("Year") != release_year:
            continue
        score = difflib.SequenceMatcher(None, target, _normalize_movie_title(cand_title)).ratio()
        if score >= 0.65:
            scored.append({"Title": cand_title, "Year": row.get("Year"), "score": score})

    if not scored:
        return []

    scored.sort(key=lambda x: (-x["score"], x["Title"].casefold()))
    best = scored[0]
    distinct_other = [s for s in scored[1:] if s["Title"].casefold() != best["Title"].casefold()]
    runner_up_score = distinct_other[0]["score"] if distinct_other else 0.0

    # High-confidence unique match
    if best["score"] >= 0.86 and (best["score"] - runner_up_score) >= 0.08:
        same_title = [s for s in scored if s["Title"].casefold() == best["Title"].casefold()]
        return [same_title[0]] if len(same_title) == 1 else same_title[:limit_results]

    # Otherwise return plausible candidates for clarification (never guess silently)
    return [s for s in scored if s["score"] >= max(0.65, best["score"] - 0.18)][:limit_results]


def resolve_movie(title, release_year=None, response_language="English"):
    title = title.strip()
    if not title:
        return {"status": "missing", "message": localized_text("movie_title_required", response_language)}

    release_year = _normalize_release_year(release_year)
    key = (_normalize_movie_title(title) or title.casefold(), release_year, response_language)
    cached = cache_get(entity_cache, key)

    if cached is not None:
        return cached

    rows = graph.query(
        """
        MATCH (m:Movie)
        WHERE toLower(m.title) = toLower($title)
        OPTIONAL MATCH (a:Person)-[:ACTED_IN]->(m)
        WITH m, collect(DISTINCT a.name) AS Cast
        OPTIONAL MATCH (d:Person)-[:DIRECTED]->(m)
        WITH m, Cast, collect(DISTINCT d.name) AS Directors
        OPTIONAL MATCH (m)-[:HAS_GENRE]->(g:Genre)
        RETURN m.movieKey AS MovieKey, m.title AS Title, m.releaseYear AS Year,
               Cast, Directors, collect(DISTINCT g.name) AS Genres
        ORDER BY Year
        """,
        params={"title": title}
    )

    # For Unavailable or Ambiguous Movie Versions

    matches = [
        row for row in rows
        if release_year is None or row["Year"] == release_year
    ]

    if len(matches) == 1:
        result = {"status": "found", "movie": matches[0]}
    elif len(matches) > 1:
        result = {"status": "ambiguous", "available": matches}
    elif rows:
        result = {"status": "missing_version", "available": [
            {"Title": row["Title"], "Year": row["Year"]} for row in rows
        ]}
    else:
        suggestions = graph.query(
            """
            MATCH (m:Movie)
            WHERE toLower(m.title) CONTAINS toLower($title)
            RETURN m.title AS Title, m.releaseYear AS Year
            ORDER BY Title, Year LIMIT 8
            """,
            params={"title": title}
        )

        # Avoid fuzzy-redirecting an active movie's known actor/director into an unrelated movie.
        active_meta = memory.conversation_context.get("graph_metadata", {}) or {}
        active_people = {
            _normalize_movie_title(n)
            for n in (list(active_meta.get("Cast") or []) + list(active_meta.get("Directors") or []))
            if n
        }
        is_active_person = _normalize_movie_title(title) in active_people

        # Safe fuzzy matching fallback using difflib only when exact match fails.
        fuzzy_candidates = [] if is_active_person else _find_fuzzy_movie_candidates(title, release_year)
        if len(fuzzy_candidates) == 1 and fuzzy_candidates[0]["score"] >= 0.86:
            best = fuzzy_candidates[0]
            fuzzy_rows = graph.query(
                """
                MATCH (m:Movie)
                WHERE toLower(m.title) = toLower($title)
                OPTIONAL MATCH (a:Person)-[:ACTED_IN]->(m)
                WITH m, collect(DISTINCT a.name) AS Cast
                OPTIONAL MATCH (d:Person)-[:DIRECTED]->(m)
                WITH m, Cast, collect(DISTINCT d.name) AS Directors
                OPTIONAL MATCH (m)-[:HAS_GENRE]->(g:Genre)
                RETURN m.title AS Title, m.releaseYear AS Year,
                       Cast, Directors, collect(DISTINCT g.name) AS Genres
                ORDER BY Year
                """,
                params={"title": best["Title"]}
            )
            fuzzy_matches = [
                row for row in fuzzy_rows
                if release_year is None or row["Year"] == release_year
            ]
            if len(fuzzy_matches) == 1:
                result = {"status": "found", "movie": fuzzy_matches[0], "matched_via": "fuzzy"}
            elif len(fuzzy_matches) > 1:
                result = {"status": "ambiguous", "available": fuzzy_matches}
            else:
                result = {
                    "status": "missing_version",
                    "available": [{"Title": r["Title"], "Year": r["Year"]} for r in fuzzy_rows]
                }
        elif fuzzy_candidates:
            result = {
                "status": "ambiguous",
                "message": localized_text("fuzzy_ambiguous", response_language),
                "available": [{"Title": c["Title"], "Year": c["Year"]} for c in fuzzy_candidates]
            }
        else:
            result = {
                "status": "missing",
                "message": localized_text("no_exact_match_graph", response_language),
                "suggestions": suggestions
            }

    cache_put(entity_cache, key, result)
    return result


# For Preventing Unverified Release Years

def verify_year(call, question, history):
    if call["name"] not in ("movie_tool", "vector_tool"):
        return call

    args = dict(call["args"])
    year = args.get("release_year")
    title = str(args.get("title", "")).strip()

    if year is None or not title:
        return call

    pattern = rf"\b{re.escape(str(year))}\b"
    explicit = bool(re.search(pattern, question))
    established = any(
        title.casefold() in str(msg.content).casefold()
        and re.search(pattern, str(msg.content))
        for msg in history
    )

    if not explicit and not established:
        args["release_year"] = None
        return {**call, "args": args}
    return call
