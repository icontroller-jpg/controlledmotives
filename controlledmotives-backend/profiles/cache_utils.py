# profiles/cache_utils.py
"""
Redis caching helpers for Controlled Motives.

Uses the `default` cache backend configured in settings.py (django-redis).
All keys are prefixed with a namespace so an entire category of cached
responses can be bulk-invalidated with delete_pattern (Redis SCAN under
the hood, not KEYS — safe to call even with a large keyspace) without
touching unrelated keys.
"""
import hashlib
from django.core.cache import cache

CACHE_PREFIX = "cm"

TTL = {
    "homepage": 60 * 5,
    "artwork_list": 60 * 5,
    "artwork_detail": 60 * 15,
    "post_list": 60 * 3,
    "artist_profile": 60 * 10,
    "user_profile": 60 * 10,
    "search": 60 * 2,
}


def build_key(namespace, **parts):
    bits = ":".join(f"{k}={v}" for k, v in sorted(parts.items()) if v not in (None, ""))
    raw = f"{CACHE_PREFIX}:{namespace}:{bits}" if bits else f"{CACHE_PREFIX}:{namespace}"
    if len(raw) > 200:
        digest = hashlib.sha256(raw.encode()).hexdigest()[:32]
        raw = f"{CACHE_PREFIX}:{namespace}:{digest}"
    return raw


def invalidate_namespace(namespace):
    try:
        cache.delete_pattern(f"{CACHE_PREFIX}:{namespace}:*")
    except AttributeError:
        pass
