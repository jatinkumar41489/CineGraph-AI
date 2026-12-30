from utils.cache import cache_get
from utils.cache import cache_put
import csv
from config import limit
from rich import print
from utils.cache import tool_cache
from rag.vector_store import vector_store


# For Adaptive Vector Retrieval

def retrieve_plot(query, k=7, title="", release_year=None):
    filters = {}
    if title:
        filters["Title"] = {"$eq": title}
    if release_year is not None:
        filters["Release Year"] = {"$eq": str(release_year)}

    k = max(1, min(k, 15))

    # For Unsuccessful Movie Search Deduplication

    missing_key = ("missing_plot", title, release_year)
    if title and cache_get(tool_cache, missing_key) is not None:
        return "No relevant movie plot chunks found for the verified title and year."

    print("Vector Tool Calling ............")
    docs = vector_store.similarity_search(
        query,
        k=k,
        filter=filters or None
    )

    if not docs:
        if title:
            cache_put(tool_cache, missing_key, True)
        return "No relevant movie plot chunks found for the selected filters."

    formatted_results = []

    for i, doc in enumerate(docs):
        movie_title = doc.metadata.get("Title", "Unknown")
        genre = doc.metadata.get("Genre", "Unknown")
        year = doc.metadata.get("Release Year", "Unknown")

        formatted_results.append(
            f"[Result {i}]\nMovie: {movie_title} ({year})\n"
            f"Genre: {genre}\nPlot: {doc.page_content}\n"
        )

    print(f"Vector chunks retrieved: {len(docs)}")
    return "\n\n".join(formatted_results)


# For Complete Plot Retrieval

def complete_plot(title, release_year):
    # Read only the same Bollywood subset used for ingestion.
    # This preserves the original plot order without re-indexing Pinecone.

    matches = []
    try:
        with open("data/wiki_movie_plots_deduped.csv", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            selected = 0

            for row in reader:
                if row.get("Origin/Ethnicity") != "Bollywood":
                    continue
                if selected >= limit:
                    break
                selected += 1

                if (row.get("Title", "").strip().casefold() == title.casefold()
                        and (release_year is None or
                             row.get("Release Year", "").strip() == str(release_year))):
                    matches.append(row.get("Plot", ""))

    except OSError:
        return None

    return matches[0] if len(matches) == 1 and matches[0].strip() else None
