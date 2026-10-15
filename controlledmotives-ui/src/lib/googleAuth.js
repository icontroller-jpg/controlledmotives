// src/lib/googleAuth.js
// Helpers for signing in with a Google ID token against a backend that may
// still be waking up (Render cold start).
const BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';

// HTTP statuses that mean "the server isn't ready yet / slow down", not
// "your token is bad". Cloudflare's 52x are origin-unreachable errors.
const RETRYABLE = new Set([408, 425, 429, 502, 503, 504, 520, 521, 522, 523, 524]);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Read the (unverified) claims out of a Google ID token. For DISPLAY ONLY
// (name, photo) - the backend is the one that verifies the signature and
// decides who the user really is.
export function decodeJwt(token) {
  try {
    const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const json = decodeURIComponent(
      atob(part).split('').map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2)).join('')
    );
    return JSON.parse(json);
  } catch {
    return null;
  }
}

// POST the Google credential to /api/google_auth/, retrying while the backend
// boots. Resolves with the final Response (success OR a real 4xx/5xx error:
// the caller handles those). Throws only if we give up waiting, or the Google
// token itself expires (they last ~1 hour).
export async function postGoogleToken(credential, {
  exp,                       // token expiry, seconds since epoch (from decodeJwt)
  onWaking,                  // called once if the server is slow to answer
  maxWaitMs = 150000,
  attemptTimeoutMs = 45000,
  fetchImpl = (...a) => fetch(...a),
  sleepImpl = sleep,
} = {}) {
  const deadline = Date.now() + maxWaitMs;
  let attempt = 0;
  let wakingSent = false;
  const notifyWaking = () => { if (!wakingSent) { wakingSent = true; onWaking?.(); } };
  const wakeTimer = setTimeout(notifyWaking, 4000);

  try {
    for (;;) {
      attempt += 1;
      if (exp && Date.now() / 1000 > exp - 5) {
        throw new Error('Google sign-in expired. Please try again.');
      }

      let res = null;
      try {
        const signal = typeof AbortSignal !== 'undefined' && AbortSignal.timeout
          ? AbortSignal.timeout(attemptTimeoutMs)
          : undefined;
        res = await fetchImpl(`${BASE}/api/google_auth/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ token: credential }),
          signal,
        });
      } catch {
        res = null;          // network error / timeout: backend probably booting
      }

      if (res && !RETRYABLE.has(res.status)) return res;

      notifyWaking();
      if (Date.now() >= deadline) {
        throw new Error('The server is taking too long to wake up. Please try again in a minute.');
      }
      await sleepImpl(Math.min(2000 * attempt, 8000));   // also keeps us under 20 req/min
    }
  } finally {
    clearTimeout(wakeTimer);
  }
}