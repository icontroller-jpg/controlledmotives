// src/lib/offlineCache.js
//
// Minimal IndexedDB-backed cache for "show it now, reconcile later" pages.
// No dependencies -- a thin promise wrapper around raw IndexedDB.
//
// This is deliberately dumb: one object store, keyed by an arbitrary
// string, storing whatever JSON-serializable value you give it. It is
// NOT a write queue -- there's nothing here for offline mutations. It
// only exists to let a read-only page (home feed, gallery) paint
// instantly from the last good response instead of a spinner or a
// blank/error screen when the network or backend is down.
//
// Usage:
//   import { getCached, setCached } from '../lib/offlineCache';
//   const cached = await getCached('home:artworks');   // null on miss
//   await setCached('home:artworks', freshData);

const DB_NAME = 'cm-offline-cache';
const DB_VERSION = 1;
const STORE = 'pages';

function openDb() {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE)) {
        req.result.createObjectStore(STORE);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

/**
 * Read a cached value. Resolves to `null` on a miss, on any IndexedDB
 * error, or in environments without IndexedDB (SSR, old Safari in
 * private mode, etc.) -- a cache miss is never allowed to throw and
 * break the page that's asking for it.
 */
export async function getCached(key) {
  try {
    const db = await openDb();
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly');
      const req = tx.objectStore(STORE).get(key);
      req.onsuccess = () => resolve(req.result ? req.result.data : null);
      req.onerror = () => reject(req.error);
    });
  } catch {
    return null;
  }
}

/**
 * Write a value to the cache. Best-effort -- a failed write is swallowed
 * rather than thrown, because losing the optimization is fine; crashing
 * the page that just successfully fetched real data is not.
 */
export async function setCached(key, data) {
  try {
    const db = await openDb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite');
      tx.objectStore(STORE).put({ data, cachedAt: Date.now() }, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } catch {
    // no-op
  }
}