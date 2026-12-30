from chat import memory
from rag.retriever import complete_plot
import json
from graph_rag.resolver import resolve_movie
from rag.retriever import retrieve_plot
from langchain_core.tools import tool


# For Combined Graph and Vector Retrieval

@tool
def movie_tool(title: str, query: str, release_year: int | None = None,
               include_plot: bool = True, detailed: bool = False,
               full_story: bool = False) -> str:
    """
    Preferred tool for questions about a specific named movie, including its
    story, cast, director, genre and year. Resolves the exact title and known
    year in Neo4j, then retrieves plot chunks from Pinecone if needed.
    Pass a release_year ONLY if the user explicitly specified it or it was
    established by database evidence in the conversation.
    Set include_plot=false for factual questions without plot details.
    Set detailed=true for detailed summaries; full_story=true only when the
    user explicitly requests the complete plot from beginning to end.
    If the title or requested version is unavailable, returns database matches
    or suggestions instead of choosing a different movie.
    """
    resolved = resolve_movie(title, release_year, response_language=memory.current_response_language)
    if resolved["status"] != "found":
        return json.dumps(resolved, ensure_ascii=False, default=str)

    movie = resolved["movie"]
    data = {"status": "found", "graph": movie}

    if include_plot or full_story:
        plot = retrieve_plot(
            query,
            k=15 if full_story else 7,
            title=movie["Title"],
            release_year=movie["Year"]
        )
        data["pinecone_plot_chunks"] = plot

        if full_story:
            full_plot = complete_plot(movie["Title"], movie["Year"])
            if full_plot is not None:
                data["ordered_csv_plot"] = full_plot
            else:
                data["plot_limit"] = "Full ordered plot unavailable; summarize the retrieved excerpts only."

    return json.dumps(data, ensure_ascii=False, default=str)
