const BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';

// ── Auth token ─────────────────────────────────────────────────────────────

const getAuthHeaders = () => {
  const token = localStorage.getItem('access_token');
  return token
    ? { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' }
    : { 'Content-Type': 'application/json' };
};

// ── Idempotency keys ─────────────────────────────────────────────────────
// Generate ONE key per logical user action, before the first attempt, and
// reuse that SAME key if the action is retried (network error, timeout,
// user double-clicks). A NEW key on retry defeats the whole point — the
// backend would treat it as a brand-new request and double-charge/double-
// send. Call sites below generate the key inline since each is a single
// fire-and-forget call; if you add client-side retry logic later, generate
// the key before the retry loop starts, not inside it.
const newIdempotencyKey = () =>
  (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);

// ── Error surfacing ────────────────────────────────────────────────────────
// Previously every non-ok response threw a bare `API error <status>` and the
// body was discarded. That's fine for background reads, but useless for
// forms — "API error 400" tells the user nothing when the real answer is
// "current password is incorrect" or "that username is taken".
//
// This reads the body once and pulls out, in order of preference:
//   • DRF's `detail` (APIException, PermissionDenied, NotFound, ...)
//   • a custom `error` key (used by register, some wallet views)
//   • serializer field errors — {"username": ["Already taken."]} — flattened
//
// The fallback is the exact old string, and `err.status` is attached, so
// existing call sites that sniff `err.message.includes('401')` or branch on
// the status code behave the same as before.

const throwApiError = async (res, prefix = 'API error') => {
  let data = null;
  try {
    const text = await res.text();
    data = text ? JSON.parse(text) : null;
  } catch {
    // Non-JSON body (HTML error page, empty 500) — fall through to default.
  }

  let msg = null;
  if (data && typeof data === 'object') {
    msg = data.detail || data.error || null;
    if (!msg) {
      const fieldErrors = Object.values(data)
        .flat()
        .filter(v => typeof v === 'string');
      if (fieldErrors.length) msg = fieldErrors.join(' ');
    }
  } else if (typeof data === 'string' && data.trim()) {
    msg = data;
  }

  const err = new Error(msg || `${prefix} ${res.status}`);
  err.status = res.status;
  err.data   = data;
  throw err;
};

// ── Session expiry ────────────────────────────────────────────────────────
// Called whenever a token refresh fails (refresh token missing/expired/
// invalid). Always clears stale auth state.
//
// redirectOnExpiry controls what happens next:
//   true  → user just clicked something that needs auth (buy, delete,
//           follow, upload, ...). Redirect to /login so they can sign
//           back in and pick up where they left off.
//   false → this was a background/read call that ran automatically
//           (feed, profile, notifications, ...). Don't yank a browsing
//           guest to the login page — just throw so the caller can
//           fail quietly / show a logged-out state.
//
// The redirect path is also guarded so simultaneous 401s (e.g. a
// Promise.all of several authed calls) only navigate once.

const redirectingToLogin = { current: false };

const handleSessionExpired = (redirectOnExpiry = true) => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user_type');
  localStorage.removeItem('is_staff');

  if (!redirectOnExpiry) {
    throw new Error('Session expired. Please log in again.');
  }

  if (!redirectingToLogin.current) {
    redirectingToLogin.current = true;
    const returnTo = encodeURIComponent(
      window.location.pathname + window.location.search
    );
    window.location.href = `/login?redirect=${returnTo}`;
  }

  // Never-resolving promise: callers awaiting api.xxx() won't run their
  // .then()/catch()/render logic after we've already navigated away.
  return new Promise(() => {});
};

// ── Token refresh ──────────────────────────────────────────────────────────

let refreshPromise = null;

const doRefreshToken = async () => {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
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
  })();

  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
};

// ── Core fetchers ──────────────────────────────────────────────────────────
// Each takes a trailing `redirectOnExpiry` flag (default true, so nothing
// breaks if a call site doesn't pass it) — see handleSessionExpired above.

const get = async (path, auth = false, _retry = true, redirectOnExpiry = true) => {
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
      return get(path, auth, false, redirectOnExpiry);
    } catch {
      return handleSessionExpired(redirectOnExpiry);
    }
  }
  if (!res.ok) return throwApiError(res);
  return res.json();
};

// POST — now takes an optional trailing `idempotencyKey`. When present, it
// is sent as the `Idempotency-Key` header, and the SAME key is reused on
// the 401-refresh-retry recursive call below (that retry is still the same
// logical attempt, not a new one, so it must carry the same key).
const post = async (path, body, auth = true, _retry = true, redirectOnExpiry = true, idempotencyKey = null) => {
  const headers = getAuthHeaders();
  if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey;

  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
    });
  } catch (networkErr) {
    throw new Error(`Network error: ${networkErr.message}`);
  }

  if (res.status === 401 && auth && _retry) {
    try {
      await doRefreshToken();
      return post(path, body, auth, false, redirectOnExpiry, idempotencyKey);
    } catch {
      return handleSessionExpired(redirectOnExpiry);
    }
  }
  if (!res.ok) return throwApiError(res);
  return res.status === 204 ? null : res.json();
};

// PATCH — partial update. Mirrors post()'s auth/refresh/retry behavior.
// Used for things like updatePost, which hits DRF's partial_update via
// PATCH /api/posts/<id>/ (PostViewSet already enforces ownership there),
// and for the settings page's per-field saves.
const patch = async (path, body, _retry = true, redirectOnExpiry = true) => {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: 'PATCH',
      headers: getAuthHeaders(),
      body: JSON.stringify(body),
    });
  } catch (networkErr) {
    throw new Error(`Network error: ${networkErr.message}`);
  }

  if (res.status === 401 && _retry) {
    try {
      await doRefreshToken();
      return patch(path, body, false, redirectOnExpiry);
    } catch {
      return handleSessionExpired(redirectOnExpiry);
    }
  }
  if (!res.ok) return throwApiError(res);
  return res.status === 204 ? null : res.json();
};

const del = async (path, _retry = true, redirectOnExpiry = true) => {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: 'DELETE',
      headers: getAuthHeaders(),
    });
  } catch (networkErr) {
    throw new Error(`Network error: ${networkErr.message}`);
  }

  if (res.status === 401 && _retry) {
    try {
      await doRefreshToken();
      return del(path, false, redirectOnExpiry);
    } catch {
      return handleSessionExpired(redirectOnExpiry);
    }
  }
  if (!res.ok) return throwApiError(res);
  return res.status === 204 ? null : res.json();
};

const uploadFile = async (path, formData, _retry = true, redirectOnExpiry = true) => {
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
      return uploadFile(path, formData, false, redirectOnExpiry);
    } catch {
      return handleSessionExpired(redirectOnExpiry);
    }
  }
  if (!res.ok) return throwApiError(res, 'Upload error');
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
export const isStaffUser = () => localStorage.getItem('is_staff') === 'true';

// Fetches /api/me/ and syncs user_type/username/is_staff into localStorage.
// Call this after ANY flow that obtains an access_token — password login,
// OAuth redirect, Google One Tap, etc. Previously this logic only lived
// inside login(), so any other sign-in path (like One Tap) that stored
// its own tokens without calling login() never got user_type/is_staff
// written to localStorage at all.
export const syncUserFromMe = async (accessToken) => {
  const token = accessToken || localStorage.getItem('access_token');
  if (!token) return null;

  try {
    const me = await fetch(`${BASE}/api/me/`, {
      headers: { Authorization: `Bearer ${token}` },
    }).then((r) => r.json());

    const u = me.user ?? me;

    if (u.user_type) localStorage.setItem('user_type', u.user_type);
    if (u.username)  localStorage.setItem('username', u.username);
    localStorage.setItem('is_staff', u.is_staff ? 'true' : 'false');

    return u;
  } catch {
    return null;
  }
};

export const login = async (username, password) => {
  const res = await fetch(`${BASE}/api/token/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      username,
      password,
    }),
  });

  const data = await res.json();
  if (!res.ok) {
    console.log("Status:", res.status);
    console.log("Response:", data);
    if (res.status === 401) {
      throw new Error("Incorrect email or password.");
    }

    if (res.status === 429) {
      throw new Error("Too many login attempts. Please try again in a few minutes.");
    }

    throw new Error(
      data.detail ||
      data.error ||
      "Unable to sign in."
    );
  }

  storeAuthResponse(data);

  // A fresh login means any prior "redirecting to login" state is stale —
  // clear the guard so a future session expiry can redirect again.
  redirectingToLogin.current = false;

  await syncUserFromMe(data.access);

  return data;
};



export const logout = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user_type');
  localStorage.removeItem('username');
  localStorage.removeItem('is_staff');
};

export const refreshToken = doRefreshToken;

// ── API object ─────────────────────────────────────────────────────────────
//
// Calls are split into two buckets:
//
//  • BACKGROUND / READ calls (redirectOnExpiry: false) — these run
//    automatically on page load / mount (feed, profile, notifications,
//    wallet balance, etc). A guest or a user with a stale token should
//    just see an empty/guest state, not get bounced to /login.
//
//  • ACTION calls (redirectOnExpiry: true, the default) — these only run
//    when the user clicks something that requires being logged in (buy,
//    delete, follow, upload, subscribe, withdraw, ...). If their session
//    is gone at that point, sending them to /login is the right call.
//
//  • MONEY-MOVING calls (sendInternal, buyArtwork, requestPayoutRazorpayX)
//    additionally carry a fresh Idempotency-Key per call, matching the
//    @idempotent-wrapped endpoints on the backend (wallet_transfer,
//    buy_artwork, razorpayx_withdraw). This key is generated inline here,
//    which is a safe floor against a single click producing two network
//    attempts — but it is NOT reused across a user-initiated manual retry
//    (e.g. a "try again" button after a shown error), since each call to
//    these functions mints a new key. If you add an explicit retry button
//    anywhere that calls one of these three again for the same attempt,
//    generate the key in that component and pass it through instead of
//    relying on the inline default.

export const api = {
  // ── Auth ──────────────────────────────────────────────────────────────

  login,
  logout,
  refreshToken,
  syncUserFromMe,

  register: async (body) => {
    const res = await fetch(`${BASE}/auth/register`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `Registration failed ${res.status}`);
    }
    const data = await res.json();
    storeAuthResponse(data);
    return data;
  },

  handleOAuthCallback: async (params) => {
    const data = {
      access:    params.get('access'),
      refresh:   params.get('refresh'),
      user_type: params.get('user_type'),
    };
    storeAuthResponse(data);
    if (data.access) await syncUserFromMe(data.access);
    return data;
  },

  // ── Artworks ───────────────────────────────────────────────────────────
  // reads

  getArtworks:   (params = '') => get(`/api/artworks/${params}`),
  getArtwork:     (id)          => get(`/api/artworks/${id}/`, true, true, false),   // ← added auth:true so notAuthorized logic in EditPost can resolve `artist`
  // actions
  uploadArtwork:  (formData)    => uploadFile('/api/artworks/', formData),
  updateArtwork:  (id, body)    => patch(`/api/artworks/${id}/`, body),
  deleteArtwork:  (id)          => del(`/api/artworks/${id}/`),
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
    if (res.status === 401) return handleSessionExpired(true); // explicit action
    if (!res.ok) throw new Error('Failed to save wallet');
    return res.json();
  },

  // ── Artists ────────────────────────────────────────────────────────────
  // reads
  getArtists:      ()     => get('/api/artists/'),
  getArtist:       (id)   => get(`/api/artists/${id}/`),
  // action
  // CHANGED — /auth/complete-profile was removed from the backend
  // entirely (it referenced user.bio/twitter_handle/instagram_handle,
  // none of which exist on CustomUser). Replaced by set_account_type,
  // which does exactly one thing: set user_type (+ sync is_collector).
  // Renamed to match; completeProfile kept as a deprecated alias in
  // case anything else still calls it by the old name.
  setAccountType:  (body) => post('/api/set-account-type/', body),
  completeProfile: (body) => post('/api/set-account-type/', body), // deprecated alias — prefer setAccountType

  // ── Art Galleries (ArtGallery model, not user galleries) ───────────────
  // reads
  getArtGalleries: (params = '') => get(`/api/art-galleries/${params}`),
  getArtGallery:   (id)          => get(`/api/art-galleries/${id}/`),
  // action
  uploadToGallery: (formData)    => uploadFile('/api/art-galleries/', formData),

  // ── Categories ─────────────────────────────────────────────────────────
  // read
  getCategories: () => get('/api/categories/', true, true, false),

  // ── Profile / Users ────────────────────────────────────────────────────
  // reads
  getMyProfile:      ()         => get('/api/me/', true, true, false),
  getSuggestedUsers: ()         => get('/api/suggested-users/', true, true, false),
  getUserProfile:    (username) => get(`/api/users/${username}/`, true, true, false),
  getUserArtworks:   (username) => get(`/api/users/${username}/artworks/`, true, true, false),
  // action
  toggleFollow:      (userId)   => post(`/api/follow/${userId}/`, {}),

  // ── Settings ───────────────────────────────────────────────────────────
  // The site-wide /settings page. getSettings is a background read on mount
  // (redirectOnExpiry: false — RequireAuth already gates the route, so a
  // stale token should surface an error banner, not a mid-render redirect).
  // Everything else is a deliberate click and keeps the default redirect.
  //
  // read
  getSettings:        ()      => get('/api/settings/', true, true, false),
  // actions
  updateSettings:     (body)  => patch('/api/settings/', body),
  changePassword:     (body)  => post('/api/auth/change-password/', body),
  revokeAllSessions:  ()      => post('/api/auth/sessions/revoke-all/', {}),
  deactivateAccount:  ()      => post('/api/settings/deactivate/', {}),
  deleteAccount:      ()      => del('/api/settings/delete-account/'),

  // ── Pexels ─────────────────────────────────────────────────────────────
  getPexelsVideos: (query, page = 1) =>
    get(`/api/pexels/videos/?query=${encodeURIComponent(query)}&per_page=10&page=${page}`),

  // ── Posts ──────────────────────────────────────────────────────────────
  // reads
  getPosts:     ()         => get('/api/posts/', true, true, false),
  getUserPosts: (username) => get(`/api/users/${username}/posts/`, true, true, false),
  getPost:      (id)       => get(`/api/posts/${id}/`, true, true, false),
  // actions
  createPost:   (formData) => uploadFile('/api/posts/', formData),
  deletePost:   (id)       => del(`/api/delete-post/${id}/`),
  updatePost:   (id, body) => patch(`/api/posts/${id}/`, body),

  // ── Subscriptions ──────────────────────────────────────────────────────
  // read
  getMyPlan:  ()     => get('/api/my-plan/', true, true, false),
  // actions
  subscribe:  (plan) => post('/api/subscribe/', { plan }),
  cancelPlan: ()     => post('/api/cancel-plan/', {}),

  // ── Search ─────────────────────────────────────────────────────────────
  search:      (query) => get(`/api/search/?q=${encodeURIComponent(query)}`),
  searchUsers: (query) => get(`/api/users/search/?q=${encodeURIComponent(query)}`, true, true, false),

  // ── Purchases ──────────────────────────────────────────────────────────
  // actions — buying is exactly the kind of click that should prompt login
  createRazorpayOrder:   (data) => post('/api/razorpay/order/', data),
  verifyRazorpayPayment: (data) => post('/api/razorpay/verify/', data),
  // ← carries Idempotency-Key — backend's buy_artwork is @idempotent-wrapped
  buyArtwork: ({ artwork_id, asset }) =>
    post('/api/art/buy/', { artwork_id, asset }, true, true, true, newIdempotencyKey()),

  // ── Notifications ──────────────────────────────────────────────────────
  // reads — bell icon / feed, runs on load, should stay silent
  getNotifications: () => get('/api/notifications/', true, true, false),
  getUnreadCount:   () => get('/api/notifications/unread-count/', true, true, false),
  // actions
  markAllNotificationsRead: ()   => post('/api/notifications/mark-all-read/', {}),
  clearAllNotifications:    ()   => del('/api/notifications/delete-all/'),
  deleteNotification:       (id) => del(`/api/notifications/${id}/delete/`),
  markNotificationRead:     (id) => post(`/api/notifications/${id}/`, { read: true }),

  // ── Stories ────────────────────────────────────────────────────────────
  // reads
  getStoryFeed:    ()         => get('/api/stories/feed/', true, true, false),
   // ── Stories music picker preferences ────────────────────────────────────
  // read — background call inside MusicPicker, should fail quietly
  getMusicPreference:    ()      => get('/api/settings/music-preference/', true, true, false),
  // action — fire on confirm, but treated as best-effort: a failed save
  // shouldn't block the story from being created, so the caller in
  // StoriesUpload.jsx doesn't await/surface this one either.
  recordMusicSelection:  (body)  => post('/api/settings/music-preference/record/', body, true, true, false),
  // Owner-only — hit when the user taps the views pill on their own
  // story. Treated like the other own-data reads above (getWallet,
  // getNotifications, etc): redirectOnExpiry: false, so a stale/expired
  // session just fails the fetch inside the viewers modal (shows its
  // error state) instead of yanking the user out of the story viewer
  // to /login over what's ultimately a read, not a write.
  getStoryViewers: (id)       => get(`/api/stories/${id}/viewers/`, true, true, false),
  // actions
  uploadStory:     (formData) => uploadFile('/api/stories/', formData),
  markStoryViewed: (id)       => post(`/api/stories/${id}/view/`, {}),
  deleteStory:     (id)       => del(`/api/stories/${id}/delete/`),

  // ── Gallery personalisation ────────────────────────────────────────────
  // All three are background calls (redirectOnExpiry: false) — an expired
  // session must never pull someone out of browsing the gallery.
  //
  // "For you" ranking, computed server-side from saves + activity. Public:
  // logged-out visitors get a popularity-ranked feed from the same URL.
  getCatalogueForYou: (params) =>
    get(`/api/catalogue/for-you/?${new URLSearchParams(params)}`, true, true, false),
  // Batched activity events (see src/lib/galleryEvents.js).
  sendCatalogueEvents: (events) =>
    post('/api/catalogue/events/', { events }, true, true, false),
  // Clears recorded activity (views / dwell / searches / category taps).
  // Saves are untouched — un-save an artwork to remove its influence.
  resetCatalogueActivity: () => del('/api/catalogue/events/', true, false),

  // ── Saved ──────────────────────────────────────────────────────────────
  // read
  getSavedPosts:  ()   => get('/api/saved-artworks/', true, true, false),
  // action
  toggleSavePost: (id) => post(`/api/artworks/${id}/save/`, {}),

  // ── Wallet ─────────────────────────────────────────────────────────────
  // reads
  getTransactions:      ({ limit } = {}) => get('/api/wallet/history/?limit=' + (limit || 5), true, true, false),
  getWallet:            ()               => get('/api/wallet/', true, true, false),
  getOnChainBalance:    ()               => get('/api/wallet/balance/', true, true, false),
  // actions — moving money should always be gated behind a real session
  // ← carries Idempotency-Key — backend's wallet_transfer is @idempotent-wrapped
  sendInternal:         (body)           =>
    post('/api/wallet/transfer/', body, true, true, true, newIdempotencyKey()),
  estimateGas:          (body)           => post('/api/wallet/gas/estimate/', body),
  sendOnChain:          (body)           => post('/api/wallet/transfer/onchain/', body),

  // ── Payout — bank/UPI (RazorpayX) ───────────────────────────────────────
  // NOTE: Stripe Connect card payouts (getPayoutCards, getPayoutSetupIntent,
  // attachPayoutCard, deletePayoutCard, requestPayout) have been removed.
  // Stripe Connect cannot onboard Indian (IN) connected accounts from this
  // platform's country (AE) — see wallet/payout_views.py's
  // payout_setup_intent for the backend-side explanation. RazorpayX
  // bank/UPI payout is now the only cash-out rail.
  //
  // read
  getPayoutBankAccounts:   ()            => get('/api/wallet/payout/bank-accounts/', true, true, false),
  // actions
  addPayoutBankAccount:    (body)        => post('/api/wallet/payout/bank-accounts/add/', body),
  deletePayoutBankAccount: (id)          => del(`/api/wallet/payout/bank-accounts/${id}/`),
  // ← carries Idempotency-Key — backend's razorpayx_withdraw is @idempotent-wrapped
  requestPayoutRazorpayX:  (body)        =>
    post('/api/wallet/payout/razorpayx/withdraw/', body, true, true, true, newIdempotencyKey()),

  requestWithdrawalOtp: ()               => post('/api/wallet/otp/request/', {}),
  createDeposit:        (body)           => post('/api/wallet/deposit/create/', body),
  depositStatus:        (prepayId)       => get(`/api/wallet/deposit/status/?prepay_id=${prepayId}`, true, true, false),

  // ── Treasury (Binance) ───────────────────────────────────────────────
  // Staff-only. Mirrors wallet/binance_treasury_views.py exactly — path
  // names match the @api_view functions 1:1. Every action call here
  // triggers a real Binance API call server-side.
  //
  // Flow: Paynow settlement -> staff executes a P2P trade by hand on
  // Binance's own P2P UI -> recordBinanceP2PBuy logs it (credits
  // PlatformTreasury('USDT') immediately, since it's a completed trade
  // being recorded, not a pending one) -> withdrawBinanceUsdt sends USDT
  // on-chain to the Indian exchange/liquidity partner -> once the partner
  // confirms they've credited INR to the RazorpayX account,
  // confirmBinancePartnerInr logs that, which is what unlocks
  // requestPayoutRazorpayX() payouts against it.
  //
  // There is no Binance Convert call anywhere in this flow — the buy leg
  // is manual P2P (the source funds are a Zimbabwe bank balance, never a
  // Binance balance), so no quote/expiry/countdown step applies. Only
  // withdrawBinanceUsdt and checkTreasuryStatus are real Binance API calls.
  //
  // read
  getTreasuryDashboard: () => get('/api/wallet/treasury/dashboard/', true, true, false),
  // actions
  recordBinanceP2PBuy:      (body) => post('/api/wallet/treasury/binance/p2p-buy/', body),
  confirmBinancePartnerInr: (conversionId, amount) =>
    post(`/api/wallet/treasury/binance/confirm-partner/${conversionId}/`, { amount }),
  withdrawBinanceUsdt:       (body) => post('/api/wallet/treasury/binance/withdraw/', body),
  // binance_check_status is a POST with no body — backend reads conversion_id from the URL
  checkTreasuryStatus:       (conversionId) => post(`/api/wallet/treasury/binance/status/${conversionId}/`, {}),

  getUrl: (url) => {
    const path = url.startsWith(BASE) ? url.slice(BASE.length) : url;
    return get(path, true, true, false); // generic passthrough — treat as read
  },

  getCurrencyDetect: () => get('/api/currency/detect/', false, true, false),


  // ── Provenance / trust layer ───────────────────────────────────────────
  // reads — public (AllowAny on the backend), so no auth header needed and
  // nothing here should ever bounce a guest to /login
  getPostProvenanceStatus: (postId) => get(`/api/posts/${postId}/provenance/status/`),
  getArtworkProvenance:        (artworkId) => get(`/api/artworks/${artworkId}/provenance/`),
  getArtworkProvenanceHistory: (artworkId) => get(`/api/artworks/${artworkId}/provenance/history/`),
  getArtworkProvenanceStatus:  (artworkId) => get(`/api/artworks/${artworkId}/provenance/status/`),
  getArtworkProvenanceQuality: (artworkId) => get(`/api/artworks/${artworkId}/provenance/quality/`),
  // actions — require auth (owner/staff only on the backend)
  declareArtworkCreation: (artworkId, payload) =>
    post(`/api/artworks/${artworkId}/declare-creation/`, payload),
  reprocessQuality: (artworkId) =>
    post(`/api/artworks/${artworkId}/reprocess-quality/`, {}),

  // ── Gallery roster & invites ───────────────────────────────────────────

  // Public: get accepted artists on a gallery's roster (read)
  // galleryId = the gallery's CustomUser.id (from user.id in profile response)
  getGalleryArtists: (galleryId) =>
    get(`/api/gallery-artists/${galleryId}/`, false),

  // Artist: see pending invitations (read)
  getGalleryInvitesPending: () =>
    get('/api/gallery-invites/pending/', true, true, false),

  // actions
  // Gallery owner: invite an artist by username
  sendGalleryInvite: (username) =>
    post('/api/gallery-invites/', { username }),

  // Artist: accept an invite
  acceptGalleryInvite: (inviteId) =>
    post(`/api/gallery-invites/${inviteId}/accept/`, {}),

  // Artist: decline an invite
  declineGalleryInvite: (inviteId) =>
    post(`/api/gallery-invites/${inviteId}/decline/`, {}),

  // ── Password Reset ───────────────────────────────────────────────
  forgotPassword: (email) =>
    post("/api/auth/forgot-password/", {
      email,
    }, false),

  resetPassword: (uid, token, password) =>
    post("/api/auth/reset-password/", {
      uid,
      token,
      password,
    }, false),
};

export default api;