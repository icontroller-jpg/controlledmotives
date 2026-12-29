/**
 * ConnectedWallets.jsx
 * --------------------
 * Collector dashboard for external wallets (MetaMask, Trust Wallet, Ledger,
 * Trezor, Coinbase, Rabby, any WalletConnect wallet).
 *
 * Security model
 *   - We never request, receive or store private keys or recovery phrases.
 *   - Ownership is proven by a signed text message (personal_sign). The server
 *     builds the message, stores it, and recovers the signer from the signature.
 *   - Hardware wallets sign on the device through a compatible interface:
 *       Ledger -> Ledger Live (WalletConnect) or a browser wallet with a Ledger account
 *       Trezor -> a browser wallet (MetaMask / Rabby) with a Trezor account
 *
 * Wires to (see connected_wallets_backend.py):
 *   GET  /api/wallet/connected/
 *   POST /api/wallet/connected/challenge/       { address, chain_id, provider_key, provider_rdns, via_name }
 *   POST /api/wallet/connected/verify/          { address, signature }
 *   POST /api/wallet/connected/<id>/primary/
 *   POST /api/wallet/connected/<id>/disconnect/
 *
 * Route:  <Route path="/wallet/connected" element={<ConnectedWallets />} />
 *
 * Optional (WalletConnect, needed for Ledger Live and mobile wallets):
 *   npm i @walletconnect/ethereum-provider
 *   VITE_WALLETCONNECT_PROJECT_ID=<id from cloud.reown.com>
 */

import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import './ConnectedWallets.css';

/* ─── config ───────────────────────────────────────────────────────────── */

const WC_PROJECT_ID =
  (typeof import.meta !== 'undefined' && import.meta.env?.VITE_WALLETCONNECT_PROJECT_ID) || '';

const NETWORKS = ['Ethereum', 'Polygon', 'Base', 'Arbitrum', 'Optimism'];

const CATALOG = {
  metamask:      { name: 'MetaMask',      rdns: ['io.metamask', 'io.metamask.flask'], mono: 'MM', hue: '#b8651f', kind: 'software' },
  trust:         { name: 'Trust Wallet',  rdns: ['com.trustwallet.app'],              mono: 'TW', hue: '#2459c9', kind: 'software' },
  coinbase:      { name: 'Coinbase Wallet', rdns: ['com.coinbase.wallet'],            mono: 'CB', hue: '#1a4fd6', kind: 'software' },
  rabby:         { name: 'Rabby',         rdns: ['io.rabby'],                         mono: 'RB', hue: '#6a5acd', kind: 'software' },
  ledger:        { name: 'Ledger',        rdns: [],                                   mono: 'LG', hue: '#2b2b2b', kind: 'hardware' },
  trezor:        { name: 'Trezor',        rdns: [],                                   mono: 'TZ', hue: '#1d7048', kind: 'hardware' },
  walletconnect: { name: 'WalletConnect', rdns: [],                                   mono: 'WC', hue: '#2f74d0', kind: 'bridge' },
  other:         { name: 'Other wallet',  rdns: [],                                   mono: '0x', hue: '#666666', kind: 'software' },
};

function keyFromRdns(rdns) {
  const hit = Object.entries(CATALOG).find(([, c]) => c.rdns.includes(rdns));
  return hit ? hit[0] : 'other';
}

/* ─── helpers ──────────────────────────────────────────────────────────── */

function fmtUSD(n) {
  if (n == null) return '\u2014';
  return new Intl.NumberFormat('en-US', {
    style: 'currency', currency: 'USD',
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  }).format(parseFloat(n));
}

function truncateAddress(addr) {
  if (!addr) return '';
  return addr.slice(0, 6) + '\u2026' + addr.slice(-4);
}

const toHex = (s) =>
  '0x' + Array.from(new TextEncoder().encode(s)).map(b => b.toString(16).padStart(2, '0')).join('');

function humanError(e) {
  if (e?.code === 4001 || e?.code === 'ACTION_REJECTED') {
    return 'You declined the request in your wallet. Nothing was changed.';
  }
  if (e?.code === -32002) {
    return 'Your wallet already has a request open. Respond to it, then try again.';
  }
  return e?.response?.data?.error || e?.response?.data?.detail || e?.message ||
    'Something went wrong. Try again.';
}

const BASE = '/api/wallet/connected/';
const cwApi = {
  list:       ()     => api.get(BASE),
  challenge:  (body) => api.post(BASE + 'challenge/', body),
  verify:     (body) => api.post(BASE + 'verify/', body),
  setPrimary: (id)   => api.post(`${BASE}${id}/primary/`, {}),
  disconnect: (id)   => api.post(`${BASE}${id}/disconnect/`, {}),
};

async function createWalletConnectProvider() {
  const { EthereumProvider } = await import('@walletconnect/ethereum-provider');
  const p = await EthereumProvider.init({
    projectId: WC_PROJECT_ID,
    chains: [1],
    optionalChains: [137, 8453, 42161, 10],
    showQrModal: true,
    metadata: {
      name: 'Controlled Motives',
      description: 'Link a wallet to your collector account',
      url: window.location.origin,
      icons: [],
    },
  });
  await p.connect();
  return p;
}

/* ─── EIP-6963 wallet discovery ────────────────────────────────────────── */

function useInjectedProviders() {
  const [providers, setProviders] = useState([]);
  useEffect(() => {
    const seen = new Map();
    const onAnnounce = (e) => {
      const { info, provider } = e.detail || {};
      if (!info?.uuid || !provider || seen.has(info.uuid)) return;
      seen.set(info.uuid, { info, provider });
      setProviders([...seen.values()]);
    };
    window.addEventListener('eip6963:announceProvider', onAnnounce);
    window.dispatchEvent(new Event('eip6963:requestProvider'));
    return () => window.removeEventListener('eip6963:announceProvider', onAnnounce);
  }, []);
  return providers;
}

/** Which accounts each detected wallet currently exposes to this site (no prompts). */
function useLiveAccounts(providers) {
  const [live, setLive] = useState({});
  useEffect(() => {
    const cleanups = [];
    providers.forEach(({ info, provider }) => {
      const set = (accts) =>
        setLive(prev => ({ ...prev, [info.uuid]: (accts || []).map(a => a.toLowerCase()) }));
      provider.request({ method: 'eth_accounts' }).then(set).catch(() => {});
      provider.on?.('accountsChanged', set);
      cleanups.push(() => provider.removeListener?.('accountsChanged', set));
    });
    return () => cleanups.forEach(fn => fn());
  }, [providers]);
  return live;
}

/* ─── icons ────────────────────────────────────────────────────────────── */

const Svg = ({ size = 16, children }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
);
const ChevronLeft = () => <Svg><polyline points="15 18 9 12 15 6" /></Svg>;
const PlusIcon    = () => <Svg><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></Svg>;
const CopyIcon    = () => <Svg size={14}><rect x="9" y="9" width="13" height="13" rx="2" /><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1" /></Svg>;
const CheckIcon   = () => <Svg size={14}><polyline points="20 6 9 17 4 12" /></Svg>;
const ExternalIcon = () => <Svg size={13}><path d="M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6" /><polyline points="15 3 21 3 21 9" /><line x1="10" y1="14" x2="21" y2="3" /></Svg>;
const ShieldIcon  = () => <Svg size={18}><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /></Svg>;
const CloseIcon   = () => <Svg><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></Svg>;

function WalletIcon({ keyName, src, size = 44 }) {
  const c = CATALOG[keyName] || CATALOG.other;
  const safeSrc = typeof src === 'string' && src.startsWith('data:image/') ? src : null;
  if (safeSrc) {
    return <img className="cw-icon cw-icon--img" src={safeSrc} alt="" width={size} height={size} />;
  }
  return (
    <span className="cw-icon" style={{ width: size, height: size, background: c.hue, fontSize: size * 0.34 }}
      aria-hidden="true">
      {c.mono}
    </span>
  );
}

/* ─── Add wallet modal ─────────────────────────────────────────────────── */

function AddWalletModal({ providers, onClose, onDone }) {
  const [view, setView]       = useState('pick');      // pick | device | working | error
  const [device, setDevice]   = useState(null);        // 'ledger' | 'trezor'
  const [phase, setPhase]     = useState('connecting'); // connecting | signing
  const [message, setMessage] = useState('');
  const [error, setError]     = useState('');
  const dialogRef = useRef(null);

  useEffect(() => {
    dialogRef.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const run = async (source) => {
    // source: { type: 'injected', provider, info, key? } | { type: 'wc', key? }
    setView('working'); setPhase('connecting'); setError(''); setMessage('');
    try {
      let provider, rdns = '', viaName = '', key;

      if (source.type === 'wc') {
        provider = await createWalletConnectProvider();
        key = source.key || 'walletconnect';
        viaName = 'WalletConnect';
      } else {
        provider = source.provider;
        rdns = source.info.rdns || '';
        key = source.key || keyFromRdns(rdns);
        viaName = source.key ? source.info.name : '';
        // Lets the person pick a different account (e.g. their hardware account).
        if (source.key) {
          try {
            await provider.request({ method: 'wallet_requestPermissions', params: [{ eth_accounts: {} }] });
          } catch (e) {
            if (e?.code === 4001) throw e;
          }
        }
      }

      const accounts = await provider.request({ method: 'eth_requestAccounts' });
      const address = accounts?.[0];
      if (!address) throw new Error('Your wallet did not share an account.');
      const chainHex = await provider.request({ method: 'eth_chainId' });

      setPhase('signing');
      const ch = await cwApi.challenge({
        address,
        chain_id: parseInt(chainHex, 16) || 1,
        provider_key: key,
        provider_rdns: rdns,
        via_name: viaName,
      });
      setMessage(ch.message);

      const signature = await provider.request({
        method: 'personal_sign',
        params: [toHex(ch.message), address],
      });
      await cwApi.verify({ address, signature });
      await onDone();
      onClose();
    } catch (e) {
      setError(humanError(e));
      setView('error');
    }
  };

  const wcReady = Boolean(WC_PROJECT_ID);

  const browserList = (key) => providers.map(({ info, provider }) => (
    <button key={info.uuid} className="cw-pick" onClick={() => run({ type: 'injected', provider, info, key })}>
      <WalletIcon keyName={keyFromRdns(info.rdns)} src={info.icon} size={36} />
      <span className="cw-pick__text">
        <span className="cw-pick__name">{key ? `${info.name} with your ${CATALOG[key].name}` : info.name}</span>
        <span className="cw-pick__sub">Detected in this browser</span>
      </span>
    </button>
  ));

  return (
    <div className="cw-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget && view !== 'working') onClose(); }}>
      <div className="cw-modal" role="dialog" aria-modal="true" aria-labelledby="cw-modal-title"
        tabIndex={-1} ref={dialogRef}>

        <div className="cw-modal__head">
          <h2 id="cw-modal-title" className="cw-modal__title">
            {view === 'device' ? `Connect ${CATALOG[device].name}`
              : view === 'working' ? 'Verify ownership'
              : view === 'error' ? 'Wallet not connected'
              : 'Add a wallet'}
          </h2>
          <button className="cw-iconbtn" onClick={onClose} aria-label="Close"><CloseIcon /></button>
        </div>

        <div className="cw-safe">
          <ShieldIcon />
          <p>
            You only sign a short message to prove the address is yours. It costs no gas and cannot move funds.
            We never ask for your private key or recovery phrase.
          </p>
        </div>

        {view === 'pick' && (
          <div className="cw-modal__body">
            <h3 className="cw-group">Browser wallets</h3>
            {providers.length > 0 ? browserList(null) : (
              <p className="cw-muted">
                No browser wallet detected. Install MetaMask, Trust Wallet or Rabby, then reopen this window,
                or use one of the options below.
              </p>
            )}

            <h3 className="cw-group">Hardware wallets</h3>
            {['ledger', 'trezor'].map(k => (
              <button key={k} className="cw-pick" onClick={() => { setDevice(k); setView('device'); }}>
                <WalletIcon keyName={k} size={36} />
                <span className="cw-pick__text">
                  <span className="cw-pick__name">{CATALOG[k].name}</span>
                  <span className="cw-pick__sub">
                    {k === 'ledger' ? 'Sign on your device through Ledger Live or a browser wallet'
                                    : 'Sign on your device through MetaMask or Rabby'}
                  </span>
                </span>
              </button>
            ))}

            <h3 className="cw-group">Mobile and other wallets</h3>
            <button className="cw-pick" disabled={!wcReady} onClick={() => run({ type: 'wc', key: 'trust' })}>
              <WalletIcon keyName="trust" size={36} />
              <span className="cw-pick__text">
                <span className="cw-pick__name">Trust Wallet on your phone</span>
                <span className="cw-pick__sub">{wcReady ? 'Scan a QR code from the app' : 'WalletConnect is not configured'}</span>
              </span>
            </button>
            <button className="cw-pick" disabled={!wcReady} onClick={() => run({ type: 'wc' })}>
              <WalletIcon keyName="walletconnect" size={36} />
              <span className="cw-pick__text">
                <span className="cw-pick__name">Any WalletConnect wallet</span>
                <span className="cw-pick__sub">{wcReady ? 'Rainbow, Zerion, Safe signers and more' : 'WalletConnect is not configured'}</span>
              </span>
            </button>
          </div>
        )}

        {view === 'device' && (
          <div className="cw-modal__body">
            <p className="cw-muted">
              {device === 'ledger'
                ? 'Unlock your Ledger and open the Ethereum app. Choose how you want to connect:'
                : 'Add your Trezor to MetaMask or Rabby first (Connect hardware wallet), then select the Trezor account when asked:'}
            </p>

            {device === 'ledger' && (
              <button className="cw-pick" disabled={!wcReady} onClick={() => run({ type: 'wc', key: 'ledger' })}>
                <WalletIcon keyName="ledger" size={36} />
                <span className="cw-pick__text">
                  <span className="cw-pick__name">Ledger Live (WalletConnect)</span>
                  <span className="cw-pick__sub">{wcReady ? 'Paste or scan the connection from Ledger Live' : 'WalletConnect is not configured'}</span>
                </span>
              </button>
            )}

            {browserList(device)}

            {providers.length === 0 && device === 'trezor' && (
              <p className="cw-muted">No browser wallet detected. Install MetaMask or Rabby to continue.</p>
            )}

            <p className="cw-muted cw-muted--small">
              You will confirm the signature on the device screen. Check that the address shown matches your wallet.
            </p>
            <button className="cw-linkbtn" onClick={() => setView('pick')}>Back to all wallets</button>
          </div>
        )}

        {view === 'working' && (
          <div className="cw-modal__body">
            <ol className="cw-steps">
              <li className={phase === 'connecting' ? 'is-active' : 'is-done'}>
                {phase === 'connecting' ? <span className="cw-spinner" /> : <CheckIcon />}
                Choose the account in your wallet
              </li>
              <li className={phase === 'signing' ? 'is-active' : ''}>
                {phase === 'signing' ? <span className="cw-spinner" /> : <span className="cw-dot" />}
                Sign the ownership message
              </li>
            </ol>
            {phase === 'signing' && message && (
              <>
                <p className="cw-muted cw-muted--small">Approve this exact message in your wallet or on your device:</p>
                <pre className="cw-message">{message}</pre>
              </>
            )}
          </div>
        )}

        {view === 'error' && (
          <div className="cw-modal__body">
            <div className="wl-error">{error}</div>
            <div className="cw-row">
              <button className="wl-submit-btn" onClick={() => setView('pick')}>Try again</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

/* ─── Wallet card ──────────────────────────────────────────────────────── */

function WalletCard({ w, icon, live, busy, confirming, copied,
  onCopy, onPrimary, onVerify, onAskDisconnect, onCancelDisconnect, onDisconnect }) {
  const c = CATALOG[w.provider_key] || CATALOG.other;
  const hardware = c.kind === 'hardware';

  return (
    <li className={'cw-card' + (w.is_primary ? ' cw-card--primary' : '')}>
      <div className="cw-card__top">
        <WalletIcon keyName={w.provider_key} src={icon} />
        <div className="cw-card__id">
          <div className="cw-card__name">
            {c.name}
            {w.via_name && <span className="cw-card__via"> via {w.via_name}</span>}
          </div>
          <div className="cw-card__addr">
            <span className="cw-mono">{truncateAddress(w.address)}</span>
            <button className="cw-iconbtn cw-iconbtn--small" onClick={onCopy} aria-label="Copy full address">
              {copied ? <CheckIcon /> : <CopyIcon />}
            </button>
            <a className="cw-iconbtn cw-iconbtn--small" href={'https://etherscan.io/address/' + w.address}
              target="_blank" rel="noopener noreferrer" aria-label="View on Etherscan">
              <ExternalIcon />
            </a>
          </div>
        </div>
        <div className="cw-badges">
          {w.is_primary && <span className="cw-badge cw-badge--primary">Primary</span>}
          {w.verified
            ? <span className="cw-badge cw-badge--ok"><CheckIcon /> Verified</span>
            : <span className="cw-badge cw-badge--warn">Needs signature</span>}
          {hardware && <span className="cw-badge">Hardware</span>}
        </div>
      </div>

      <div className="cw-card__mid">
        <div className="cw-card__value">
          {w.usd_value != null ? (
            <>
              <span className="cw-value">{fmtUSD(w.usd_value)}</span>
              {w.balance_eth != null && (
                <span className="cw-value-sub">{parseFloat(w.balance_eth).toFixed(4)} ETH on Ethereum mainnet</span>
              )}
            </>
          ) : (
            <>
              <span className="cw-value cw-value--none">Value unavailable</span>
              <span className="cw-value-sub">
                {w.verified ? 'Live pricing could not be reached' : 'Verify this wallet to see its value'}
              </span>
            </>
          )}
        </div>
        <div className="cw-card__status">
          <span className={'cw-live' + (live ? ' cw-live--on' : '')} />
          {live ? 'Active in this browser' : 'Not active in this browser'}
        </div>
      </div>

      <ul className="cw-chips" aria-label="Supported networks">
        {NETWORKS.map(n => <li key={n} className="cw-chip">{n}</li>)}
      </ul>

      <div className="cw-card__actions">
        {confirming ? (
          <>
            <span className="cw-muted cw-muted--small">
              {w.is_primary ? 'This is your primary wallet. Disconnecting clears it.' : 'Remove this wallet from your account?'}
            </span>
            <button className="cw-btn cw-btn--danger" onClick={onDisconnect} disabled={busy}>
              {busy ? 'Disconnecting\u2026' : 'Disconnect'}
            </button>
            <button className="cw-btn" onClick={onCancelDisconnect} disabled={busy}>Keep</button>
          </>
        ) : (
          <>
            {!w.verified && (
              <button className="cw-btn cw-btn--solid" onClick={onVerify} disabled={busy}>
                {busy ? 'Waiting for wallet\u2026' : 'Verify ownership'}
              </button>
            )}
            {w.verified && !w.is_primary && (
              <button className="cw-btn cw-btn--solid" onClick={onPrimary} disabled={busy}>
                {busy ? 'Saving\u2026' : 'Make primary'}
              </button>
            )}
            <button className="cw-btn" onClick={onAskDisconnect} disabled={busy}>Disconnect</button>
          </>
        )}
      </div>
    </li>
  );
}

/* ─── Page ─────────────────────────────────────────────────────────────── */

export default function ConnectedWallets() {
  const navigate = useNavigate();
  const providers = useInjectedProviders();
  const liveByProvider = useLiveAccounts(providers);

  const [wallets, setWallets]     = useState([]);
  const [loading, setLoading]     = useState(true);
  const [notice, setNotice]       = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [busyId, setBusyId]       = useState(null);
  const [confirmId, setConfirmId] = useState(null);
  const [copiedId, setCopiedId]   = useState(null);

  const load = useCallback(async () => {
    try {
      const d = await cwApi.list();
      setWallets(Array.isArray(d) ? d : (d?.wallets || []));
    } catch (e) {
      if (e?.message?.includes('401')) {
        localStorage.removeItem('access_token');
        navigate('/login');
        return;
      }
      setNotice(humanError(e));
    } finally {
      setLoading(false);
    }
  }, [navigate]);

  useEffect(() => {
    if (!localStorage.getItem('access_token')) { navigate('/login'); return; }
    load();
  }, [load, navigate]);

  /* derived */
  const liveAddresses = useMemo(
    () => new Set(Object.values(liveByProvider).flat()),
    [liveByProvider]
  );
  const iconFor = (w) =>
    providers.find(p => p.info.rdns && p.info.rdns === w.provider_rdns)?.info.icon;

  const valued = wallets.filter(w => w.usd_value != null);
  const total = valued.reduce((s, w) => s + parseFloat(w.usd_value), 0);
  const primary = wallets.find(w => w.is_primary);
  const verifiedCount = wallets.filter(w => w.verified).length;

  /* actions */
  const act = async (id, fn) => {
    setBusyId(id); setNotice('');
    try { await fn(); await load(); }
    catch (e) { setNotice(humanError(e)); }
    finally { setBusyId(null); }
  };

  const copy = async (w) => {
    try {
      await navigator.clipboard.writeText(w.address);
      setCopiedId(w.id);
      setTimeout(() => setCopiedId(null), 1800);
    } catch {}
  };

  const verifyExisting = (w) => act(w.id, async () => {
    const hit = providers.find(p => liveByProvider[p.info.uuid]?.includes(w.address.toLowerCase()));
    if (!hit) {
      throw new Error('Unlock this wallet in your browser and select this account, then try again. For WalletConnect wallets, use Add wallet.');
    }
    const ch = await cwApi.challenge({
      address: w.address,
      chain_id: 1,
      provider_key: w.provider_key,
      provider_rdns: w.provider_rdns,
      via_name: w.via_name || '',
    });
    const signature = await hit.provider.request({
      method: 'personal_sign',
      params: [toHex(ch.message), w.address],
    });
    await cwApi.verify({ address: w.address, signature });
  });

  const disconnect = (w) => act(w.id, async () => {
    await cwApi.disconnect(w.id);
    setConfirmId(null);
    // Revoke the site permission in the extension only if no other linked wallet uses it.
    const shared = wallets.some(o => o.id !== w.id && o.provider_rdns && o.provider_rdns === w.provider_rdns);
    const p = providers.find(x => x.info.rdns && x.info.rdns === w.provider_rdns);
    if (p && !shared) {
      try { await p.provider.request({ method: 'wallet_revokePermissions', params: [{ eth_accounts: {} }] }); }
      catch { /* not supported by every wallet */ }
    }
  });

  /* render */
  if (loading) return (
    <div className="wl-page" style={{ maxWidth: 720 }}>
      <div className="wl-skel-balance" />
      <div className="wl-skel-list" />
    </div>
  );

  return (
    <div className="wl-page" style={{ maxWidth: 720 }}>

      <div className="wl-nav">
        <Link to="/wallet" className="wl-nav__back" aria-label="Back to wallet"><ChevronLeft /></Link>
        <h1 className="wl-nav__title">Connected wallets</h1>
        <button className="cw-add" onClick={() => setModalOpen(true)}>
          <PlusIcon /> Add wallet
        </button>
      </div>

      {notice && <div className="wl-error" role="alert">{notice}</div>}

      {/* Summary */}
      <section className="cw-summary" aria-label="Summary">
        <div className="cw-summary__main">
          <span className="cw-summary__label">Total across wallets</span>
          <span className="cw-summary__amount">
            {valued.length > 0 ? fmtUSD(total) : '\u2014'}
          </span>
          <span className="cw-summary__note">
            {wallets.length === 0
              ? 'Connect a wallet to see its value here.'
              : `${valued.length} of ${wallets.length} wallets valued. Counts ETH on Ethereum mainnet only; tokens and NFTs are not included.`}
          </span>
        </div>
        <div className="cw-summary__side">
          <span className="cw-summary__label">Primary wallet</span>
          <span className="cw-summary__primary">
            {primary ? truncateAddress(primary.address) : 'Not selected'}
          </span>
          <span className="cw-summary__note">
            {primary ? 'Used for future transfers to you.'
              : verifiedCount > 0 ? 'Choose one of your verified wallets.' : 'Verify a wallet to choose one.'}
          </span>
        </div>
      </section>

      {/* List */}
      {wallets.length > 0 ? (
        <ul className="cw-list">
          {[...wallets]
            .sort((a, b) => Number(b.is_primary) - Number(a.is_primary))
            .map(w => (
              <WalletCard
                key={w.id}
                w={w}
                icon={iconFor(w)}
                live={liveAddresses.has(w.address.toLowerCase())}
                busy={busyId === w.id}
                confirming={confirmId === w.id}
                copied={copiedId === w.id}
                onCopy={() => copy(w)}
                onPrimary={() => act(w.id, () => cwApi.setPrimary(w.id))}
                onVerify={() => verifyExisting(w)}
                onAskDisconnect={() => setConfirmId(w.id)}
                onCancelDisconnect={() => setConfirmId(null)}
                onDisconnect={() => disconnect(w)}
              />
            ))}
        </ul>
      ) : (
        <div className="cw-empty">
          <h2 className="cw-empty__title">No wallets connected yet</h2>
          <p>
            Link a wallet you already own to receive artworks and transfers. You can connect several
            and pick one as your primary.
          </p>
          <button className="wl-submit-btn" onClick={() => setModalOpen(true)}>Add your first wallet</button>
        </div>
      )}

      <p className="cw-foot">
        Disconnecting a wallet removes it from your Controlled Motives account only. Your assets stay in your wallet
        and are never moved by this page.
      </p>

      {modalOpen && (
        <AddWalletModal
          providers={providers}
          onClose={() => setModalOpen(false)}
          onDone={load}
        />
      )}
    </div>
  );
}