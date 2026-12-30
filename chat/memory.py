from langchain_core.messages import AIMessage
from langchain_core.messages import HumanMessage
from config import MAX_CONTEXT_EVIDENCE_CHARS
from config import MAX_HISTORY_CHARS
from config import MAX_HISTORY_TURNS
from graph_rag.resolver import _normalize_movie_title
import json
from utils.formatting import parse_result
from rich import print
import re


# Conversational Memory

message_history = []


last_cache_key = None


last_question = None


last_unresolved = ""


last_answer = ""


original_last_answer = ""


page_state = None


current_response_language = "English"


# Lightweight movie context for follow-up questions.
# This is session memory only: it does not create or modify Neo4j nodes.
conversation_context = {
    "current_movie": None,
    "release_year": None,
    "plot_evidence": "",
    "graph_metadata": {},
}


def get_movie_context_text():
    """Return compact, grounded context for the retrieval planner."""
    title = conversation_context.get("current_movie")
    if not title:
        return ""

    year = conversation_context.get("release_year")
    year_text = f" ({year})" if year else ""
    evidence = conversation_context.get("plot_evidence", "") or ""
    metadata = conversation_context.get("graph_metadata", {}) or {}
    metadata_text = json.dumps(metadata, ensure_ascii=False, default=str)
    if len(evidence) > 6000:
        evidence = evidence[:6000] + "\n[Context evidence shortened.]"

    return (
        f"Active movie context: {title}{year_text}\n"
        f"Previously retrieved movie metadata (including cast): {metadata_text}\n"
        "Use this movie only when the latest question is clearly a follow-up "
        "about its story, characters, actors or relationships.\n"
        "The following is previously retrieved database plot evidence. "
        "Use it to resolve character/actor references, but do not invent mappings.\n"
        f"{evidence}"
    )


def reset_movie_context():
    """Clear active movie session context when switching to a different movie."""
    conversation_context["current_movie"] = None
    conversation_context["release_year"] = None
    conversation_context["plot_evidence"] = ""
    conversation_context["graph_metadata"] = {}


def update_movie_context(outputs):
    """Update session context only from successful movie_tool evidence."""
    for call, result in outputs:
        if call.get("name") != "movie_tool":
            continue

        data = parse_result(result)
        if not data or data.get("status") != "found":
            continue

        movie = data.get("graph") or {}
        title = movie.get("Title")
        if not title:
            continue

        year = movie.get("Year")
        old_title = conversation_context.get("current_movie")
        old_year = conversation_context.get("release_year")

        # Compare the complete movie identity. A known year and an unknown year
        # are different identities too; never carry plot evidence across them.
        def _context_identity(movie_title, movie_year):
            normalized_title = str(movie_title or "").strip().casefold()
            normalized_year = str(movie_year).strip() if movie_year is not None else None
            if normalized_year in ("", "None", "unknown", "Unknown"):
                normalized_year = None
            return normalized_title, normalized_year

        old_identity = _context_identity(old_title, old_year)
        new_identity = _context_identity(title, year)
        if old_identity[0] and old_identity != new_identity:
            conversation_context["plot_evidence"] = ""

        conversation_context["current_movie"] = title
        conversation_context["release_year"] = year
        conversation_context["graph_metadata"] = movie

        plot_parts = []
        if data.get("ordered_csv_plot"):
            plot_parts.append(data["ordered_csv_plot"])
        if data.get("pinecone_plot_chunks"):
            plot_parts.append(data["pinecone_plot_chunks"])

        if plot_parts:
            # Deduplicate repeated plot blocks while preserving order.
            previous = conversation_context.get("plot_evidence", "")
            existing_blocks = {
                b.strip() for b in re.split(r"\n{2,}", previous) if b.strip()
            }
            unique_new = []
            for part in plot_parts:
                for block in re.split(r"\n{2,}", str(part)):
                    b = block.strip()
                    if b and b not in existing_blocks:
                        existing_blocks.add(b)
                        unique_new.append(b)
            if unique_new:
                combined = (previous + "\n\n" + "\n\n".join(unique_new)).strip() if previous else "\n\n".join(unique_new)
                conversation_context["plot_evidence"] = combined[-MAX_CONTEXT_EVIDENCE_CHARS:]


def normalize_contextual_movie_calls(calls, question):
    """
    Only redirect movie_tool to the active movie when the planner accidentally
    passed an actor, director, or character name from the active movie instead
    of a real movie title. Normalizes case, whitespace, and punctuation.
    Explicitly requested new movie titles always take priority.
    """
    active_title = conversation_context.get("current_movie")
    metadata = conversation_context.get("graph_metadata", {}) or {}
    evidence = conversation_context.get("plot_evidence", "") or ""
    if not active_title:
        return calls

    norm_active = _normalize_movie_title(active_title)
    q_low = (question or "").casefold()
    q_norm = _normalize_movie_title(question)
    norm_evidence = _normalize_movie_title(evidence)

    cast_names = {_normalize_movie_title(n) for n in (metadata.get("Cast") or []) if n}
    director_names = {_normalize_movie_title(n) for n in (metadata.get("Directors") or []) if n}
    known_people = (cast_names | director_names) - {""}

    normalized = []
    for call in calls:
        item = dict(call)
        args = dict(item.get("args", {}))

        if item.get("name") == "movie_tool":
            requested_title = str(args.get("title", "")).strip()
            norm_req = _normalize_movie_title(requested_title)

            if requested_title and norm_req and norm_req != norm_active:
                # Respect explicit movie-title cues in the user's question.
                explicit_movie_cue = bool(
                    re.search(
                        rf"\b(?:movie|film|cinema)\s+{re.escape(norm_req)}\b|"
                        rf"\b{re.escape(norm_req)}\s+(?:movie|film|cinema)\b",
                        q_norm
                    )
                )
                is_known_person = norm_req in known_people
                is_character_followup = (
                    not explicit_movie_cue
                    and bool(norm_evidence)
                    and bool(re.search(rf"(?<!\w){re.escape(norm_req)}(?!\w)", norm_evidence))
                    and bool(re.search(r"\b(?:who|kaun|kon|character|role|kirdar|uska|use|iska|usne|kisko|kisne|about)\b", q_low))
                )

                if not explicit_movie_cue and (is_known_person or is_character_followup):
                    print(
                        f"Context resolver: treating '{requested_title}' as an entity "
                        f"inside '{active_title}', not as a movie title."
                    )
                    args["title"] = active_title
                    args["release_year"] = conversation_context.get("release_year")
                    args["query"] = question
                    args["include_plot"] = True
                    args["detailed"] = True
                    args["full_story"] = False

        item["args"] = args
        normalized.append(item)

    return normalized


# For Token-Efficient Conversational Memory

def compact_history():
    selected = []
    budget = MAX_HISTORY_CHARS

    # Keep entire user/assistant pairs, with compact assistant content.

    for i in range(len(message_history) - 2, -1, -2):
        human, assistant = message_history[i:i + 2]
        cost = len(human.content) + len(assistant.content) + 32
        if cost > budget:
            break
        selected[0:0] = [human, assistant]
        budget -= cost

    return selected


def remember(question, answer, failed=False):
    # Keep the user's request even when the LLM or a database fails.
    # Never put hundreds of result rows or a complete CSV into model memory.

    message_history.extend([
        HumanMessage(content=question[:750]),
        AIMessage(content=("[Unresolved request] " if failed else "") + answer[:1000])
    ])
    del message_history[:-2 * MAX_HISTORY_TURNS]


def history_text(history):
    return "\n".join(f"{msg.type}: {msg.content}" for msg in history)
