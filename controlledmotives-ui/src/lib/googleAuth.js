
/**
 * Controlled Motives - Google Authentication
 *
 * Google Identity Services -> Django production API.
 */

const BASE = (
  import.meta.env.VITE_API_URL ||
  'https://api.controlledmotives.com'
).replace(/\/+$/, '');

export const GOOGLE_CLIENT_ID =
  import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

const GOOGLE_AUTH_ENDPOINT = `${BASE}/api/google_auth/`;

const DEFAULT_TIMEOUT_MS = 15000;
const MAX_ATTEMPTS = 3;

const RETRYABLE_STATUS_CODES = [
  408, 425, 429, 500, 502, 503, 504,
];

export function decodeJwt(token) {
  if (!token || typeof token !== 'string') {
    throw new Error('Invalid Google ID token.');
  }

  try {
    const parts = token.split('.');

    if (parts.length !== 3) {
      throw new Error('Invalid JWT format.');
    }

    const base64 = parts[1]
      .replace(/-/g, '+')
      .replace(/_/g, '/');

    const padded = base64.padEnd(
      Math.ceil(base64.length / 4) * 4,
      '='
    );

    const binary = atob(padded);

    const bytes = Uint8Array.from(
      binary,
      character => character.charCodeAt(0)
    );

    return JSON.parse(
      new TextDecoder().decode(bytes)
    );
  } catch (error) {
    console.error('Google JWT decoding failed:', error);
    throw new Error('Unable to decode Google ID token.');
  }
}

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function requestWithRetry(
  url,
  options = {},
  {
    attempts = MAX_ATTEMPTS,
    timeoutMs = DEFAULT_TIMEOUT_MS,
  } = {}
) {
  let lastError;

  for (let attempt = 1; attempt <= attempts; attempt++) {
    try {
      const controller = new AbortController();

      const timeout = setTimeout(
        () => controller.abort(),
        timeoutMs
      );

      let response;

      try {
        response = await fetch(url, {
          ...options,
          signal: controller.signal,
        });
      } finally {
        clearTimeout(timeout);
      }

      if (
        RETRYABLE_STATUS_CODES.includes(response.status) &&
        attempt < attempts
      ) {
        await sleep(500 * attempt);
        continue;
      }

      return response;
    } catch (error) {
      lastError = error;

      if (attempt === attempts) break;

      await sleep(500 * attempt);
    }
  }

  throw lastError || new Error(
    'Authentication request failed.'
  );
}

/**
 * Send Google's ID token to Django.
 *
 * IMPORTANT: Django expects the field named "token",
 * not "credential".
 */
export async function googleLogin(credential) {
  if (!credential || typeof credential !== 'string') {
    throw new Error('Google credential is missing or invalid.');
  }

  let response;

  try {
    response = await requestWithRetry(
      GOOGLE_AUTH_ENDPOINT,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          token: credential,
        }),
      }
    );
  } catch (error) {
    console.error('Google authentication network error:', error);

    throw new Error(
      'Unable to connect to the authentication server. Please try again.'
    );
  }

  let data;

  try {
    data = await response.json();
  } catch {
    throw new Error(
      `Invalid authentication server response (HTTP ${response.status}).`
    );
  }

  if (!response.ok) {
    console.error('Google authentication failed:', {
      status: response.status,
      data,
    });

    throw new Error(
      data?.detail ||
      data?.error ||
      data?.message ||
      `Google sign-in failed (HTTP ${response.status}).`
    );
  }

  return data;
}

export async function postGoogleToken(credential) {
  return googleLogin(credential);
}

export function initializeGoogleAuth(callback) {
  if (!GOOGLE_CLIENT_ID) {
    throw new Error(
      'VITE_GOOGLE_CLIENT_ID is not configured.'
    );
  }

  if (typeof callback !== 'function') {
    throw new Error(
      'Google authentication callback is required.'
    );
  }

  if (!window.google?.accounts?.id) {
    throw new Error(
      'Google Identity Services has not loaded.'
    );
  }

  window.google.accounts.id.initialize({
    client_id: GOOGLE_CLIENT_ID,
    callback,
  });
}

export { BASE };

export default googleLogin;
