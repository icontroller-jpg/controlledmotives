
const BASE = (
  import.meta.env.VITE_API_URL ||
  'https://api.controlledmotives.com'
).replace(/\/+$/, '');

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;

const DEFAULT_TIMEOUT_MS = 15000;
const MAX_ATTEMPTS = 3;

const RETRYABLE_STATUS_CODES = [408, 425, 429, 500, 502, 503, 504];

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function createTimeoutSignal(timeoutMs) {
  if (
    typeof AbortSignal !== 'undefined' &&
    typeof AbortSignal.timeout === 'function'
  ) {
    return AbortSignal.timeout(timeoutMs);
  }

  return undefined;
}

function requestWithRetry(
  url,
  options = {},
  {
    attempts = MAX_ATTEMPTS,
    timeoutMs = DEFAULT_TIMEOUT_MS,
  } = {}
) {
  return (async () => {
    let lastError;

    for (let attempt = 1; attempt <= attempts; attempt++) {
      try {
        const signal = createTimeoutSignal(timeoutMs);

        const response = await fetch(url, {
          ...options,
          ...(signal ? { signal } : {}),
        });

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

    throw lastError || new Error('Request failed.');
  })();
}

export function initializeGoogleAuth(callback) {
  if (!GOOGLE_CLIENT_ID) {
    throw new Error('VITE_GOOGLE_CLIENT_ID is not configured.');
  }

  if (typeof callback !== 'function') {
    throw new Error('Google authentication callback is required.');
  }

  if (!window.google?.accounts?.id) {
    throw new Error('Google Identity Services has not loaded.');
  }

  window.google.accounts.id.initialize({
    client_id: GOOGLE_CLIENT_ID,
    callback,
  });
}

export async function googleLogin(credential) {
  if (!credential || typeof credential !== 'string') {
    throw new Error('Google credential is missing or invalid.');
  }

  let response;

  try {
    response = await requestWithRetry(
      `${BASE}/api/google_auth/`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({ credential }),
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
      `Invalid server response (HTTP ${response.status}).`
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

export { GOOGLE_CLIENT_ID };

export default googleLogin;
