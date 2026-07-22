"""
Lightweight rate limiting built on Django's cache framework. Works out of the
box with the default local-memory cache; for multi-process production
deployments, point CACHES at Redis/Memcached in settings for it to work
correctly across workers.
"""
from django.core.cache import cache


def get_client_ip(request):
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def is_rate_limited(key, limit, window_seconds):
    """
    Returns True if `key` has been hit more than `limit` times within the
    last `window_seconds`. Increments the counter as a side effect.
    """
    cache_key = f"ratelimit:{key}"
    count = cache.get(cache_key, 0)
    if count >= limit:
        return True
    cache.set(cache_key, count + 1, timeout=window_seconds)
    return False


def reset_rate_limit(key):
    cache.delete(f"ratelimit:{key}")
