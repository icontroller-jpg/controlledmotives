// lib/preferences.js
//
// Lightweight "taste profile" for the gallery. Every interaction adds a
// weighted score to the artwork's category, artist and title/tag words.
// Scores decay over time (half-life below), so what you did this week
// matters more than what you did months ago.
//
// Stored in localStorage on this device. To follow the account across
// devices, mirror loadPrefs()/savePrefs() to a server endpoint.

const KEY       = 'cm:prefs:v1';
const HALF_LIFE = 21 * 24 * 3600 * 1000; // 21 days
const MAX_KEYS  = 60;                    // per bucket, keeps storage small

// How much each kind of activity says about taste.
export const WEIGHTS = {
  save:     5,    // strongest signal
  like:     3,
  view:     2,    // opened an artwork
  category: 1.5,  // tapped a category chip
  search:   1,
};

const STOP = new Set([
  'the', 'and', 'for', 'with', 'from', 'untitled', 'study', 'series',
  'work', 'art', 'artwork', 'part', 'new', 'old',
]);

const norm = s => String(s || '').trim().toLowerCase();

function tokens(...parts) {
  return parts
    .flat()
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter(w => w.length > 3 && !STOP.has(w));
}

// Field names differ between catalogues — read defensively.
function fieldsOf(a = {}) {
  return {
    category: norm(a.category || a.medium || a.type),
    artist:   norm(a.artist || a.artist_name || a.creator || a.username),
    words:    tokens(a.title, a.tags),
  };
}

// ── storage ────────────────────────────────────────────────────────────
const empty = () => ({ v: 1, cats: {}, artists: {}, terms: {} });

export function loadPrefs() {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? { ...empty(), ...JSON.parse(raw) } : empty();
  } catch {
    return empty();
  }
}

function savePrefs(p) {
  try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* private mode / quota */ }
}

export function resetPreferences() {
  try { localStorage.removeItem(KEY); } catch { /* ignore */ }
}

// ── scoring ────────────────────────────────────────────────────────────
function eff(entry, now = Date.now()) {
  if (!entry) return 0;
  return entry.s * Math.pow(0.5, (now - entry.t) / HALF_LIFE);
}

function bump(bucket, key, w, now) {
  if (!key) return;
  bucket[key] = { s: eff(bucket[key], now) + w, t: now };
}

function prune(bucket, now) {
  const keys = Object.keys(bucket);
  if (keys.length <= MAX_KEYS) return;
  keys
    .sort((a, b) => eff(bucket[b], now) - eff(bucket[a], now))
    .slice(MAX_KEYS)
    .forEach(k => delete bucket[k]);
}

/** Record an interaction with an artwork. type: save | like | view */
export function recordSignal(type, artwork) {
  const w = WEIGHTS[type];
  if (!w || !artwork) return;
  const now = Date.now();
  const p   = loadPrefs();
  const f   = fieldsOf(artwork);

  bump(p.cats, f.category, w, now);
  bump(p.artists, f.artist, w, now);
  f.words.forEach(word => bump(p.terms, word, w * 0.4, now));

  prune(p.cats, now); prune(p.artists, now); prune(p.terms, now);
  savePrefs(p);
}

/** Undo a save/like (the unsave/unlike path). */
export function removeSignal(type, artwork) {
  const w = WEIGHTS[type];
  if (!w || !artwork) return;
  const now = Date.now();
  const p   = loadPrefs();
  const f   = fieldsOf(artwork);
  bump(p.cats, f.category, -w, now);
  bump(p.artists, f.artist, -w, now);
  savePrefs(p);
}

/** Record a tapped category chip, using the API category value. */
export function recordCategory(apiCategory) {
  if (!apiCategory || apiCategory === 'All') return;
  const now = Date.now();
  const p   = loadPrefs();
  bump(p.cats, norm(apiCategory), WEIGHTS.category, now);
  savePrefs(p);
}

/** Record a search the user actually committed to (3+ chars). */
export function recordSearch(q) {
  const words = tokens(q);
  if (!words.length) return;
  const now = Date.now();
  const p   = loadPrefs();
  words.forEach(w => bump(p.terms, w, WEIGHTS.search, now));
  prune(p.terms, now);
  savePrefs(p);
}

/** Enough activity to personalise? */
export function hasSignals(p = loadPrefs()) {
  const now = Date.now();
  const total = [p.cats, p.artists]
    .flatMap(b => Object.values(b))
    .reduce((sum, e) => sum + Math.max(0, eff(e, now)), 0);
  return total >= 3;
}

/** Category keys the user leans toward, strongest first. */
export function topCategoryKeys(p = loadPrefs(), n = 3) {
  const now = Date.now();
  return Object.entries(p.cats)
    .map(([k, e]) => [k, eff(e, now)])
    .filter(([, s]) => s > 0.5)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([k]) => k);
}

function scoreItem(item, p, now) {
  const f = fieldsOf(item);
  let s = 0;

  if (f.category) {
    for (const [k, e] of Object.entries(p.cats)) {
      if (f.category === k || f.category.includes(k) || k.includes(f.category)) {
        s += 3 * eff(e, now);
      }
    }
  }
  if (f.artist) s += 4 * eff(p.artists[f.artist], now);
  f.words.forEach(w => { s += eff(p.terms[w], now); });
  return s;
}

/**
 * Re-order items by taste. Every 5th slot is kept for something outside
 * the profile, so the feed doesn't collapse into a single style.
 */
export function rankItems(items, p = loadPrefs()) {
  if (!items.length || !hasSignals(p)) return items;
  const now = Date.now();

  const scored = items.map((it, i) => ({ it, i, s: scoreItem(it, p, now) }));
  const liked  = scored.filter(x => x.s > 0).sort((a, b) => b.s - a.s || a.i - b.i);
  const fresh  = scored.filter(x => x.s <= 0).sort((a, b) => a.i - b.i);
  if (!liked.length) return items;

  const out = [];
  let l = 0, f = 0;
  while (l < liked.length || f < fresh.length) {
    const wantFresh = (out.length + 1) % 5 === 0;
    if (wantFresh && f < fresh.length)      out.push(fresh[f++].it);
    else if (l < liked.length)              out.push(liked[l++].it);
    else                                    out.push(fresh[f++].it);
  }
  return out;
}