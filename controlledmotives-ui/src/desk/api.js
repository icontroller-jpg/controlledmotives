// Deliberately separate from ../api: different credentials, no localStorage tokens,
// and no redirect to the social app's login page.
import { refreshToken } from '../api';

const BASE = import.meta.env.DEV
  ? ''
  : (import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com');

const TOKEN_KEY = 'desk_session'; // sessionStorage: ends when the tab closes

export const session = {
  get: () => { try { return sessionStorage.getItem(TOKEN_KEY); } catch { return null; } },
  set: (t) => { try { sessionStorage.setItem(TOKEN_KEY, t); } catch { /* private mode */ } },
  clear: () => { try { sessionStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ } },
};

function flatten(data, key = '') {
  if (typeof data === 'string') {
    const label = key && !/^(detail|non_field_errors|\d+)$/.test(key) ? `${key.replace(/_/g, ' ')}: ` : '';
    return [label + data];
  }
  if (data && typeof data === 'object') {
    return Object.entries(data).flatMap(([k, v]) => flatten(v, /^\d+$/.test(k) ? key : k));
  }
  return [];
}

export async function request(path, { method = 'GET', body, headers = {}, blob = false } = {}) {
  const isForm = body instanceof FormData;
  let res;
  try {
    res = await fetch(`${BASE}/api/desk/${path}`, {
      method,
      headers: { ...(body && !isForm ? { 'Content-Type': 'application/json' } : {}), ...headers },
      body: body ? (isForm ? body : JSON.stringify(body)) : undefined,
      cache: 'no-store',
      credentials: 'omit',
    });
  } catch {
    throw new Error('We could not reach the server. Check your connection and try again.');
  }
  if (!res.ok) {
    let data = null;
    try { data = await res.json(); } catch { /* not JSON */ }
    const err = new Error(flatten(data).join(' ') || `Something went wrong (${res.status}).`);
    err.status = res.status;
    throw err;
  }
  if (blob) return res.blob();
  if (res.status === 204) return null;
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

export async function desk(path, options = {}) {
  const token = session.get();
  try {
    return await request(path, {
      ...options,
      headers: token ? { Authorization: `Desk ${token}` } : {},
    });
  } catch (err) {
    if (err.status === 401 && token) {
      session.clear();
      window.dispatchEvent(new Event('desk-signed-out'));
    }
    throw err;
  }
}




export async function socialAdminDesk(path, options = {}) {
  // access_token is the canonical key used by the main social app.
  const token =
    localStorage.getItem('access_token') ||
    localStorage.getItem('access');

  if (!token) {
    throw new Error('Please sign in to your administrator account.');
  }

  const sendRequest = (accessToken) =>
    request(path, {
      ...options,
      headers: {
        ...(options.headers || {}),
        Authorization: `Bearer ${accessToken}`,
      },
    });

  try {
    // First attempt with the current access token.
    return await sendRequest(token);

  } catch (err) {
    // Only refresh when authentication has expired.
    if (err.status !== 401) {
      throw err;
    }

    try {
      // Reuse the main application's refresh-token implementation.
      const refreshed = await refreshToken();

      const newToken =
        refreshed?.access ||
        localStorage.getItem('access_token');

      if (!newToken) {
        throw new Error('Access token refresh failed.');
      }

      // Retry the original request exactly once.
      return await sendRequest(newToken);

    } catch {
      throw new Error(
        'Your administrator session has expired. Please sign in again.'
      );
    }
  }
}


export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement('a'), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}