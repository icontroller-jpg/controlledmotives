// Thin client for the Controlled Motives Open API (/api/v1). No dependencies.
//  - customers: Bearer session token (issued by the bank server)
//  - sandbox console: Ed25519 request signing with WebCrypto (SANDBOX keys only; a real bank signs on its own server)

// In dev the Vite proxy forwards /api to Django, so the base is empty. In production set VITE_API_URL.
export const BASE = import.meta.env.VITE_API_URL || '';
export const V1 = '/api/v1';

const TOKEN_KEY = 'cm_bank_token';
const keep = {
  get: (k) => { try { return sessionStorage.getItem(k) || ''; } catch { return ''; } },
  set: (k, v) => { try { v ? sessionStorage.setItem(k, v) : sessionStorage.removeItem(k); } catch { /* private mode */ } },
};
export const token = {
  get: () => keep.get(TOKEN_KEY),
  set: (t) => keep.set(TOKEN_KEY, t),
};
export const store = keep;

export const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `k-${Date.now()}-${Math.random().toString(16).slice(2)}`);

const log = [];
const listeners = new Set();
export const requestLog = { all: () => log, on: (f) => { listeners.add(f); return () => listeners.delete(f); } };

async function send(method, path, body, headers) {
  const started = performance.now();
  const raw = body === undefined ? undefined : JSON.stringify(body);
  const res = await fetch(`${BASE}${V1}${path}`, { method, headers: { ...(raw ? { 'Content-Type': 'application/json' } : {}), ...headers }, body: raw })
    .catch(() => null);
  let json = null;
  if (res) { try { json = await res.json(); } catch { json = null; } }
  const out = {
    ok: !!res && res.ok,
    status: res ? res.status : 0,
    data: json,
    replay: !!res && res.headers.get('Idempotent-Replay') === 'true',
    error: res && res.ok ? null : !res ? { code: 'network', message: 'Could not reach the server.' }
      : (json && json.error) || (json && json.note ? { code: json.result || 'rejected', message: json.note } : { code: `http_${res.status}`, message: `The server answered ${res.status}.` }),
  };
  log.unshift({ at: new Date(), method, path, status: out.status, ms: Math.round(performance.now() - started), code: out.error && out.error.code, replay: out.replay });
  log.length = Math.min(log.length, 40);
  listeners.forEach((f) => f());
  return out;
}

// ---- customer session -----------------------------------------------------
export function customerApi(tok = token.get()) {
  const h = (post) => ({ Authorization: `Bearer ${tok}`, ...(post ? { 'Idempotency-Key': newKey() } : {}) });
  return {
    get: (path) => send('GET', path, undefined, h(false)),
    post: (path, body, idemKey) => send('POST', path, body ?? {}, { ...h(true), ...(idemKey ? { 'Idempotency-Key': idemKey } : {}) }),
  };
}

// ---- sandbox demo (only works when the server has OPENBANK_SANDBOX_DEMO on) -----
export const demoSession = (persona) => send('POST', '/sandbox/demo-session/', { persona }, {});

export const registerSandboxClient = (publicKey) => send('POST', '/sandbox/register-client/', { public_key: publicKey }, {});

// ---- signed server calls (sandbox console) ---------------------------------
const b64d = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64e = (u8) => btoa(String.fromCharCode(...u8));
const hex = (buf) => [...new Uint8Array(buf)].map((x) => x.toString(16).padStart(2, '0')).join('');
const enc = new TextEncoder();

export const signingSupported = async () => {
  try { await crypto.subtle.generateKey({ name: 'Ed25519' }, false, ['sign']); return true; } catch { return false; }
};

// 32-byte Ed25519 seed -> PKCS8 so WebCrypto will import it.
const PKCS8_PREFIX = Uint8Array.from([0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20]);

export async function newSandboxKeypair() {
  const kp = await crypto.subtle.generateKey({ name: 'Ed25519' }, true, ['sign', 'verify']);
  const pkcs8 = new Uint8Array(await crypto.subtle.exportKey('pkcs8', kp.privateKey));
  const pub = new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey));
  return { privateB64: b64e(pkcs8.slice(pkcs8.length - 32)), publicB64: b64e(pub) };
}

export function signedApi({ keyId, privateB64 }) {
  let keyP;
  const key = () => {
    if (!keyP) {
      const seed = b64d(privateB64);
      const pk = new Uint8Array(PKCS8_PREFIX.length + 32);
      pk.set(PKCS8_PREFIX); pk.set(seed, PKCS8_PREFIX.length);
      keyP = crypto.subtle.importKey('pkcs8', pk, { name: 'Ed25519' }, false, ['sign']);
    }
    return keyP;
  };
  const call = async (method, path, body, idemKey) => {
    const raw = body === undefined ? '' : JSON.stringify(body);
    const full = `${V1}${path}`;
    const ts = String(Math.floor(Date.now() / 1000));
    const nonce = hex(crypto.getRandomValues(new Uint8Array(12)));
    const digest = hex(await crypto.subtle.digest('SHA-256', enc.encode(raw)));
    const canonical = enc.encode(`${ts}\n${nonce}\n${method}\n${full}\n${digest}`);
    const sig = new Uint8Array(await crypto.subtle.sign({ name: 'Ed25519' }, await key(), canonical));
    const headers = { 'X-CM-Key-Id': keyId, 'X-CM-Timestamp': ts, 'X-CM-Nonce': nonce, 'X-CM-Signature': b64e(sig) };
    if (method === 'POST') headers['Idempotency-Key'] = idemKey || newKey();
    return send(method, path, raw ? body : undefined, headers);
  };
  return { get: (p) => call('GET', p), post: (p, b, k) => call('POST', p, b ?? {}, k) };
}

// ---- helpers ----------------------------------------------------------------
export async function sha256File(file) {
  return hex(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()));
}

export const money = (v, ccy) => (v == null ? '' : `${ccy ? `${ccy} ` : ''}${Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
export const when = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '');

// Plain-language messages for the error codes the API returns.
const WORDS = {
  idempotency_key_required: 'Something went wrong sending that. Please try again.',
  session_invalid: 'Your session has ended. Ask the bank to sign you in again.',
  application_incomplete: 'The bank needs a confirmed verification and an independent valuation before it can look at this.',
  funds_not_cleared: 'The bank has not confirmed the buyer’s funds yet, so nothing can be released or refunded.',
  conditions_open: 'Not all release conditions have been confirmed by the buyer yet.',
  maker_checker: 'A second person must approve this. You cannot approve your own request.',
  action_in_flight: 'A release or refund is already in progress.',
  allocation_total: 'The split must add up to exactly 100% (or exactly the price).',
  wrong_state: 'That is not possible at this stage.',
  forbidden: 'You do not have permission to do that.',
  not_found: 'That record could not be found.',
  rate_limited: 'Too many requests. Wait a moment and try again.',
  network: 'Could not reach the server. Check your connection.',
};
export function explain(err) {
  if (!err) return '';
  const base = WORDS[err.code] || err.message || 'That did not work.';
  const d = err.details;
  if (d && d.missing) return `${base} Missing: ${d.missing.map((m) => m.replace(/_/g, ' ')).join(', ')}.`;
  if (d && d.open) return `${base} Open: ${d.open.join(', ')}.`;
  if (err.code === 'validation_error' && d && typeof d === 'object') {
    const parts = Object.entries(d).map(([k, v]) => `${k}: ${[].concat(JSON.stringify(v)).join(' ').replace(/[\[\]"{}]/g, '')}`);
    return `Please check the form. ${parts.join('; ')}`;
  }
  return base;
}
