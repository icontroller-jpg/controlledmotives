// src/lib/savedStore.js
// One shared copy of "which artworks has this account saved", so every card
// can show the right state without each firing its own request.
//   - loaded once from api.getSavedPosts() (GET /api/saved-artworks/)
//   - toggled with api.toggleSavePost(id) (POST /api/artworks/<id>/save/),
//     optimistically, and rolled back if the request fails
import { useEffect, useSyncExternalStore } from 'react';
import { api } from '../api';
import { isSignedIn } from './galleryEvents';

let saved = new Set();
let snapshot = saved;
let loadedFor = null;     // username the current set was loaded for
let inflight = null;
const pending = new Set();
const subs = new Set();

const who = () => localStorage.getItem('username') || '';
const emit = () => { snapshot = new Set(saved); subs.forEach(fn => fn()); };

// The saved endpoint may return ids, artwork objects, or {artwork: ...} rows.
const toId = (x) => {
  if (x == null) return null;
  if (typeof x !== 'object') return String(x);
  if (x.artwork && typeof x.artwork === 'object') return x.artwork.id != null ? String(x.artwork.id) : null;
  const v = x.artwork_id ?? x.artwork ?? x.id;
  return v == null ? null : String(v);
};

export function loadSaved() {
  if (!isSignedIn()) return;
  const me = who();
  if (loadedFor === me || inflight) return;
  inflight = api.getSavedPosts()
    .then((data) => {
      const list = data?.results || data?.saved_ids || data || [];
      // union with anything already known (seeded from a card/detail payload)
      const fromServer = (Array.isArray(list) ? list : []).map(toId).filter(Boolean);
      saved = new Set([...saved, ...fromServer]);
      loadedFor = me;
      emit();
    })
    .catch(() => { /* best effort; retried on the next mount */ })
    .finally(() => { inflight = null; });
}

// A catalogue payload can say `is_saved` for the logged-in user (the detail
// page already relies on that). Seed the shared store from it so every view
// agrees. Never overrides a toggle that is currently in flight.
export function seedSaved(id, isSaved) {
  if (typeof isSaved !== 'boolean') return;
  const key = String(id);
  if (pending.has(key) || saved.has(key) === isSaved) return;
  if (isSaved) saved.add(key); else saved.delete(key);
  emit();
}

export async function toggleSaved(id) {
  const key = String(id);
  if (pending.has(key)) return;           // ignore double-clicks while in flight
  pending.add(key);
  const was = saved.has(key);
  if (was) saved.delete(key); else saved.add(key);
  emit();
  try {
    const res = await api.toggleSavePost(id);
    // If the server says which state it ended up in, trust it.
    const now = res && (typeof res.saved === 'boolean' ? res.saved
      : typeof res.is_saved === 'boolean' ? res.is_saved : null);
    if (now !== null && now !== !was) {
      if (now) saved.add(key); else saved.delete(key);
      emit();
    }
  } catch (err) {
    if (was) saved.add(key); else saved.delete(key);   // roll back
    emit();
    throw err;
  } finally {
    pending.delete(key);
  }
}

export function useSavedIds() {
  useEffect(() => { loadSaved(); }, []);
  return useSyncExternalStore(
    (cb) => { subs.add(cb); return () => subs.delete(cb); },
    () => snapshot,
  );
}