from chat import memory
import json
from graph_rag.resolver import resolve_movie
from rag.retriever import retrieve_plot
from langchain_core.tools import tool


# Vector Tool

@tool
def vector_tool(query: str, k: int = 7, title: str = "",
                release_year: int | None = None) -> str:
    """
    Search plots, scenes and themes across movies. For a specific named movie
    prefer movie_tool, which resolves the title and year first.
    Use k=5 to 7 for short summaries, and up to 15 for detailed retrieval.
    """
    if title.strip():
        resolved = resolve_movie(title, release_year, response_language=memory.current_response_language)

        if resolved["status"] != "found":
            return json.dumps(resolved, ensure_ascii=False, default=str)

        movie = resolved["movie"]
        title = movie["Title"]
        release_year = movie["Year"]

    return retrieve_plot(query, k, title, release_year)
