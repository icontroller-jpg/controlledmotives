const BASE = import.meta.env.VITE_API_URL || 'https://controlledmotives-jpg.onrender.com';

// ── Auth token ─────────────────────────────────────────────────────────────

const getAuthHeaders = () => {
  const token = localStorage.getItem('access_token');
  return token
    ? { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' }
    : { 'Content-Type': 'application/json' };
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
      throw new Error('Session expired. Please log in again.');
    }
  }
  if (!res.ok) throw new Error(`API error ${res.status}`);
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
      throw new Error('Session expired. Please log in again.');
    }
  }
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
};

const del = async (path) => {
  const res = await fetch(`${BASE}${path}`, {
    method: 'DELETE',
    headers: getAuthHeaders(),
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.status === 204 ? null : res.json();
};

const uploadFile = async (path, formData, _retry = true) => {
  const token = localStorage.getItem('access_token');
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
      throw new Error('Session expired. Please log in again.');
    }
  }
  if (!res.ok) throw new Error(`Upload error ${res.status}`);
  return res.json();
};

// ── Auth ───────────────────────────────────────────────────────────────────

export const login = async (username, password) => {
  const res = await fetch(`${BASE}/api/token/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) throw new Error(`Login failed ${res.status}`);
  const data = await res.json();
  if (data.access) {
    localStorage.setItem('access_token', data.access);
    localStorage.setItem('refresh_token', data.refresh);
  }
  return data;
};

export const logout = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
};

export const refreshToken = doRefreshToken;

// ── API object ─────────────────────────────────────────────────────────────

export const api = {
  // Artworks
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
    if (!res.ok) throw new Error('Failed to save wallet');
    return res.json();
  },

  // Artists
  getArtists: ()   => get('/api/artists/'),
  getArtist:  (id) => get(`/api/artists/${id}/`),

  // Galleries
  getArtGalleries: (params = '') => get(`/api/art-galleries/${params}`),
  getArtGallery:   (id)          => get(`/api/art-galleries/${id}/`),
  uploadToGallery: (formData)    => uploadFile('/api/art-galleries/', formData),

  // Categories
  getCategories: () => get('/api/categories/', true),

  // Profile / Users
  getMyProfile:      ()         => get('/api/me/', true),
  getSuggestedUsers: ()         => get('/api/suggested-users/', true),
  toggleFollow:      (userId)   => post(`/api/follow/${userId}/`, {}),
  getUserProfile:    (username) => get(`/api/users/${username}/`, true),
  getUserArtworks:   (username) => get(`/api/users/${username}/artworks/`, true),

  // Pexels
  getPexelsVideos: (query, page = 1) =>
    get(`/api/pexels/videos/?query=${encodeURIComponent(query)}&per_page=10&page=${page}`),

  // Posts
  getPosts:     ()         => get('/api/posts/', true),
  createPost:   (formData) => uploadFile('/api/posts/', formData),
  getUserPosts: (username) => get(`/api/users/${username}/posts/`, true),
  deletePost:   (id)       => del(`/api/delete-post/${id}/`),

  // Subs
  subscribe:  (plan) => post('/api/subscribe/', { plan }),
  cancelPlan: ()     => post('/api/cancel-plan/', {}),
  getMyPlan:  ()     => get('/api/my-plan/', true),

  // Search
  search:      (query) => get(`/api/search/?q=${encodeURIComponent(query)}`),
    searchUsers: (query) => get(`/api/users/search/?q=${encodeURIComponent(query)}`, true),

  // Purchases
  getMoonPayUrl:   (data) => post('/api/moonpay-url/', data),
  confirmPurchase: (data) => post('/api/confirm-purchase/', data),

  // Notifications
  getNotifications:         ()   => get('/api/notifications/', true),
  getUnreadCount:           ()   => get('/api/notifications/unread-count/', true),
  markAllNotificationsRead: ()   => post('/api/notifications/mark-all-read/', {}),
  clearAllNotifications:    ()   => del('/api/notifications/delete-all/'),
  deleteNotification:       (id) => del(`/api/notifications/${id}/delete/`),
  markNotificationRead:     (id) => post(`/api/notifications/${id}/`, { read: true }),

  // Stories
  getStoryFeed:    ()         => get('/api/stories/feed/', true),
  uploadStory:     (formData) => uploadFile('/api/stories/', formData),
  markStoryViewed: (id)       => post(`/api/stories/${id}/view/`, {}),
  deleteStory:     (id)       => del(`/api/stories/${id}/delete/`),

  // Saved
  getSavedPosts:  ()   => get('/api/saved-artworks/', true),
  toggleSavePost: (id) => post(`/api/artworks/${id}/save/`, {}),

  // Wallet
  getTransactions: ({ limit } = {}) =>
  get('/api/wallet/history/?limit=' + (limit || 5), true),

  getWallet:        ()     => get('/api/wallet/', true),
  getOnChainBalance:()     => get('/api/wallet/balance/', true),

  getUrl: (url) => {
    // Strip BASE prefix if present so we can use the core get() helper
    const path = url.startsWith(BASE) ? url.slice(BASE.length) : url;
    return get(path, true);
  },

  // api.js
buyArtwork: ({ artwork_id, asset }) =>
  authFetch('/api/art/buy/', {
    method: 'POST',
    body: JSON.stringify({ artwork_id, asset }),
  }),


  sendInternal: (body) => post('/api/wallet/transfer/', body),
  estimateGas:  (body) => post('/api/wallet/gas/estimate/', body),
  sendOnChain:  (body) => post('/api/wallet/transfer/onchain/', body),

  getPayoutSetupIntent: ()       => post('/api/wallet/payout/setup-intent/', {}),
  attachPayoutCard:     (body)   => post('/api/wallet/payout/attach-card/', body),
  getPayoutCards:       ()       => get('/api/wallet/payout/cards/', true),
  deletePayoutCard:     (id)     => del(`/api/wallet/payout/cards/${id}/`),
  requestPayout:        (body)   => post('/api/wallet/payout/withdraw/', body),
    requestWithdrawalOtp: () => post('/api/wallet/otp/request/', {}),

    // Deposits
createDeposit:  (body) => post('/api/wallet/deposit/create/', body),
depositStatus:  (prepayId) => get(`/api/wallet/deposit/status/?prepay_id=${prepayId}`, true),


  // Auth
  login,
  logout,
  refreshToken,
};

export default api;