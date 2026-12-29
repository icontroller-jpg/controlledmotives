// Studio film: public read, artist-only upload and remove. Uses its own fetches so the
// large shared api file stays untouched; the token handling mirrors api/index.js.
import { api } from './index';

const BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';

const authHeader = () => {
  const t = localStorage.getItem('access_token');
  return t ? { Authorization: `Bearer ${t}` } : {};
};

async function fail(res) {
  let msg = '';
  try { msg = (await res.json()).detail || ''; } catch { /* not JSON */ }
  throw new Error(msg || `The upload failed (${res.status}).`);
}

export async function getStudioFilm(username) {
  const res = await fetch(`${BASE}/api/studio-film/${encodeURIComponent(username)}/`);
  if (!res.ok) return null;
  return (await res.json()).film || null;
}

export async function saveStudioFilm(file, caption) {
  try { await api.refreshToken(); } catch { /* the call below reports a real auth failure */ }
  const body = new FormData();                 // no Content-Type header: the browser sets the boundary
  body.append('video', file);
  body.append('caption', caption || '');
  const res = await fetch(`${BASE}/api/studio-film/`, { method: 'POST', headers: authHeader(), body });
  if (!res.ok) await fail(res);
  return (await res.json()).film;
}

export async function removeStudioFilm() {
  try { await api.refreshToken(); } catch { /* see above */ }
  const res = await fetch(`${BASE}/api/studio-film/`, { method: 'DELETE', headers: authHeader() });
  if (!res.ok) await fail(res);
}