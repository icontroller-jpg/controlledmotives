// src/lib/backupFetch.js
// Never leave the page empty: paint the best copy we have immediately, then
// replace it with fresher data as it arrives.
//   1. local copy (IndexedDB)         - instant, returning visitors
//   2. Cloudinary snapshot (CDN)      - fast, even for first-time visitors
//   3. live API                       - may take minutes if Render is cold;
//                                       we wait, we do NOT abort it early
// onData(data, isStale) is called for each better copy; live always wins.
//
// live      : URL string (plain fetch) OR a function returning a promise
//             (e.g. () => api.getArtworks(), to keep auth/token refresh)
// select    : normalises any source (local/snapshot/live) to the shape the
//             page uses, e.g. d => Array.isArray(d) ? d : d.results ?? []
// valid     : checked on the SELECTED value; invalid copies are ignored
// onError   : called with the live error, if live fails
import { getCached, setCached } from './offlineCache';

const CLOUD = 'xzqmvsql';
export const snapshotUrl = (name) =>
  `https://res.cloudinary.com/${CLOUD}/raw/upload/snapshots/${name}.json`;

async function fetchJson(url, timeoutMs) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(url, { signal: ctrl.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(t);
  }
}

export async function loadWithBackup({
  key,
  live,
  snapshot,
  onData,
  onError,
  select = (d) => d,
  valid = (d) => !!d,
  liveTimeoutMs = 150000,
  snapshotTimeoutMs = 8000,
}) {
  let liveDone = false;
  const ok = (raw) => {
    try { return valid(select(raw)); } catch { return false; }
  };

  // 1. local copy
  try {
    const cached = await getCached(key);
    if (cached && ok(cached)) onData(select(cached), true);
  } catch { /* ignore */ }

  // 2. snapshot, in parallel with live; ignored if live already won
  const snapP = snapshot
    ? fetchJson(snapshot, snapshotTimeoutMs)
        .then((d) => {
          if (!liveDone && ok(d)) {
            const v = select(d);
            onData(v, true);
            try { setCached(key, v); } catch { /* ignore */ }
          }
        })
        .catch(() => {})
    : Promise.resolve();

  // 3. live
  let result = null;
  try {
    const raw = typeof live === 'function' ? await live() : await fetchJson(live, liveTimeoutMs);
    liveDone = true;
    if (ok(raw)) {
      const v = select(raw);
      onData(v, false);
      try { setCached(key, v); } catch { /* ignore */ }
      result = v;
    }
  } catch (err) {
    if (onError) onError(err);
  }
  await snapP;
  return result;
}