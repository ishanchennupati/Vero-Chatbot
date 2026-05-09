import time

# -------------------------------
# ⚡ CACHE
# -------------------------------
response_cache = {}
CACHE_TTL = 600

def get_cache(key):
    entry = response_cache.get(key)
    if not entry:
        return None

    value, ts = entry
    if time.time() - ts > CACHE_TTL:
        del response_cache[key]
        return None
    return value

def set_cache(key, value):
    response_cache[key] = (value, time.time())