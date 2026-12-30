from chat import memory
from llm.model import complete_response, invoke_model, model, valid_text
from rich import print


REWRITE_PROMPT = """Rewrite the latest user message as one standalone question for a movie assistant.
Replace references such as "it", "this movie", "movie", "ye movie", "iska", "uska" or "he"
with the actual movie or person name, using the conversation and the active movie.
Keep the user's language and script (English, Hindi or Hinglish) and keep the meaning.
Fix obvious spelling mistakes. Do not answer the question and do not add new facts.
If the message is already standalone, is small talk, or is unrelated to the conversation,
return it unchanged. Return only the rewritten question."""


def rewrite_query(question, history, unresolved=""):
    """Turn a follow-up into a standalone question. Falls back to the original."""
    title = memory.conversation_context.get("current_movie")
    if not history and not title:
        return question

    year = memory.conversation_context.get("release_year")
    payload = f"Previous conversation:\n{memory.history_text(history)}\n"
    if title:
        payload += f"Active movie: {title}" + (f" ({year})" if year else "") + "\n"
    if unresolved:
        payload += f"Most recent unresolved request: {unresolved[:750]}\n"
    payload += f"Latest user message:\n{question}"

    try:
        response = invoke_model(model, [("system", REWRITE_PROMPT), ("human", payload)])
        rewritten = valid_text(response)
        if rewritten and complete_response(response):
            print(f"Rewritten query: {rewritten}")
            return rewritten
    except Exception as error:
        print(f"Query rewrite error: {error}")
    return question