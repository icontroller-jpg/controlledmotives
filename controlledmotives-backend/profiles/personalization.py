# profiles/personalization.py
"""
Per-user ranking for the gallery ("For you").

The catalogue is small (~700 items from load_catalogue()), so ranking is
done in Python on every cold request — no SQL scoring, no precomputed
score tables. What IS cached (Redis, via cache_utils conventions):

  catalogue_index   id -> item           shared, 5 min
  popularity        id -> score          shared, 10 min
  taste_profile     per-user affinities  per user, 60 s (deleted on new activity)
  foryou_rank       per-user ordered ids per user+filters, 60 s — keeps the
                    order stable while the user scrolls through pages

Signals (strongest first):
  SavedArtwork rows   5.0   read straight from the existing table, so every
                            save a user ever made counts from day one
  dwell on an artwork 0–3   time spent on the detail view
  view                2.0   opened an artwork
  category tap        1.5
  search              1.0   words from the query

All signals decay with a 21-day half-life.
"""
import math
import random
import re
from collections import defaultdict
from datetime import date, timedelta

from django.core.cache import cache
from django.db.models import Count
from django.utils import timezone

from .cache_utils import build_key
from .models import SavedArtwork, CatalogueEvent
from .task import load_catalogue

HALF_LIFE_DAYS    = 21
EVENT_WINDOW_DAYS = 90
MAX_EVENTS        = 1000
PROFILE_TTL       = 60
RANK_TTL          = 60
INDEX_TTL         = 5 * 60
POPULARITY_TTL    = 10 * 60
MIN_SIGNAL        = 3.0     # below this a user is "cold" -> popularity ranking
SAVE_WEIGHT       = 5.0
EXPLORE_EVERY     = 5       # every Nth slot is kept for something new

STOP = {
    'the', 'and', 'for', 'with', 'from', 'untitled', 'study', 'series',
    'work', 'art', 'artwork', 'part', 'new', 'old',
}


def _norm(s):
    return (s or '').strip().lower()


def _words(*parts):
    text = ' '.join(p for p in parts if p).lower()
    return [w for w in re.split(r'[^a-z0-9]+', text) if len(w) > 3 and w not in STOP]


def _decay(ts, now):
    if not ts:
        return 1.0
    age_days = max(0.0, (now - ts).total_seconds() / 86400)
    return 0.5 ** (age_days / HALF_LIFE_DAYS)


# ── shared caches ─────────────────────────────────────────────────────────

def catalogue_index():
    key = build_key("catalogue_index")
    idx = cache.get(key)
    if idx is None:
        idx = {str(i.get('id')): i for i in load_catalogue() if i.get('id') is not None}
        cache.set(key, idx, INDEX_TTL)
    return idx


def popularity():
    """id -> popularity (saves weigh 3x a view). Shared across all users."""
    key = build_key("catalogue_popularity")
    pop = cache.get(key)
    if pop is None:
        pop = defaultdict(float)
        for row in SavedArtwork.objects.values('artwork_id').annotate(n=Count('id')):
            pop[str(row['artwork_id'])] += 3 * row['n']
        since = timezone.now() - timedelta(days=30)
        views = (CatalogueEvent.objects
                 .filter(kind__in=[CatalogueEvent.VIEW, CatalogueEvent.DWELL],
                         created_at__gte=since)
                 .values('artwork_id').annotate(n=Count('id')))
        for row in views:
            pop[row['artwork_id']] += row['n']
        pop = dict(pop)
        cache.set(key, pop, POPULARITY_TTL)
    return pop


# ── per-user profile ──────────────────────────────────────────────────────

def _profile_key(user_id):
    return build_key("taste_profile", user_id=user_id)


def invalidate_profile(user_id):
    cache.delete(_profile_key(user_id))


def _rank_ver_key(user_id):
    return build_key("taste_rank_ver", user_id=user_id)


def rank_version(user_id):
    """Part of the foryou_rank cache key. Deliberately NOT bumped by ordinary
    activity (that would reshuffle the feed mid-scroll) — only by a reset."""
    return cache.get(_rank_ver_key(user_id), 0) if user_id else 0


def bump_rank_version(user_id):
    try:
        cache.incr(_rank_ver_key(user_id))
    except ValueError:
        cache.set(_rank_ver_key(user_id), 1, None)


EMPTY_PROFILE = {'cats': {}, 'artists': {}, 'terms': {}, 'saved': [], 'seen': {}, 'signal': 0.0}


def build_profile(user):
    key = _profile_key(user.id)
    cached = cache.get(key)
    if cached is not None:
        return cached

    now   = timezone.now()
    index = catalogue_index()
    cats, artists, terms = defaultdict(float), defaultdict(float), defaultdict(float)
    saved, seen = set(), defaultdict(int)

    def add_item(item, w):
        cats[_norm(item.get('category'))] += w
        artists[_norm(item.get('artist'))] += w
        for word in _words(item.get('title')):
            terms[word] += w * 0.4

    for s in SavedArtwork.objects.filter(user=user):
        sid = str(s.artwork_id)
        saved.add(sid)
        # Prefer the live catalogue entry; fall back to the snapshot stored
        # at save time (artwork_data) if the item has since left the catalogue.
        item = index.get(sid) or (s.artwork_data or None)
        if item:
            add_item(item, SAVE_WEIGHT * _decay(s.saved_at, now))

    since  = now - timedelta(days=EVENT_WINDOW_DAYS)
    events = (CatalogueEvent.objects
              .filter(user=user, created_at__gte=since)
              .order_by('-created_at')[:MAX_EVENTS])
    for e in events:
        w = e.weight * _decay(e.created_at, now)
        if e.kind in (CatalogueEvent.VIEW, CatalogueEvent.DWELL):
            item = index.get(e.artwork_id)
            if item:
                add_item(item, w)
                seen[e.artwork_id] += 1
        elif e.kind == CatalogueEvent.CATEGORY:
            cats[_norm(e.term)] += w
        elif e.kind == CatalogueEvent.SEARCH:
            for word in _words(e.term):
                terms[word] += w

    cats.pop('', None); artists.pop('', None)
    profile = {
        'cats': dict(cats), 'artists': dict(artists), 'terms': dict(terms),
        'saved': list(saved), 'seen': dict(seen),
        'signal': float(sum(cats.values()) + sum(artists.values())),
    }
    cache.set(key, profile, PROFILE_TTL)
    return profile


# ── ranking ───────────────────────────────────────────────────────────────

def _cat_affinity(item_cat, cats):
    if not item_cat:
        return 0.0
    return sum(v for k, v in cats.items() if k and (k in item_cat or item_cat in k))


def rank_items(items, profile, pop, seed):
    """
    Returns [{'id': ..., 'why': ...}] best-first.

    - Personal part: category (x3), artist (x4), title words, scaled to 0–10
      so it can't be drowned out or run away.
    - Already-saved items are damped (you know them); repeatedly-viewed
      ones are damped less.
    - Popularity adds a small log-scaled boost, and a seeded jitter keeps
      the feed from being identical every day. Seeded per user + day, so
      the order is stable across pages within a day.
    - Every EXPLORE_EVERY-th slot goes to something outside the profile.
    """
    rnd      = random.Random(seed)
    personal = profile.get('signal', 0.0) >= MIN_SIGNAL
    saved    = set(profile.get('saved', []))
    seen     = profile.get('seen', {})

    rows, max_raw = [], 0.0
    for item in items:
        sid = str(item.get('id'))
        parts = (0.0, 0.0, 0.0)
        if personal:
            p_cat  = 3 * _cat_affinity(_norm(item.get('category')), profile['cats'])
            p_art  = 4 * profile['artists'].get(_norm(item.get('artist')), 0.0)
            p_term = sum(profile['terms'].get(w, 0.0) for w in _words(item.get('title')))
            parts  = (p_cat, p_art, p_term)
        raw = sum(parts)
        if sid in saved:
            raw *= 0.3
        elif sid in seen:
            raw /= (1 + 0.5 * seen[sid])
        max_raw = max(max_raw, raw)
        rows.append((item, sid, raw, parts))

    scale  = 10.0 / max_raw if max_raw > 0 else 0.0
    scored = []
    for item, sid, raw, parts in rows:
        pop_score = math.log1p(pop.get(sid, 0.0))
        score = raw * scale + 0.6 * pop_score + rnd.random() * 0.8
        scored.append((score, raw, sid, parts, item, pop_score))
    scored.sort(key=lambda r: -r[0])

    liked = [r for r in scored if r[1] > 0]
    rest  = [r for r in scored if r[1] <= 0]

    ordered, li, ri = [], 0, 0
    while li < len(liked) or ri < len(rest):
        want_fresh = (len(ordered) + 1) % EXPLORE_EVERY == 0
        if (want_fresh and ri < len(rest)) or li >= len(liked):
            ordered.append(rest[ri]); ri += 1
        else:
            ordered.append(liked[li]); li += 1

    out = []
    for score, raw, sid, parts, item, pop_score in ordered:
        why = None
        if raw > 0:
            best = max(range(3), key=lambda i: parts[i])
            if best == 0 and item.get('category'):
                why = f"Because you like {item['category']}"
            elif best == 1 and item.get('artist'):
                why = f"More from {item['artist']}"
            else:
                why = "Matches what you've searched for"
        elif pop_score > 0:
            why = "Popular right now"
        out.append({'id': sid, 'why': why})
    return out


def daily_seed(user_id):
    return f"{user_id or 'anon'}:{date.today().isoformat()}"