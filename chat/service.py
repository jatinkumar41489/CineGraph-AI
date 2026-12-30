from chat import memory
from config import PAGE_SIZE
from groq import RateLimitError
from concurrent.futures import ThreadPoolExecutor
from utils.cache import cache_get
from utils.cache import cache_put
from utils.formatting import classify_tool_result
from chat.language import detect_response_language
from utils.formatting import failed_tool
from llm.planner import force_explicit_movie_version
from utils.formatting import format_cast_answer
from utils.formatting import format_director_answer
from utils.formatting import format_elapsed_time_answer
from utils.formatting import format_evidence
from llm.answer import generate_answer
from utils.formatting import is_cast_question
from utils.formatting import is_director_question
from utils.formatting import is_elapsed_time_question
import json
from chat.language import localized_text
from utils.formatting import parse_result
from llm.planner import plan_retrieval
from rich import print
from utils.formatting import render_page
from llm.answer import requires_synthesis
from utils.cache import response_cache
from utils.cache import response_key
from llm.model import retry_delay
import time
from utils.cache import tool_cache
from llm.planner import tools_with_name
from chat.language import translate_previous_answer
from chat.language import translation_target
from graph_rag.resolver import verify_year
from llm.rewriter import rewrite_query


# For Tool Result Caching and Duplicate Call Prevention

def tool_key(call):
    return json.dumps([call["name"], call["args"]], sort_keys=True, ensure_ascii=False)


def execute_tool(call):
    start = time.perf_counter()
    try:
        key = tool_key(call)
        cached = cache_get(tool_cache, key)
        if cached is not None:
            print(f"{call['name']} cache hit")
            return cached

        result = str(tools_with_name[call["name"]].invoke(call["args"]))
        if not failed_tool(result):
            cache_put(tool_cache, key, result)
        return result

    except Exception as error:
        return f"Tool execution failed: {error}"
    finally:
        print(f"{call['name']}: {time.perf_counter() - start:.2f}s")


# For Parallel Hybrid Retrieval

def retrieve_calls(calls, question, history):
    unique = {}
    for call in calls:
        call = verify_year(call, question, history)
        unique[tool_key(call)] = call

    calls = list(unique.values())
    print(f"Tool calling {calls}")

    if len(calls) == 1:
        return [(calls[0], execute_tool(calls[0]))]

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(execute_tool, calls))
    return list(zip(calls, results))


# Chat Function

def chat(user_input: str) -> str:

    start = time.perf_counter()
    question = user_input.strip()

    # For Local Pagination Without LLM Calls

    if question.casefold() in ("/more", "next page"):
        lang = memory.page_state.get("language") if memory.page_state else detect_response_language(question)
        return render_page(memory.page_state["page"] + 1 if memory.page_state else 1, lang)
    if question.casefold().startswith("/page "):
        lang = memory.page_state.get("language") if memory.page_state else detect_response_language(question)
        try:
            return render_page(int(question.split(maxsplit=1)[1]), lang)
        except ValueError:
            return localized_text("invalid_page_command", lang)

    standalone = question.startswith("/standalone ")
    if standalone:
        question = question[len("/standalone "):].strip()
    if not question:
        return localized_text("please_enter_question", detect_response_language(user_input))

    # For Translation-Only Follow-Ups Without Retrieval or Planning

    target_language = translation_target(question)
    if target_language is not None:
        try:
            answer = translate_previous_answer(target_language)
            if memory.original_last_answer:
                # Keep original_last_answer unchanged to prevent translation drift.
                memory.last_answer = answer
                memory.remember(question, answer)
            memory.last_cache_key = None
            memory.last_question = None
            return answer
        except RateLimitError as error:
            delay = retry_delay(error)
            print(f"Groq rate limit during translation: {error}")
            wait = (
                localized_text("retry_in", target_language, seconds=max(1, int(delay + 1)))
                if delay is not None
                else localized_text("retry_later", target_language)
            )
            return localized_text("quota_exhausted", target_language) + wait
        except Exception as error:
            print(f"Translation error: {error}")
            return localized_text("translation_error", target_language)
        finally:
            print(f"Total response time: {time.perf_counter() - start:.2f}s")

    # Clear stale pagination state when a new independent query starts.
    memory.page_state = None
    response_language = detect_response_language(question)
    memory.current_response_language = response_language
    history = [] if standalone else memory.compact_history()
    unresolved = "" if standalone else memory.last_unresolved
    movie_context = "" if standalone else memory.get_movie_context_text()
    if not standalone:
        question = rewrite_query(question, history, unresolved)
    key = response_key(question, history, unresolved + movie_context, response_language)
    outputs = []

    try:
        # For Repeated Query Caching

        repeat_key = memory.last_cache_key if memory.last_question == user_input else None
        cached = cache_get(response_cache, repeat_key) if repeat_key else None
        if cached is None:
            cached = cache_get(response_cache, key)
        if cached is not None:
            print("Response cache hit")
            memory.last_unresolved = ""
            memory.original_last_answer = cached
            memory.last_answer = cached
            memory.remember(question, cached)
            return cached

        memory.last_cache_key = None
        memory.last_question = None

        plan = plan_retrieval(
            question, history, unresolved,
            movie_context=movie_context,
            response_language=response_language
        )
        if plan is None:
            raise ValueError("No valid response plan was generated.")

        # Deterministically preserve an explicit movie title + year from the user's question.
        # This also corrects planner mistakes that route such questions to general chat.
        plan = force_explicit_movie_version(plan, question)

        # For General Questions Without Database Retrieval

        if plan["route"] in ("general", "clarify"):
            answer = plan["answer"]
            if plan["route"] == "general":
                memory.last_unresolved = ""
            memory.original_last_answer = answer
            memory.last_answer = answer
            memory.remember(question, answer)
            if plan["route"] == "general":
                cache_put(response_cache, key, answer)
                memory.last_cache_key, memory.last_question = key, user_input
            return answer

        # For Movie Questions With Database Evidence

        calls = plan["calls"] if standalone else memory.normalize_contextual_movie_calls(
            plan["calls"], question
        )
        outputs = retrieve_calls(calls, question, history)
        if not standalone:
            # Update active movie context only when retrieval succeeds (status == "found").
            # If the planner passed a character/actor name or a new movie lookup failed,
            # the previously valid movie context is safely preserved without being destroyed.
            memory.update_movie_context(outputs)
        failed = [(c, r) for c, r in outputs if failed_tool(r)]

        # For One Bounded Retry of Failed Cypher Queries

        if failed and all(c["name"] == "graph_tool" for c, _ in failed):
            try:
                correction = "\n".join(f"{c['args']}: {r}" for c, r in failed)
                fixed = plan_retrieval(
                    question, history, unresolved, correction,
                    memory.get_movie_context_text(),
                    response_language=response_language
                )
                if fixed and fixed["route"] == "movie":
                    fixed_calls = [c for c in fixed["calls"] if c["name"] == "graph_tool"]
                    if fixed_calls:
                        corrected = retrieve_calls(fixed_calls, question, history)
                        if all(not failed_tool(r) for _, r in corrected):
                            outputs = [(c, r) for c, r in outputs if not failed_tool(r)] + corrected
                            if not standalone:
                                memory.update_movie_context(corrected)
            except Exception as error:
                print(f"Query correction error: {error}")

        successful = all(not failed_tool(result) for _, result in outputs)
        needs_llm = requires_synthesis(outputs, plan["presentation"])

        # Primary path: let the LLM generate natural, concise answers across all
        # movie question types and phrasings instead of relying on regex patterns.
        answer = generate_answer(
            question, history, outputs, response_language=response_language
        ) if needs_llm else ""
        summarized = bool(answer)

        # Fallback helpers only if LLM generation is unavailable or skipped
        if not answer:
            if is_elapsed_time_question(question):
                answer = format_elapsed_time_answer(outputs, response_language)
            elif is_director_question(question):
                answer = format_director_answer(outputs, response_language)
            elif is_cast_question(question):
                answer = format_cast_answer(outputs, response_language)

        # For Direct Result Formatting and Rate-Limit Fallback

        if not answer:
            answer = format_evidence(outputs, response_language=response_language)
            if needs_llm:
                answer = localized_text("summary_unavailable", response_language) + "\n\n" + answer

        if not answer.strip():
            raise ValueError("The retrieval returned no usable evidence.")

        # For Preserving Successful and Failed Requests in Memory

        statuses = [classify_tool_result(result) for _, result in outputs]
        fully_resolved = successful and all(s in ("found", "ok") for s in statuses)
        memory.last_unresolved = "" if fully_resolved else question
        memory.original_last_answer = answer
        memory.last_answer = answer
        memory.remember(question, answer, failed=not successful)

        large_result = any(
            (data := parse_result(result)) is not None
            and isinstance(data.get("records"), list)
            and len(data["records"]) > PAGE_SIZE
            for _, result in outputs
        )
        if successful and (not needs_llm or summarized) and not large_result:
            cache_put(response_cache, key, answer)
            memory.last_cache_key, memory.last_question = key, user_input

        return answer

    except RateLimitError as error:
        delay = retry_delay(error)
        print(f"Groq rate limit: {error}")
        if outputs:
            answer = localized_text("quota_with_evidence", response_language) + "\n\n" + format_evidence(outputs, response_language=response_language)
        else:
            wait = (
                localized_text("retry_in", response_language, seconds=max(1, int(delay + 1)))
                if delay is not None
                else localized_text("retry_later", response_language)
            )
            answer = localized_text("quota_exhausted", response_language) + wait
        memory.last_unresolved = question
        memory.original_last_answer = answer
        memory.last_answer = answer
        memory.remember(question, answer, failed=True)
        return answer

    except Exception as error:
        print(f"Chat error: {error}")
        answer = (format_evidence(outputs, response_language=response_language) if outputs else
                  localized_text("generic_error", response_language))
        memory.last_unresolved = question
        memory.original_last_answer = answer
        memory.last_answer = answer
        memory.remember(question, answer, failed=True)
        return answer

    finally:
        print(f"Total response time: {time.perf_counter() - start:.2f}s")
