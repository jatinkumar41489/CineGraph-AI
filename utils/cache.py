from config import CACHE_SIZE
from config import CACHE_TTL
from threading import Lock
from collections import OrderedDict
import hashlib
import json
import time


response_cache = OrderedDict()


tool_cache = OrderedDict()


entity_cache = OrderedDict()


cache_lock = Lock()


# For TTL and LRU Caching

def cache_get(cache, key):
    with cache_lock:
        entry = cache.get(key)
        if entry is None:
            return None

        expires, value = entry
        if time.monotonic() >= expires:
            del cache[key]
            return None

        cache.move_to_end(key)
        return value


def cache_put(cache, key, value):
    with cache_lock:
        cache[key] = (time.monotonic() + CACHE_TTL, value)
        cache.move_to_end(key)

        while len(cache) > CACHE_SIZE:
            cache.popitem(last=False)


# For Context-Aware Response Caching

def response_key(question, history, unresolved="", response_language="English"):
    payload = [
        question.strip(),
        [(m.type, m.content) for m in history],
        unresolved,
        response_language
    ]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()
