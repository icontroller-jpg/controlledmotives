// lib/galleryEvents.js
//
// Sends gallery activity (opens, time spent, searches, category taps) to the
// server, which turns it into the signed-in user's taste profile
// (POST /api/catalogue/events/ → profiles/personalization.py).
//
// - Events are queued and sent in batches (the endpoint takes up to 20),
//   every few seconds, so scrolling and clicking never wait on the network.
// - Everything is best-effort: a failed send is dropped silently and never
//   redirects to /login (session expiry is NOT a reason to interrupt browsing).
// - Logged-out visitors send nothing; Gallery.jsx uses the on-device profile
//   in lib/preferences.js for them instead.
import { useEffect } from 'react';
import { api } from '../api';

const BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';
const FLUSH_MS  = 4000;
const MAX_BATCH = 20;
const VIEW_DEDUPE_MS = 30 * 1000;

let queue = [];
let timer = null;
const recentViews = new Map(); // artwork_id -> last sent timestamp

export const isSignedIn = () => !!localStorage.getItem('access_token');

function schedule() {
  if (!timer) timer = setTimeout(flush, FLUSH_MS);
}

export async function flush() {
  clearTimeout(timer);
  timer = null;
  if (!queue.length) return;
  if (!isSignedIn()) { queue = []; return; }

  const batch = queue.splice(0, MAX_BATCH);
  try {
    await api.sendCatalogueEvents(batch);
  } catch {
    /* best effort — losing a few activity events is fine */
  }
  if (queue.length) schedule();
}

function push(event) {
  if (!isSignedIn()) return;
  queue.push(event);
  if (queue.length >= MAX_BATCH) flush();
  else schedule();
}

export function trackView(artworkId) {
  if (artworkId == null) return;
  const id  = String(artworkId);
  const now = Date.now();
  if (now - (recentViews.get(id) || 0) < VIEW_DEDUPE_MS) return; // double-clicks
  recentViews.set(id, now);
  push({ type: 'view', artwork_id: id });
}

export function trackDwell(artworkId, dwellMs) {
  if (artworkId == null || dwellMs < 1500) return; // bounces aren't a signal
  push({ type: 'dwell', artwork_id: String(artworkId), dwell_ms: Math.round(dwellMs) });
}

export function trackSearch(term) {
  const t = (term || '').trim();
  if (t.length >= 3) push({ type: 'search', term: t });
}

export function trackCategory(term) {
  if (term && term !== 'All') push({ type: 'category', term });
}

// When the tab is hidden or closed, flush with keepalive so the request
// survives the page going away (api.js's fetch wrapper can't do that).
function flushOnHide() {
  if (!queue.length || !isSignedIn()) return;
  const batch = queue.splice(0, MAX_BATCH);
  try {
    fetch(`${BASE}/api/catalogue/events/`, {
      method: 'POST',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${localStorage.getItem('access_token')}`,
      },
      body: JSON.stringify({ events: batch }),
    });
  } catch { /* ignore */ }
}

if (typeof document !== 'undefined') {
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushOnHide();
  });
  window.addEventListener('pagehide', flushOnHide);
}

/**
 * Use on the artwork detail page: counts time the tab is actually visible
 * and reports it when you leave. Longer = stronger signal (capped server-side).
 *
 *   useDwellTracking(artwork?.id);
 */
export function useDwellTracking(artworkId) {
  useEffect(() => {
    if (artworkId == null) return undefined;

    let total = 0;
    let since = document.visibilityState === 'visible' ? Date.now() : null;

    const onVis = () => {
      if (document.visibilityState === 'hidden') {
        if (since) { total += Date.now() - since; since = null; }
      } else if (!since) {
        since = Date.now();
      }
    };
    document.addEventListener('visibilitychange', onVis);

    return () => {
      document.removeEventListener('visibilitychange', onVis);
      if (since) total += Date.now() - since;
      trackDwell(artworkId, total);
      flush();
    };
  }, [artworkId]);
}