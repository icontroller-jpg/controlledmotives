// src/lib/accounts.js
// Client-side multi-account store. Each saved account keeps its own tokens,
// and "switching" swaps the active tokens and reloads the app.

const KEY = 'saved_accounts';

const read = () => {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
};

const write = (list) => localStorage.setItem(KEY, JSON.stringify(list));

export const getAccounts = () => read();

export const getActiveUsername = () => {
  const token = localStorage.getItem('access_token');
  if (!token) return null;
  return read().find(a => a.access_token === token)?.username ?? null;
};

/**
 * Save (or refresh) the currently logged-in user in the account list.
 * Call this whenever you know who is logged in (e.g. once the profile loads).
 */
export function saveCurrentAccount({ username, avatar }) {
  const access_token = localStorage.getItem('access_token');
  if (!access_token || !username) return;
  const refresh_token = localStorage.getItem('refresh_token') || null;

  const list = read().filter(a => a.username !== username);
  list.unshift({ username, avatar: avatar ?? null, access_token, refresh_token });
  write(list);
}

/** Make `account` the active user, then reload so all state and caches reset. */
export function switchToAccount(account) {
  localStorage.setItem('access_token', account.access_token);
  if (account.refresh_token) localStorage.setItem('refresh_token', account.refresh_token);
  else localStorage.removeItem('refresh_token');
  window.dispatchEvent(new Event('auth-change'));
  window.location.assign('/');
}

/** Remove one saved account. If it is the active one, log out of it too. */
export function removeAccount(username) {
  const target = read().find(a => a.username === username);
  write(read().filter(a => a.username !== username));
  if (target && target.access_token === localStorage.getItem('access_token')) {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    window.dispatchEvent(new Event('auth-change'));
    window.location.assign('/login');
  }
}

/** Keep the current account saved, log out of the active session, go to login. */
export function addAnotherAccount() {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  window.dispatchEvent(new Event('auth-change'));
  window.location.assign('/login');
}