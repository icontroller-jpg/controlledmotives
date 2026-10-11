// src/lib/backupFetch.js
// Never leave the page empty: paint the best copy we have immediately, then
// replace it with fresher data as it arrives.
//   1. local copy (IndexedDB)         - instant, returning visitors
//   2. Cloudinary snapshot (CDN)      - fast, even for first-time visitors
//   3. live API                       - may take minutes if Render is cold;
//                                       we wait, we do NOT abort it early
// onData(data, isStale) is called for each better copy; live always wins.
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
  valid = (d) => !!d,
  liveTimeoutMs = 150000,
  snapshotTimeoutMs = 8000,
}) {
  let liveDone = false;

  // 1. local copy
  try {
    const cached = await getCached(key);
    if (cached && valid(cached)) onData(cached, true);
  } catch { /* ignore */ }

  // 2. snapshot, in parallel with live; ignored if live already won
  const snapP = snapshot
    ? fetchJson(snapshot, snapshotTimeoutMs)
        .then((d) => {
          if (!liveDone && valid(d)) {
            onData(d, true);
            try { setCached(key, d); } catch { /* ignore */ }
          }
        })
        .catch(() => {})
    : Promise.resolve();

  // 3. live
  let result = null;
  try {
    const d = await fetchJson(live, liveTimeoutMs);
    liveDone = true;
    if (valid(d)) {
      onData(d, false);
      try { setCached(key, d); } catch { /* ignore */ }
      result = d;
    }
  } catch { /* backend down: whatever was painted stays */ }
  await snapP;
  return result;
}