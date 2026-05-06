const PROXY = 'https://controlledmotives-jpg.onrender.com';

function authHeaders(extra = {}) {
  const token = localStorage.getItem('access_token');
  return { Authorization: `Bearer ${token}`, ...extra };
}

export async function getProfile() {
  const res = await fetch(`${PROXY}/api/profile/me/`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error('Failed to fetch profile');
  return res.json();
}

export async function updateProfile(formData) {
  const res = await fetch(`${PROXY}/api/profile/update/`, {
    method:  'PATCH',
    headers: authHeaders(),
    body:    formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw err;
  }
  return res.json();
}

export async function changeEmail(email) {
  const res = await fetch(`${PROXY}/api/profile/change-email/`, {
    method:  'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body:    JSON.stringify({ email }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw err;
  }
  return res.json();
}

export async function changePassword(old_password, new_password) {
  const res = await fetch(`${PROXY}/api/profile/change-password/`, {
    method:  'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body:    JSON.stringify({ old_password, new_password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw err;
  }
  return res.json();
}