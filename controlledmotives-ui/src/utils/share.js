// src/utils/share.js
//
// Controlled Motives — sharing toolkit.
//
//   • buildShareUrl()      deep links + referral/UTM params
//   • captureReferral()    call ONCE at app start (see main.jsx note) — stores
//                          first-touch attribution and logs the landing visit
//   • getReferral()        read stored attribution (attach to signup/checkout)
//   • copyToClipboard()    Clipboard API with execCommand fallback
//   • nativeShare()        Web Share API wrapper (cancel-safe)
//   • generateStoryImage() 1080×1920 branded story card (canvas)
//   • shareStoryImage()    share sheet → download (+ app launch on Android)
//   • trackShare()         fire-and-forget analytics, never throws
//
// Nothing in here throws into the UI for expected failures (blocked storage,
// no clipboard permission, tainted canvas, offline tracking, user cancel).

// ─────────────────────────────────────────────────────────────────────────────
// Config
// ─────────────────────────────────────────────────────────────────────────────

const config = {
  brandName: 'CONTROLLED MOTIVES',
  // '' → window.location.origin. Set to 'https://controlledmotives.com' if you
  // want links to always point at production (e.g. when sharing from staging).
  siteOrigin: '',
  // '' → same origin. Set to your API origin if the API lives elsewhere.
  apiBase: '',
  trackPath: '/api/share/track/',
  visitPath: '/api/share/visit/',
  attributionDays: 30,
  // Deep-link routes. ADJUST to match your React Router paths.
  routes: {
    artwork: ({ id }) => (id != null && id !== '' ? `/artwork/${encodeURIComponent(id)}` : null),
    post: ({ id }) => (id != null && id !== '' ? `/post/${encodeURIComponent(id)}` : null),
    profile: ({ username }) => (username ? `/profile/${encodeURIComponent(username)}` : null),
  },
};

export function configureShare(partial = {}) {
  const { routes, ...rest } = partial;
  Object.assign(config, rest);
  if (routes) config.routes = { ...config.routes, ...routes };
}

export const getShareConfig = () => config;

export const CHANNELS = [
  'link',
  'copy',
  'native',
  'instagram_story',
  'whatsapp_status',
  'download',
];

const SHARE_KINDS = ['artwork', 'post', 'profile'];
const REF_RE = /^[A-Za-z0-9_.@+-]{1,150}$/;

// ─────────────────────────────────────────────────────────────────────────────
// Safe storage (Safari private mode / blocked cookies throw on access)
// ─────────────────────────────────────────────────────────────────────────────

const store = (kind) => ({
  get(key) {
    try {
      return window[kind].getItem(key);
    } catch {
      return null;
    }
  },
  set(key, value) {
    try {
      window[kind].setItem(key, value);
      return true;
    } catch {
      return false;
    }
  },
  remove(key) {
    try {
      window[kind].removeItem(key);
    } catch {
      /* ignore */
    }
  },
});

const local = store('localStorage');
const session = store('sessionStorage');

const REF_KEY = 'cm_ref';
const VID_KEY = 'cm_vid';

// ─────────────────────────────────────────────────────────────────────────────
// Identity helpers
// ─────────────────────────────────────────────────────────────────────────────

/** Logged-in username (same source CollectorCard uses for ownership). */
export function getSharerUsername() {
  const u = local.get('username');
  return u && REF_RE.test(u) ? u : null;
}

export function getVisitorId() {
  let id = local.get(VID_KEY);
  if (id) return id;
  try {
    id = window.crypto?.randomUUID?.();
  } catch {
    id = null;
  }
  if (!id) id = `v${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
  local.set(VID_KEY, id);
  return id;
}

export function getPlatform() {
  if (typeof navigator === 'undefined') {
    return { isIOS: false, isAndroid: false, isMobile: false };
  }
  const ua = navigator.userAgent || '';
  const isIOS =
    /iPad|iPhone|iPod/.test(ua) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const isAndroid = /Android/i.test(ua);
  return { isIOS, isAndroid, isMobile: isIOS || isAndroid || /Mobi/i.test(ua) };
}

// ─────────────────────────────────────────────────────────────────────────────
// URLs
// ─────────────────────────────────────────────────────────────────────────────

function resolveOrigin() {
  const o = config.siteOrigin || (typeof window !== 'undefined' ? window.location.origin : '');
  return String(o).replace(/\/+$/, '');
}

function resolvePath({ kind, id, username }) {
  if (!SHARE_KINDS.includes(kind)) throw new Error(`Unsupported share kind: ${kind}`);
  const builder = config.routes[kind];
  const path = builder ? builder({ id, username }) : null;
  if (!path) throw new Error(`Cannot build a ${kind} link without ${kind === 'profile' ? 'a username' : 'an id'}`);
  return path;
}

/**
 * Deep link with referral + UTM params.
 *   ?ref=<sharer>&utm_source=<channel>&utm_medium=share&utm_campaign=cm_<kind>
 * `ref` is only added when the sharer is logged in (or passed explicitly).
 */
export function buildShareUrl({ kind, id, username, channel = 'link', ref } = {}) {
  const path = resolvePath({ kind, id, username });
  const url = new URL(path, `${resolveOrigin()}/`);
  const sharer = ref !== undefined ? ref : getSharerUsername();
  if (sharer && REF_RE.test(sharer)) url.searchParams.set('ref', sharer);
  url.searchParams.set('utm_source', channel);
  url.searchParams.set('utm_medium', 'share');
  url.searchParams.set('utm_campaign', `cm_${kind}`);
  return url.toString();
}

/** Clean, param-free URL for display on the story image. */
export function buildDisplayUrl({ kind, id, username }) {
  const url = new URL(resolvePath({ kind, id, username }), `${resolveOrigin()}/`);
  return `${url.host}${url.pathname}`.replace(/\/$/, '');
}

export function buildShareText({ kind, title, artistName }) {
  if (kind === 'profile') {
    return `${artistName || title || 'An artist'} on Controlled Motives`;
  }
  const name = title || 'Untitled';
  return artistName && artistName !== 'Unknown Artist'
    ? `“${name}” by ${artistName} — on Controlled Motives`
    : `“${name}” — on Controlled Motives`;
}

export function slugify(str) {
  return (
    String(str || '')
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 48) || 'share'
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Referral capture (landing side)
// ─────────────────────────────────────────────────────────────────────────────

/** Stored first-touch attribution, or null (also null once expired). */
export function getReferral() {
  const raw = local.get(REF_KEY);
  if (!raw) return null;
  try {
    const data = JSON.parse(raw);
    const maxAge = config.attributionDays * 86400000;
    if (!data?.ref || !data.ts || Date.now() - data.ts > maxAge) {
      local.remove(REF_KEY);
      return null;
    }
    return data;
  } catch {
    local.remove(REF_KEY);
    return null;
  }
}

const clean = (v, max = 64) => (v ? String(v).replace(/[^\w.-]/g, '').slice(0, max) : '');

/**
 * Call once on app boot. First-touch wins (a later link never overwrites an
 * active attribution), self-referrals are ignored, and the visit is logged at
 * most once per session per path.
 */
export function captureReferral({ search, pathname } = {}) {
  if (typeof window === 'undefined') return null;
  const params = new URLSearchParams(search ?? window.location.search);
  const path = pathname ?? window.location.pathname;
  const ref = params.get('ref');
  const validRef = ref && REF_RE.test(ref) ? ref : null;
  const isShareLink = params.get('utm_medium') === 'share';

  if (!validRef && !isShareLink) return getReferral();

  const me = getSharerUsername();
  if (validRef && me && validRef.toLowerCase() === me.toLowerCase()) return getReferral();

  let attribution = getReferral();
  if (!attribution && validRef) {
    attribution = {
      ref: validRef,
      source: clean(params.get('utm_source')),
      campaign: clean(params.get('utm_campaign')),
      path,
      ts: Date.now(),
    };
    local.set(REF_KEY, JSON.stringify(attribution));
  }

  const dedupeKey = `cm_visit:${path}:${validRef || ''}`;
  if (!session.get(dedupeKey)) {
    session.set(dedupeKey, '1');
    postJson(config.visitPath, {
      ref: validRef || '',
      channel: clean(params.get('utm_source')),
      campaign: clean(params.get('utm_campaign')),
      path: path.slice(0, 255),
      visitor_id: getVisitorId(),
    });
  }
  return attribution;
}

// ─────────────────────────────────────────────────────────────────────────────
// Tracking (never throws, never blocks UX)
// ─────────────────────────────────────────────────────────────────────────────

function postJson(path, body) {
  try {
    if (typeof fetch !== 'function') return;
    const url = `${String(config.apiBase || '').replace(/\/+$/, '')}${path}`;
    const p = fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      keepalive: true,
    });
    if (p && typeof p.catch === 'function') p.catch(() => {});
  } catch {
    /* analytics must never break sharing */
  }
}

export function trackShare({ kind, id, username, channel }) {
  postJson(config.trackPath, {
    kind,
    object_id: String(kind === 'profile' ? username ?? '' : id ?? ''),
    channel,
    ref: getSharerUsername() || '',
    visitor_id: getVisitorId(),
  });
}

// ─────────────────────────────────────────────────────────────────────────────
// Clipboard
// ─────────────────────────────────────────────────────────────────────────────

export async function copyToClipboard(text) {
  try {
    if (navigator.clipboard?.writeText && window.isSecureContext !== false) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through to legacy path */
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0;pointer-events:none;';
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    ta.setSelectionRange(0, text.length);
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return !!ok;
  } catch {
    return false;
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Native share
// ─────────────────────────────────────────────────────────────────────────────

export const canNativeShare = () =>
  typeof navigator !== 'undefined' && typeof navigator.share === 'function';

export function canShareFiles(file) {
  try {
    return !!(file && navigator.canShare && navigator.canShare({ files: [file] }));
  } catch {
    return false;
  }
}

/** → 'shared' | 'cancelled' | 'unsupported' | 'failed' */
export async function nativeShare({ title, text, url, files } = {}) {
  if (!canNativeShare()) return 'unsupported';
  const data = { title };
  if (text) data.text = text;
  if (url) data.url = url;
  if (files?.length && canShareFiles(files[0])) data.files = files;
  try {
    await navigator.share(data);
    return 'shared';
  } catch (err) {
    if (err?.name === 'AbortError') return 'cancelled';
    return 'failed'; // NotAllowedError (lost user gesture), DataError, etc.
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Files / download
// ─────────────────────────────────────────────────────────────────────────────

export function blobToFile(blob, filename) {
  try {
    return new File([blob], filename, { type: blob.type || 'image/png' });
  } catch {
    return null; // very old browsers without File constructor
  }
}

export function downloadBlob(blob, filename) {
  try {
    const href = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = href;
    a.download = filename;
    a.rel = 'noopener';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(href), 30000);
    return true;
  } catch {
    return false;
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// App launch helpers (Android only — see notes in shareStoryImage)
// ─────────────────────────────────────────────────────────────────────────────

export function buildAppLaunchUrl(target, platform) {
  if (target === 'instagram') {
    return platform.isAndroid
      ? 'intent://story-camera#Intent;package=com.instagram.android;scheme=instagram;' +
          'S.browser_fallback_url=https%3A%2F%2Fwww.instagram.com%2F;end'
      : 'instagram://story-camera';
  }
  return platform.isAndroid
    ? 'intent://send#Intent;package=com.whatsapp;scheme=whatsapp;' +
        'S.browser_fallback_url=https%3A%2F%2Fwww.whatsapp.com%2F;end'
    : 'whatsapp://send';
}

export function buildWhatsAppLink(text) {
  return `https://wa.me/?text=${encodeURIComponent(text)}`;
}

/**
 * Share the story image to Instagram Stories / WhatsApp Status.
 *
 * Neither app exposes a web API that posts straight to Stories/Status, so the
 * strongest real option is the OS share sheet with the image attached (the
 * user picks "Stories" / "My Status" there). When the browser can't share
 * files we save the image and, on Android, launch the app.
 *
 * → { status: 'shared'|'cancelled'|'saved'|'saved-opened'|'link-opened', message }
 */
export async function shareStoryImage({ target, blob, filename, text, url, title }) {
  const platform = getPlatform();
  const file = blobToFile(blob, filename);
  const caption = `${text}\n${url}`;

  if (file && canShareFiles(file)) {
    const res = await nativeShare({ title, text: caption, files: [file] });
    if (res === 'shared') return { status: 'shared', message: 'Shared.' };
    if (res === 'cancelled') return { status: 'cancelled', message: '' };
    // 'failed' → fall through to the download path
  }

  const saved = downloadBlob(blob, filename);
  const appName = target === 'instagram' ? 'Instagram' : 'WhatsApp';
  const where = target === 'instagram' ? 'Story' : 'Status';

  if (!saved) {
    return { status: 'failed', message: 'Couldn’t save the image. Try the “Save story image” option.' };
  }

  if (platform.isAndroid) {
    setTimeout(() => {
      try {
        window.location.href = buildAppLaunchUrl(target, platform);
      } catch {
        /* ignore */
      }
    }, 700);
    return {
      status: 'saved-opened',
      message: `Image saved. Opening ${appName} — add it to your ${where} from your gallery.`,
    };
  }

  if (target === 'whatsapp' && !platform.isMobile) {
    try {
      window.open(buildWhatsAppLink(caption), '_blank', 'noopener');
    } catch {
      /* ignore */
    }
    return {
      status: 'link-opened',
      message: 'Image saved. WhatsApp Status needs the phone app — the link opened in WhatsApp Web.',
    };
  }

  return {
    status: 'saved',
    message: `Image saved. Open ${appName} and add it to your ${where}.`,
  };
}

// ─────────────────────────────────────────────────────────────────────────────
// Story image (1080 × 1920)
// ─────────────────────────────────────────────────────────────────────────────

export const STORY_W = 1080;
export const STORY_H = 1920;

const SANS = '"Helvetica Neue", Helvetica, Arial, sans-serif';
const GOLD = '#b8975a';
const INK = '#f4f1ea';

/** Word-wrap to at most `maxLines`, ellipsizing the last line if needed. */
export function wrapLines(ctx, text, maxWidth, maxLines = 2) {
  const words = String(text || '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const width = (s) => ctx.measureText(s).width;

  const lines = [];
  let cur = '';
  for (const word of words) {
    if (width(word) > maxWidth) {
      // single token wider than the line (long hashes, no-space scripts)
      if (cur) {
        lines.push(cur);
        cur = '';
      }
      let piece = '';
      for (const ch of word) {
        if (piece && width(piece + ch) > maxWidth) {
          lines.push(piece);
          piece = ch;
        } else {
          piece += ch;
        }
      }
      cur = piece;
      continue;
    }
    const test = cur ? `${cur} ${word}` : word;
    if (width(test) <= maxWidth) {
      cur = test;
    } else {
      lines.push(cur);
      cur = word;
    }
  }
  if (cur) lines.push(cur);

  if (lines.length <= maxLines) return lines;
  const out = lines.slice(0, maxLines);
  let last = out[maxLines - 1];
  while (last && width(`${last}…`) > maxWidth) last = last.slice(0, -1).trimEnd();
  out[maxLines - 1] = `${last}…`;
  return out;
}

function drawText(ctx, str, x, y, { size, weight = 400, color = INK, spacing = 0, align = 'left' }) {
  ctx.save();
  ctx.font = `${weight} ${size}px ${SANS}`;
  ctx.fillStyle = color;
  ctx.textAlign = align;
  ctx.textBaseline = 'alphabetic';
  if ('letterSpacing' in ctx) ctx.letterSpacing = `${spacing}px`;
  ctx.fillText(str, x, y);
  ctx.restore();
}

function setFont(ctx, size, weight = 400) {
  ctx.font = `${weight} ${size}px ${SANS}`;
  if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
}

function drawPlaceholder(ctx, fx, fy, fw, fh) {
  ctx.save();
  ctx.strokeStyle = 'rgba(255,255,255,0.14)';
  ctx.lineWidth = 2;
  const w = fw * 0.62;
  const h = fh * 0.78;
  const x = fx + (fw - w) / 2;
  const y = fy + (fh - h) / 2;
  ctx.strokeRect(x, y, w, h);
  ctx.strokeStyle = 'rgba(255,255,255,0.08)';
  ctx.strokeRect(x + 36, y + 36, w - 72, h - 72);
  ctx.beginPath();
  ctx.arc(fx + fw / 2, fy + fh / 2, 70, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();
  drawText(ctx, 'CM', fx + fw / 2, fy + fh / 2 + 12, {
    size: 36,
    weight: 500,
    color: 'rgba(184,151,90,0.7)',
    spacing: 8,
    align: 'center',
  });
}

function drawStory(ctx, img, d) {
  const X = 100;
  const CW = STORY_W - X * 2; // 880

  // Background
  const bg = ctx.createLinearGradient(0, 0, 0, STORY_H);
  bg.addColorStop(0, '#0a0a0b');
  bg.addColorStop(1, '#151213');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, STORY_W, STORY_H);

  const glow = ctx.createRadialGradient(540, 690, 40, 540, 690, 720);
  glow.addColorStop(0, 'rgba(184,151,90,0.13)');
  glow.addColorStop(1, 'rgba(184,151,90,0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, STORY_W, STORY_H);

  // Wordmark (sits below Instagram's top UI zone)
  drawText(ctx, d.brandName, X, 200, { size: 28, weight: 500, spacing: 10, color: INK });
  ctx.fillStyle = GOLD;
  ctx.fillRect(X, 232, 64, 3);

  // Artwork
  const FX = X;
  const FY = 310;
  const FW = CW;
  const FH = 880;
  if (img) {
    const iw = img.naturalWidth || img.width;
    const ih = img.naturalHeight || img.height;
    const s = Math.min(FW / iw, FH / ih);
    const w = Math.round(iw * s);
    const h = Math.round(ih * s);
    const x = FX + Math.round((FW - w) / 2);
    const y = FY + Math.round((FH - h) / 2);
    ctx.save();
    ctx.shadowColor = 'rgba(0,0,0,0.65)';
    ctx.shadowBlur = 70;
    ctx.shadowOffsetY = 24;
    ctx.fillStyle = '#000';
    ctx.fillRect(x, y, w, h);
    ctx.restore();
    ctx.drawImage(img, x, y, w, h);
    ctx.strokeStyle = 'rgba(255,255,255,0.14)';
    ctx.lineWidth = 2;
    ctx.strokeRect(x - 1, y - 1, w + 2, h + 2);
  } else {
    drawPlaceholder(ctx, FX, FY, FW, FH);
  }

  // Text block
  drawText(ctx, d.kicker.toUpperCase(), X, 1275, { size: 24, weight: 500, spacing: 6, color: GOLD });

  setFont(ctx, 68, 300);
  const titleLines = wrapLines(ctx, d.title, CW, 2);
  let y = 1360;
  for (const line of titleLines) {
    drawText(ctx, line, X, y, { size: 68, weight: 300, color: INK });
    y += 80;
  }

  if (d.subtitle) {
    setFont(ctx, 36, 400);
    const [sub] = wrapLines(ctx, d.subtitle, CW, 1);
    drawText(ctx, sub, X, y + 6, { size: 36, weight: 400, color: 'rgba(244,241,234,0.62)' });
    y += 62;
  }

  ctx.fillStyle = 'rgba(255,255,255,0.14)';
  ctx.fillRect(X, y + 20, CW, 2);

  // URL — shrink to fit
  let size = 30;
  setFont(ctx, size, 500);
  while (size > 20 && ctx.measureText(d.displayUrl).width > CW) {
    size -= 2;
    setFont(ctx, size, 500);
  }
  drawText(ctx, d.displayUrl, X, y + 80, { size, weight: 500, color: GOLD, spacing: 1 });
}

export function loadImageElement(src, { crossOrigin = 'anonymous', timeoutMs = 10000 } = {}) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    if (crossOrigin) img.crossOrigin = crossOrigin;
    const timer = setTimeout(() => {
      img.onload = img.onerror = null;
      reject(new Error('Image load timed out'));
    }, timeoutMs);
    img.onload = () => {
      clearTimeout(timer);
      resolve(img);
    };
    img.onerror = () => {
      clearTimeout(timer);
      reject(new Error('Image failed to load'));
    };
    img.decoding = 'async';
    img.src = src;
  });
}

const defaultDeps = {
  createCanvas(w, h) {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  },
  loadImage: loadImageElement,
  toBlob: (canvas) =>
    new Promise((resolve, reject) => {
      canvas.toBlob(
        (b) => (b ? resolve(b) : reject(new Error('Canvas export failed'))),
        'image/png'
      );
    }),
};

async function loadArtwork(url, loadImage) {
  if (!url) return null;
  try {
    return await loadImage(url, { crossOrigin: 'anonymous' });
  } catch {
    // A previously cached non-CORS response for the same URL can poison a
    // CORS request; retry once with a cache-busting param (skip data/blob).
    if (/^(data|blob):/i.test(url)) return null;
    try {
      const sep = url.includes('?') ? '&' : '?';
      return await loadImage(`${url}${sep}cm_share=1`, { crossOrigin: 'anonymous' });
    } catch {
      return null;
    }
  }
}

/**
 * → { blob, imageIncluded, filename }
 * Always resolves with a branded card; if the artwork can't be drawn (CORS,
 * offline, tainted canvas) it renders without it and reports imageIncluded:false.
 */
export async function generateStoryImage(
  { kind = 'artwork', title, subtitle, imageUrl, displayUrl, brandName } = {},
  deps = {}
) {
  const { createCanvas, loadImage, toBlob } = { ...defaultDeps, ...deps };

  try {
    await document?.fonts?.ready;
  } catch {
    /* ignore */
  }

  const data = {
    brandName: brandName || config.brandName,
    kicker: kind === 'profile' ? 'Artist on Controlled Motives' : kind === 'post' ? 'Post' : 'Artwork',
    title: title || 'Untitled',
    subtitle: subtitle || '',
    displayUrl: displayUrl || 'controlledmotives.com',
  };

  const render = async (img) => {
    const canvas = createCanvas(STORY_W, STORY_H);
    const ctx = canvas.getContext('2d');
    drawStory(ctx, img, data);
    return toBlob(canvas);
  };

  const filename = `controlled-motives-${slugify(title)}-story.png`;
  const img = await loadArtwork(imageUrl, loadImage);

  if (img) {
    try {
      return { blob: await render(img), imageIncluded: true, filename };
    } catch {
      /* tainted canvas / export failure → retry without the image */
    }
  }
  return { blob: await render(null), imageIncluded: false, filename };
}