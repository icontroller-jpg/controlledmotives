const BASE = import.meta.env.VITE_API_URL || 'https://controlledmotives-jpg.onrender.com';

// ── Auth token ─────────────────────────────────────────────────────────────

const getAuthHeaders = () => {
  const token = localStorage.getItem('access_token');
  return token
    ? { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' }
    : { 'Content-Type': 'application/json' };
};

// ── Error surfacing ──────────────────────────────────────────────────────
// Reads the JSON error body Django sent (e.g. {"error": "...", "detail": "..."})
// instead of just throwing a generic "API error 500". Falls back to the
// generic message if the response isn't JSON at all (e.g. a raw HTML error
// page from a proxy in front of Django rather than something Django itself
// returned) — that case still needs server-side logs to diagnose.

const readErrorMessage = async (res) => {
  let message = `API error ${res.status}`;
  try {
    const body = await res.clone().json();
    if (body?.error)  message = body.error;
    if (body?.detail) message += ` — ${body.detail}`;
  } catch {
    // not JSON — keep the generic message
  }
  return message;
};

// ── Token refresh ──────────────────────────────────────────────────────────

const doRefreshToken = async () => {
  const refresh = localStorage.getItem('refresh_token');
  if (!refresh) throw new Error('No refresh token');
  const res = await fetch(`${BASE}/api/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh }),
  });
  if (!res.ok) throw new Error('Refresh failed');
  const data = await res.json();
  if (data.access) localStorage.setItem('access_token', data.access);
  return data;
};

// ── Core fetchers ──────────────────────────────────────────────────────────

const get = async (path, auth = false, _retry = true) => {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: auth ? getAuthHeaders() : { 'Content-Type': 'application/json' },
    });
  } catch (networkErr) {
    throw new Error(`Network error: ${networkErr.message}`);
  }

  if (res.status === 401 && auth && _retry) {
    try {
      await doRefreshToken();
      return get(path, auth, false);
    } catch {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user_type');
      throw new Error('Session expired. Please log in again.');
    }
  }
  if (!res.ok) throw new Error(await readErrorMessage(res));
  return res.json();
};

const post = async (path, body, auth = true, _retry = true) => {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: JSON.stringify(body),
    });
  } catch (networkErr) {
    throw new Error(`Network error: ${networkErr.message}`);
  }

  if (res.status === 401 && auth && _retry) {
    try {
      await doRefreshToken();
      return post(path, body, auth, false);
    } catch {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user_type');
      throw new Error('Session expired. Please log in again.');
    }
  }
  if (!res.ok) throw new Error(await readErrorMessage(res));
  return res.json();
};

const del = async (path) => {
  const res = await fetch(`${BASE}${path}`, {
    method: 'DELETE',
    headers: getAuthHeaders(),
  });
  if (!res.ok) throw new Error(await readErrorMessage(res));
  return res.status === 204 ? null : res.json();
};

const uploadFile = async (path, formData, _retry = true) => {
  const token   = localStorage.getItem('access_token');
  const headers = token ? { 'Authorization': `Bearer ${token}` } : {};
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: 'POST',
      headers,
      body: formData,
    });
  } catch (networkErr) {
    throw new Error(`Network error: ${networkErr.message}`);
  }

  if (res.status === 401 && _retry) {
    try {
      await doRefreshToken();
      return uploadFile(path, formData, false);
    } catch {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user_type');
      throw new Error('Session expired. Please log in again.');
    }
  }
  if (!res.ok) throw new Error(await readErrorMessage(res));
  return res.json();
};

// ── Auth helpers ───────────────────────────────────────────────────────────

const storeAuthResponse = (data) => {
  if (data.access)          localStorage.setItem('access_token',  data.access);
  if (data.refresh)         localStorage.setItem('refresh_token', data.refresh);
  if (data.user_type)       localStorage.setItem('user_type',     data.user_type);
  if (data.user?.user_type) localStorage.setItem('user_type',     data.user.user_type);
  if (data.user?.username)  localStorage.setItem('username',      data.user.username);
};

export const getUserType = () => localStorage.getItem('user_type') || 'artist';

export const login = async (username, password) => {
  const res = await fetch(`${BASE}/api/token/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) throw new Error(await readErrorMessage(res));
  const data = await res.json();
  storeAuthResponse(data);
  return data;
};

export const logout = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user_type');
  localStorage.removeItem('username');
};

export const refreshToken = doRefreshToken;

// ── API object ─────────────────────────────────────────────────────────────

export const api = {
  // ── Auth ──────────────────────────────────────────────────────────────

  login,
  logout,
  refreshToken,

  register: async (body) => {
    const res = await fetch(`${BASE}/auth/register`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await readErrorMessage(res));
    const data = await res.json();
    storeAuthResponse(data);
    return data;
  },

  handleOAuthCallback: (params) => {
    const data = {
      access:    params.get('access'),
      refresh:   params.get('refresh'),
      user_type: params.get('user_type'),
    };
    storeAuthResponse(data);
    return data;
  },

  // ── Artworks ───────────────────────────────────────────────────────────
  getArtworks:   (params = '') => get(`/api/artworks/${params}`),
  getArtwork:    (id)          => get(`/api/artworks/${id}/`),
  uploadArtwork: (formData)    => uploadFile('/api/artworks/', formData),
  toggleFlower:  (artworkId)   => post(`/api/artworks/${artworkId}/toggle_flower/`, {}),

  updateWalletAddress: async (walletAddress) => {
    const res = await fetch(`${BASE}/api/update-wallet/`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${localStorage.getItem('access_token')}`,
      },
      body: JSON.stringify({ wallet_address: walletAddress }),
    });
    if (!res.ok) throw new Error(await readErrorMessage(res));
    return res.json();
  },

  // ── Artists ────────────────────────────────────────────────────────────
  getArtists:      ()     => get('/api/artists/'),
  getArtist:       (id)   => get(`/api/artists/${id}/`),
  completeProfile: (body) => post('/auth/complete-profile', body),

  // ── Art Galleries (ArtGallery model, not user galleries) ───────────────
  getArtGalleries: (params = '') => get(`/api/art-galleries/${params}`),
  getArtGallery:   (id)          => get(`/api/art-galleries/${id}/`),
  uploadToGallery: (formData)    => uploadFile('/api/art-galleries/', formData),

  // ── Categories ─────────────────────────────────────────────────────────
  getCategories: () => get('/api/categories/', true),

  // ── Profile / Users ────────────────────────────────────────────────────
  getMyProfile:      ()         => get('/api/me/', true),
  getSuggestedUsers: ()         => get('/api/suggested-users/', true),
  toggleFollow:      (userId)   => post(`/api/follow/${userId}/`, {}),
  getUserProfile:    (username) => get(`/api/users/${username}/`, true),
  getUserArtworks:   (username) => get(`/api/users/${username}/artworks/`, true),

  // ── Pexels ─────────────────────────────────────────────────────────────
  getPexelsVideos: (query, page = 1) =>
    get(`/api/pexels/videos/?query=${encodeURIComponent(query)}&per_page=10&page=${page}`),

  // ── Posts ──────────────────────────────────────────────────────────────
  getPosts:     ()         => get('/api/posts/', true),
  createPost:   (formData) => uploadFile('/api/posts/', formData),
  getUserPosts: (username) => get(`/api/users/${username}/posts/`, true),
  deletePost:   (id)       => del(`/api/delete-post/${id}/`),

  // ── Subscriptions ──────────────────────────────────────────────────────
  subscribe:  (plan) => post('/api/subscribe/', { plan }),
  cancelPlan: ()     => post('/api/cancel-plan/', {}),
  getMyPlan:  ()     => get('/api/my-plan/', true),

  // ── Search ─────────────────────────────────────────────────────────────
  search:      (query) => get(`/api/search/?q=${encodeURIComponent(query)}`),
  searchUsers: (query) => get(`/api/users/search/?q=${encodeURIComponent(query)}`, true),

  // ── Purchases ──────────────────────────────────────────────────────────
  getMoonPayUrl:   (data) => post('/api/moonpay-url/', data),
  confirmPurchase: (data) => post('/api/confirm-purchase/', data),

  // ── Notifications ──────────────────────────────────────────────────────
  getNotifications:         ()   => get('/api/notifications/', true),
  getUnreadCount:           ()   => get('/api/notifications/unread-count/', true),
  markAllNotificationsRead: ()   => post('/api/notifications/mark-all-read/', {}),
  clearAllNotifications:    ()   => del('/api/notifications/delete-all/'),
  deleteNotification:       (id) => del(`/api/notifications/${id}/delete/`),
  markNotificationRead:     (id) => post(`/api/notifications/${id}/`, { read: true }),

  // ── Stories ────────────────────────────────────────────────────────────
  getStoryFeed:    ()         => get('/api/stories/feed/', true),
  uploadStory:     (formData) => uploadFile('/api/stories/', formData),
  markStoryViewed: (id)       => post(`/api/stories/${id}/view/`, {}),
  deleteStory:     (id)       => del(`/api/stories/${id}/delete/`),

  // ── Saved ──────────────────────────────────────────────────────────────
  getSavedPosts:  ()   => get('/api/saved-artworks/', true),
  toggleSavePost: (id) => post(`/api/artworks/${id}/save/`, {}),

  // ── Wallet ─────────────────────────────────────────────────────────────
  getTransactions:      ({ limit } = {}) => get('/api/wallet/history/?limit=' + (limit || 5), true),
  getWallet:            ()               => get('/api/wallet/', true),
  getOnChainBalance:    ()               => get('/api/wallet/balance/', true),
  sendInternal:         (body)           => post('/api/wallet/transfer/', body),
  estimateGas:          (body)           => post('/api/wallet/gas/estimate/', body),
  sendOnChain:          (body)           => post('/api/wallet/transfer/onchain/', body),
  getPayoutSetupIntent: ()               => post('/api/wallet/payout/setup-intent/', {}),
  attachPayoutCard:     (body)           => post('/api/wallet/payout/attach-card/', body),
  getPayoutCards:       ()               => get('/api/wallet/payout/cards/', true),
  deletePayoutCard:     (id)             => del(`/api/wallet/payout/cards/${id}/`),
  requestPayout:        (body)           => post('/api/wallet/payout/withdraw/', body),
  requestWithdrawalOtp: ()               => post('/api/wallet/otp/request/', {}),
  createDeposit:        (body)           => post('/api/wallet/deposit/create/', body),
  depositStatus:        (prepayId)       => get(`/api/wallet/deposit/status/?prepay_id=${prepayId}`, true),

  buyArtwork: ({ artwork_id, asset }) => post('/api/art/buy/', { artwork_id, asset }),

  getUrl: (url) => {
    const path = url.startsWith(BASE) ? url.slice(BASE.length) : url;
    return get(path, true);
  },

  // ── Gallery roster & invites ───────────────────────────────────────────

  // Public: get accepted artists on a gallery's roster
  // galleryId = the gallery's CustomUser.id (from user.id in profile response)
  getGalleryArtists: (galleryId) =>
    get(`/api/gallery-artists/${galleryId}/`, false),

  // Gallery owner: invite an artist by username
  sendGalleryInvite: (username) =>
    post('/api/gallery-invites/', { username }),

  // Artist: see pending invitations
  getGalleryInvitesPending: () =>
    get('/api/gallery-invites/pending/', true),

  // Artist: accept an invite
  acceptGalleryInvite: (inviteId) =>
    post(`/api/gallery-invites/${inviteId}/accept/`, {}),

  // Artist: decline an invite
  declineGalleryInvite: (inviteId) =>
    post(`/api/gallery-invites/${inviteId}/decline/`, {}),
};

export default api;