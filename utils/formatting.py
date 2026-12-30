from chat import memory
from config import PAGE_SIZE
from pathlib import Path
import csv
from datetime import date
import hashlib
import json
from chat.language import localized_text
from rich import print
import re


# For Direct Conversational Formatting of Director and Elapsed-Time Questions

def is_director_question(text: str) -> bool:
    """Return True for focused director questions (not full movie-detail requests)."""
    low = (text or "").casefold()
    # Keep full metadata output when user asks for complete details.
    if re.search(r"\b(?:all\s+details|complete\s+details|full\s+details|full\s+info|metadata|everything\s+about|poori\s+jankari)\b", low):
        return False
    patterns = [
        r"\bwho\s+directed\b",
        r"\bdirector\s+of\b",
        r"\bdirected\s+by\b",
        r"\bwho\s+is\s+the\s+director\b",
        r"\bwho\s+was\s+the\s+director\b",
        r"\bwho\s+made\b",
        r"\bkisne\s+direct\s+kiya\b",
        r"\bdirect\s+kisne\s+kiya\b",
        r"\bdirector\s+kaun\b",
        r"\bdirector\s+kon\b",
        r"निर्देशन\s+किसने",
        r"निर्देशक\s+कौन",
        r"डायरेक्टर\s+कौन",
        r"डायरेक्ट\s+किसने",
    ]
    return any(re.search(p, low) for p in patterns)


def is_cast_question(text: str) -> bool:
    low = (text or "").casefold()
    patterns = [
        r"\bwho\s+acted\b", r"\bwho\s+is\s+in\s+the\s+cast\b",
        r"\bcast\s+of\b", r"\bactors?\s+in\b", r"\bwho\s+stars?\b",
        r"\bcast\s+batao\b", r"\bkin\s+actors?\s+ne\b",
        r"\bkaun\s+kaun\s+hai\b", r"अभिनेता\s+कौन", r"कलाकार\s+कौन",
    ]
    return any(re.search(p, low) for p in patterns)


def format_cast_answer(outputs, response_language: str) -> str:
    """Format cast directly from verified graph metadata; no second LLM call."""
    for _, result in outputs:
        data = parse_result(result)
        if not data or data.get("status") != "found":
            continue
        movie = data.get("graph") or {}
        title = movie.get("Title", "the movie")
        cast = movie.get("Cast") or []
        if isinstance(cast, str):
            cast = [x.strip() for x in cast.split(",") if x.strip()]
        if not cast:
            return (f"The cast information for {title} is not available in the database."
                    if response_language == "English" else
                    (f"{title} ki cast information database mein available nahi hai."
                     if response_language == "Hinglish" else
                     f"{title} की कलाकारों की जानकारी डेटाबेस में उपलब्ध नहीं है।"))
        names = ", ".join(str(x) for x in cast)
        if response_language == "Hinglish":
            return f"{title} ({movie.get('Year', '')}) mein ye actors hain: {names}."
        if response_language == "Hindi (Devanagari)":
            return f"{title} ({movie.get('Year', '')}) में ये कलाकार हैं: {names}।"
        return f"The cast of {title} ({movie.get('Year', '')}) includes: {names}."
    return ""


def is_elapsed_time_question(text: str) -> bool:
    """Return True for questions asking how much time has passed since release."""
    low = (text or "").casefold()
    patterns = [
        r"\bhow\s+long\s+ago\b",
        r"\bhow\s+many\s+years\s+(?:ago|since|have\s+passed|old)\b",
        r"\bhow\s+old\s+is\b",
        r"\brelease\s+hue\s+kitna\s+time\b",
        r"\brelease\s+hue\s+kitne\s+saal\b",
        r"\bkitna\s+time\s+ho\s+gaya\b",
        r"\bkitne\s+saal\s+ho\s+gaye\b",
        r"\bkitne\s+saal\s+purani\b",
        r"\baaj\s+ki\s+date\b",
        r"\bas\s+of\s+today\b",
        r"कितना\s+समय\s+हो\s+गया",
        r"कितने\s+साल\s+हो\s+गए",
        r"रिलीज़\s+हुए\s+कितन",
        r"रिलीज\s+हुए\s+कितन",
    ]
    return any(re.search(p, low) for p in patterns)


def _extract_single_movie_info(outputs):
    """Extract (title, year, directors) if outputs contain a single verified movie."""
    for _, result in outputs:
        data = parse_result(result)
        if not data:
            continue
        if data.get("status") == "found" and isinstance(data.get("graph"), dict):
            movie = data["graph"]
            return (
                movie.get("Title"),
                movie.get("Year"),
                [d for d in (movie.get("Directors") or []) if d],
            )
        if isinstance(data.get("records"), list) and len(data["records"]) == 1:
            row = data["records"][0]
            title = row.get("Title") or row.get("title") or memory.conversation_context.get("current_movie")
            year = row.get("Year") or row.get("releaseYear") or row.get("year")
            directors_val = row.get("Directors") or row.get("Director") or row.get("director") or row.get("directors")
            if isinstance(directors_val, list):
                directors = [str(d) for d in directors_val if d]
            elif directors_val:
                directors = [str(directors_val)]
            else:
                directors = []
            if title:
                return title, year, directors
    return None, None, []


def format_director_answer(outputs, response_language: str) -> str:
    """Return a concise, natural director answer from tool outputs, or '' if not applicable."""
    title, _, directors = _extract_single_movie_info(outputs)
    if not title:
        return ""
    if not directors:
        return localized_text("director_unavailable", response_language, title=title)
    if len(directors) == 1:
        dir_text = directors[0]
    else:
        joiner = " और " if response_language == "Hindi (Devanagari)" else (" aur " if response_language == "Hinglish" else " and ")
        dir_text = ", ".join(directors[:-1]) + joiner + directors[-1]
    return localized_text("director_answer", response_language, title=title, directors=dir_text)


def format_elapsed_time_answer(outputs, response_language: str) -> str:
    """Return a concise elapsed-time answer using the actual current date dynamically."""
    title, year, _ = _extract_single_movie_info(outputs)
    if not title:
        return ""
    try:
        release_year = int(year)
    except (TypeError, ValueError):
        return localized_text("release_year_unavailable", response_language, title=title)
    current_year = date.today().year
    if release_year > current_year:
        return localized_text("future_release", response_language, title=title, year=release_year)
    if release_year == current_year:
        return localized_text("current_year_release", response_language, title=title, year=release_year)
    elapsed = current_year - release_year
    return localized_text("elapsed_years", response_language, title=title, year=release_year, years=elapsed)


# For Complete CSV Export of Retrieved Graph Records

def export_rows(rows):
    folder = Path("query_results")
    folder.mkdir(exist_ok=True)
    identity = hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode()).hexdigest()[:12]
    path = folder / f"movies_{identity}.csv"
    fields = list(dict.fromkeys(key for row in rows for key in row))

    # Escape spreadsheet formulas in text cells when exporting CSV.

    def safe_cell(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return value

    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: safe_cell(value) for key, value in row.items()})
    return str(path.resolve())


# For Direct Graph Result Formatting Without a Second LLM Call

def value_text(value, response_language="English"):
    if value is None:
        return localized_text("not_available", response_language)
    if isinstance(value, list):
        return ", ".join(value_text(v, response_language) for v in value) or localized_text("not_available", response_language)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def format_rows(rows, start=0, response_language="English"):
    if not rows:
        return localized_text("no_matching_records", response_language)
    if len(rows) == 1 and start == 0:
        return "\n".join(f"{key}: {value_text(value, response_language)}" for key, value in rows[0].items())

    return "\n".join(
        f"{i}. " + " | ".join(f"{key}: {value_text(value, response_language)}" for key, value in row.items())
        for i, row in enumerate(rows, start=start + 1)
    )


# For Large Result Pagination

def render_page(number, response_language=None):
    if memory.page_state is None:
        lang = response_language or "English"
        return localized_text("no_paginated_result", lang)

    lang = response_language or memory.page_state.get("language") or "English"
    rows = memory.page_state["rows"]
    pages = (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE
    if not 1 <= number <= pages:
        return localized_text("enter_page_range", lang, pages=pages)

    memory.page_state["page"] = number
    start = (number - 1) * PAGE_SIZE
    output = localized_text("pagination_header", lang, total=len(rows), page=number, pages=pages) + "\n\n"
    output += format_rows(rows[start:start + PAGE_SIZE], start, response_language=lang)
    if memory.page_state["path"]:
        output += "\n\n" + localized_text("pagination_csv", lang, path=memory.page_state["path"])
    output += "\n" + localized_text("pagination_footer", lang)
    return output


def format_graph_result(rows, response_language="English"):
    if len(rows) <= PAGE_SIZE:
        return (f"Retrieved {len(rows)} records.\n" if len(rows) > 1 else "") + format_rows(rows, response_language=response_language)

    try:
        path = export_rows(rows)
    except OSError as error:
        print(f"CSV export error: {error}")
        path = None

    memory.page_state = {"rows": rows, "page": 1, "path": path, "language": response_language}
    return render_page(1, response_language=response_language)


def parse_result(result):
    try:
        value = json.loads(result)
        return value if isinstance(value, dict) else None
    except (ValueError, TypeError):
        return None


# For Database Evidence Fallback Without Hallucination

def format_evidence(outputs, response_language="English"):
    parts = []
    for _, result in outputs:
        data = parse_result(result)
        if data and "records" in data:
            parts.append(format_graph_result(data["records"], response_language=response_language))
        elif data and data.get("status") == "found":
            movie = data["graph"]
            parts.append(format_rows([movie], response_language=response_language))
            if data.get("ordered_csv_plot"):
                parts.append(localized_text("full_plot_csv", response_language) + "\n" + data["ordered_csv_plot"])
            elif data.get("pinecone_plot_chunks"):
                parts.append(localized_text("retrieved_plot_excerpts", response_language) + "\n" + data["pinecone_plot_chunks"])
        elif data and data.get("status") in ("missing", "missing_version", "ambiguous"):
            status = data["status"]
            if status == "ambiguous":
                label = localized_text("ambiguous_movie", response_language)
            elif status == "missing_version":
                label = localized_text("missing_version", response_language)
            else:
                label = localized_text("missing_movie", response_language)
            rows = data.get("available") or data.get("suggestions") or []
            parts.append(label + ("\n" + format_rows(rows, response_language=response_language) if rows else ""))
        elif result and result.strip() == "No graph records found for this query.":
            parts.append(localized_text("no_graph_records", response_language))
        else:
            parts.append(result or localized_text("no_tool_data", response_language))
    return "\n\n".join(parts)


def classify_tool_result(result: str) -> str:
    """
    Distinguish tool execution errors from valid retrieval statuses.
    Returns one of: "error", "found", "missing", "missing_version",
    "ambiguous", "empty_evidence", or "ok".
    """
    text = (result or "").strip()
    if not text or text.startswith(("Error executing", "Tool execution failed")):
        return "error"

    data = parse_result(text)
    if data is not None:
        status = data.get("status")
        if status in ("found", "missing", "missing_version", "ambiguous"):
            return status
        if "records" in data:
            return "found" if data["records"] else "empty_evidence"
        return "ok"

    if text.startswith(("No graph records found", "No relevant movie plot")):
        return "empty_evidence"
    return "ok"


def failed_tool(result):
    """True only for actual execution/service failures, not valid missing/ambiguous JSON."""
    return classify_tool_result(result) == "error"
