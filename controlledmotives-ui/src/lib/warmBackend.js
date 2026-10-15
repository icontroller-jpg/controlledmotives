// src/lib/warmBackend.js
// Wake the Render backend early. A fire-and-forget GET to the cheap /api/home/
// endpoint. `keepalive` lets the request survive a page navigation, so calling
// this right before redirecting to Google's consent screen starts the boot
// while the user is still picking their account.
const BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';

let last = 0;

export function warmBackend({ force = false } = {}) {
  const now = Date.now();
  if (!force && now - last < 30000) return;
  last = now;
  try {
    fetch(`${BASE}/api/home/`, { mode: 'no-cors', keepalive: true, cache: 'no-store' })
      .catch(() => {});
  } catch { /* best effort */ }
}