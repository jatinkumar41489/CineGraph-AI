from langchain_groq import ChatGroq
from config import MAX_RATE_LIMIT_WAIT
from groq import RateLimitError
from langchain_core.output_parsers import StrOutputParser
from rich import print
import re
import time


# Initialize LLM and Output Parser

model = ChatGroq(
    model="openai/gpt-oss-20b",
    temperature=0,
    max_tokens=1500,
    reasoning_effort="low",
    timeout=30,
    max_retries=0
)


strParser = StrOutputParser()


planner_model = model.bind(response_format={"type": "json_object"})


# For Respecting API Rate Limits

def retry_delay(error):
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {}) or {}
    try:
        return max(0.0, float(headers.get("retry-after")))
    except (TypeError, ValueError):
        pass

    # Also handle the retry time included in Groq's error text.

    match = re.search(r"(?:try again in|retry in)\s+([0-9.]+)\s*(ms|s|m|h)?",
                      str(error), re.I)
    if match:
        units = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
        return float(match.group(1)) * units.get(match.group(2), 1)
    return None


def invoke_model(chain, messages, wait_on_limit=True):
    for attempt in range(2):
        start = time.perf_counter()
        try:
            response = chain.invoke(messages)
            print(f"LLM: {time.perf_counter() - start:.2f}s")
            return response
        except RateLimitError as error:
            delay = retry_delay(error)
            if (not wait_on_limit or attempt == 1 or delay is None
                    or delay > MAX_RATE_LIMIT_WAIT):
                raise
            print(f"Groq rate limit. Retrying in {delay + 0.3:.1f}s...")
            time.sleep(delay + 0.3)


# For Empty AI Response Detection

def response_blocked(response):
    reason = str((response.response_metadata or {}).get("finish_reason", "")).upper()
    return any(word in reason for word in ("SAFETY", "CONTENT_FILTER", "BLOCK", "PROHIBITED"))


def valid_text(response):
    if response_blocked(response):
        return ""
    return strParser.invoke(response).strip()


def complete_response(response):
    reason = str((response.response_metadata or {}).get("finish_reason", "")).lower()
    return reason not in ("length", "max_tokens", "content_filter")
