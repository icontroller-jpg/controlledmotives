import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import './Admin.css';

// ── Access guard ─────────────────────────────────────────────────────────
// Checks Django's real is_staff flag (the same one PostViewSet checks on
// the backend), stored in localStorage by login()/getMyProfile in api.js.
function isAdmin() {
  return localStorage.getItem('is_staff') === 'true';
}

const ART_TYPES = [
  { value: 'painting',   label: 'Painting' },
  { value: 'photography', label: 'Photography' },
  { value: 'sculpture',  label: 'Sculpture' },
  { value: 'digital',    label: 'Digital' },
  { value: 'mixed_media', label: 'Mixed media' },
  { value: 'print',      label: 'Print' },
];

// ── Create Listing tab ──────────────────────────────────────────────────

const EMPTY_FORM = {
  title: '',
  description: '',
  price: '',
  art_type: 'digital',
  is_for_sale: true,
  edition_total: '',
  image: null,
};

function CreateListingTab() {
  const [form, setForm] = useState(EMPTY_FORM);
  const [preview, setPreview] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [status, setStatus] = useState(null); // null | 'ok' | 'error'
  const [errorMsg, setErrorMsg] = useState('');

  const setField = (key, value) => setForm(f => ({ ...f, [key]: value }));

  const handleImage = (e) => {
    const file = e.target.files?.[0] || null;
    setField('image', file);
    setPreview(file ? URL.createObjectURL(file) : null);
  };

  const reset = () => {
    setForm(EMPTY_FORM);
    setPreview(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) {
      setStatus('error');
      setErrorMsg('Title is required.');
      return;
    }
    if (!form.image) {
      setStatus('error');
      setErrorMsg('An image is required.');
      return;
    }

    setSubmitting(true);
    setStatus(null);

    const body = new FormData();
    body.append('title', form.title.trim());
    if (form.description.trim()) body.append('description', form.description.trim());
    if (form.price) body.append('price', form.price);
    body.append('art_type', form.art_type);
    body.append('is_for_sale', form.is_for_sale ? 'true' : 'false');
    if (form.edition_total) body.append('edition_total', form.edition_total);
    body.append('image', form.image);

    try {
      await api.uploadArtwork(body);
      setStatus('ok');
      reset();
    } catch (err) {
      setStatus('error');
      setErrorMsg(err.message || 'Could not create listing.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="admin-panel">
      <form className="admin-form" onSubmit={handleSubmit}>
        <div className="admin-form-grid">

          <div className="admin-field admin-field--image">
            <label className="admin-label">Image</label>
            <label className="admin-dropzone">
              {preview
                ? <img src={preview} alt="Preview" className="admin-dropzone-preview" />
                : <span className="admin-dropzone-hint">Choose a file</span>}
              <input type="file" accept="image/*" onChange={handleImage} hidden />
            </label>
          </div>

          <div className="admin-field">
            <label className="admin-label">Title</label>
            <input
              className="admin-input"
              value={form.title}
              onChange={e => setField('title', e.target.value)}
              placeholder="Untitled"
            />
          </div>

          <div className="admin-field">
            <label className="admin-label">Description</label>
            <textarea
              className="admin-input admin-textarea"
              value={form.description}
              onChange={e => setField('description', e.target.value)}
              rows={3}
            />
          </div>

          <div className="admin-field-row">
            <div className="admin-field">
              <label className="admin-label">Price</label>
              <input
                className="admin-input"
                type="number"
                min="0"
                step="0.01"
                value={form.price}
                onChange={e => setField('price', e.target.value)}
                placeholder="0.00"
              />
            </div>

            <div className="admin-field">
              <label className="admin-label">Medium</label>
              <select
                className="admin-input"
                value={form.art_type}
                onChange={e => setField('art_type', e.target.value)}
              >
                {ART_TYPES.map(t => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
            </div>

            <div className="admin-field">
              <label className="admin-label">Edition size</label>
              <input
                className="admin-input"
                type="number"
                min="1"
                value={form.edition_total}
                onChange={e => setField('edition_total', e.target.value)}
                placeholder="1 of 1"
              />
            </div>
          </div>

          <label className="admin-checkbox-row">
            <input
              type="checkbox"
              checked={form.is_for_sale}
              onChange={e => setField('is_for_sale', e.target.checked)}
            />
            List as for-sale immediately
          </label>

        </div>

        <div className="admin-form-actions">
          {status === 'ok' && <span className="admin-status admin-status--ok">Listing created</span>}
          {status === 'error' && <span className="admin-status admin-status--error">{errorMsg}</span>}
          <button className="admin-btn admin-btn--primary" type="submit" disabled={submitting}>
            {submitting ? 'Creating…' : 'Create listing'}
          </button>
        </div>
      </form>
    </div>
  );
}

// ── Post Moderation tab ─────────────────────────────────────────────────
//
// Uses the existing GET /api/posts/ and PATCH /api/posts/<id>/ endpoints.
// PostViewSet.get_queryset() returns every post when request.user.is_staff
// is true, and update/partial_update/destroy all allow staff to bypass the
// ownership check. partial_update also creates/removes the linked Artwork
// row when is_listed flips, which is what makes a listed post actually
// show up on Home.

function ModerationTab() {
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [pendingIds, setPendingIds] = useState(() => new Set());
  const [filter, setFilter] = useState('all'); // all | listed | unlisted

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api.getPosts()
      .then(data => {
        const items = Array.isArray(data) ? data : (data.results ?? []);
        setPosts(items);
      })
      .catch(err => setError(err.message || 'Could not load posts.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const toggleListing = async (post) => {
    const nextValue = !post.is_listed;
    setPendingIds(prev => new Set(prev).add(post.id));

    // optimistic update
    setPosts(prev => prev.map(p => p.id === post.id ? { ...p, is_listed: nextValue } : p));

    try {
      await api.updatePost(post.id, { is_listed: nextValue });
    } catch (err) {
      // revert on failure
      setPosts(prev => prev.map(p => p.id === post.id ? { ...p, is_listed: post.is_listed } : p));
      alert(err.message || 'Could not update listing status.');
    } finally {
      setPendingIds(prev => {
        const next = new Set(prev);
        next.delete(post.id);
        return next;
      });
    }
  };

  const visible = posts.filter(p => {
    if (filter === 'listed') return !!p.is_listed;
    if (filter === 'unlisted') return !p.is_listed;
    return true;
  });

  return (
    <div className="admin-panel">
      <div className="admin-toolbar">
        <div className="admin-filter-group">
          {['all', 'unlisted', 'listed'].map(f => (
            <button
              key={f}
              className={`admin-filter-btn${filter === f ? ' is-active' : ''}`}
              onClick={() => setFilter(f)}
            >
              {f === 'all' ? 'All' : f === 'unlisted' ? 'Not listed' : 'Listed'}
            </button>
          ))}
        </div>
        <button className="admin-btn admin-btn--ghost" onClick={load} disabled={loading}>
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {loading && (
        <div className="admin-table-skeleton">
          {Array.from({ length: 5 }).map((_, i) => <div key={i} className="admin-row-skeleton" />)}
        </div>
      )}

      {!loading && error && (
        <div className="admin-empty admin-empty--error">
          <p>{error}</p>
          <button className="admin-btn admin-btn--ghost" onClick={load}>Try again</button>
        </div>
      )}

      {!loading && !error && visible.length === 0 && (
        <div className="admin-empty">
          <p>No posts match this filter.</p>
        </div>
      )}

      {!loading && !error && visible.length > 0 && (
        <div className="admin-table">
          <div className="admin-table-head">
            <span>Post</span>
            <span>User</span>
            <span>Status</span>
            <span></span>
          </div>
          {visible.map(post => {
            const pending = pendingIds.has(post.id);
            return (
              <div className="admin-table-row" key={post.id}>
                <div className="admin-post-cell">
                  <div className="admin-thumb">
                    {post.image_url
                      ? <img src={post.image_url} alt={post.title || 'Post'} />
                      : <div className="admin-thumb-placeholder" />}
                  </div>
                  <span className="admin-post-title">{post.title || 'Untitled'}</span>
                </div>
                <span className="admin-post-user">@{post.artist?.username || post.username || 'unknown'}</span>
                <span className={`admin-pill${post.is_listed ? ' admin-pill--listed' : ''}`}>
                  {post.is_listed ? 'Listed' : 'Not listed'}
                </span>
                <button
                  className={`admin-btn admin-btn--sm${post.is_listed ? ' admin-btn--danger' : ' admin-btn--primary'}`}
                  onClick={() => toggleListing(post)}
                  disabled={pending}
                >
                  {pending ? '…' : post.is_listed ? 'Unlist' : 'List as artwork'}
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── Treasury tab ─────────────────────────────────────────────────────────
//
// Paynow settlement -> Binance Convert (fiat -> USDT) -> Binance Withdraw
// (USDT on-chain to the Indian exchange) -> reconciled against RazorpayX.
// Every action here is a real Binance API call — a Convert quote is
// single-use and expires in ~10s, so the confirm step must happen fast.
// The 10s countdown below is a conservative client-side timer, not read
// from Binance's actual validTimestamp field (not available yet) — if
// the real quote response includes it, swap this for an exact countdown.

const QUOTE_TTL_SECONDS = 10;

function TreasuryTab() {
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // convert
  const [fromAsset, setFromAsset] = useState('USD');
  const [convertAmount, setConvertAmount] = useState('');
  const [quote, setQuote] = useState(null);
  const [quoteSecondsLeft, setQuoteSecondsLeft] = useState(0);
  const [quoting, setQuoting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [convertMsg, setConvertMsg] = useState(null);

  // withdraw
  const [wdAmount, setWdAmount] = useState('');
  const [wdAddress, setWdAddress] = useState('');
  const [wdNetwork, setWdNetwork] = useState('TRX');
  const [wdTag, setWdTag] = useState('');
  const [withdrawing, setWithdrawing] = useState(false);
  const [withdrawMsg, setWithdrawMsg] = useState(null);

  const [checkingId, setCheckingId] = useState(null);

  const loadDashboard = useCallback(() => {
    setLoading(true);
    setError(null);
    api.getTreasuryDashboard()
      .then(setDashboard)
      .catch(err => setError(err.message || 'Could not load treasury dashboard.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { loadDashboard(); }, [loadDashboard]);

  // Countdown on the live quote — Binance quotes expire in ~10s.
  useEffect(() => {
    if (!quote) return;
    setQuoteSecondsLeft(QUOTE_TTL_SECONDS);
    const interval = setInterval(() => {
      setQuoteSecondsLeft(s => {
        if (s <= 1) {
          clearInterval(interval);
          setQuote(null);
          return 0;
        }
        return s - 1;
      });
    }, 1000);
    return () => clearInterval(interval);
  }, [quote?.quoteId]);

  const handleGetQuote = async (e) => {
    e.preventDefault();
    setConvertMsg(null);
    if (!fromAsset.trim() || !convertAmount) return;
    setQuoting(true);
    try {
      const q = await api.getBinanceConvertQuote({
        from_asset: fromAsset.trim().toUpperCase(),
        amount: convertAmount,
        to_asset: 'USDT',
      });
      setQuote(q);
    } catch (err) {
      setConvertMsg({ type: 'error', text: err.message || 'Could not get quote.' });
    } finally {
      setQuoting(false);
    }
  };

  const handleConfirmQuote = async () => {
    if (!quote) return;
    setConfirming(true);
    setConvertMsg(null);
    try {
      const result = await api.confirmBinanceConvert({
        quote_id: quote.quoteId,
        from_asset: fromAsset.trim().toUpperCase(),
        amount: convertAmount,
      });
      setConvertMsg({
        type: result.status === 'FAILED' ? 'error' : 'ok',
        text: result.status === 'FAILED'
          ? (result.failure_reason || 'Conversion failed.')
          : `Conversion ${result.status.toLowerCase()}.`,
      });
      setQuote(null);
      setConvertAmount('');
      loadDashboard();
    } catch (err) {
      setConvertMsg({ type: 'error', text: err.message || 'Could not confirm conversion.' });
    } finally {
      setConfirming(false);
    }
  };

  const handleWithdraw = async (e) => {
    e.preventDefault();
    setWithdrawMsg(null);
    if (!wdAmount || !wdAddress.trim()) return;
    if (!window.confirm(
      `Send ${wdAmount} USDT on ${wdNetwork} to ${wdAddress.trim()}? This cannot be undone if the network is wrong.`
    )) return;

    setWithdrawing(true);
    try {
      const result = await api.withdrawBinanceUsdt({
        amount: wdAmount,
        address: wdAddress.trim(),
        network: wdNetwork,
        address_tag: wdTag.trim(),
      });
      setWithdrawMsg({
        type: result.status === 'FAILED' ? 'error' : 'ok',
        text: result.status === 'FAILED'
          ? (result.failure_reason || 'Withdrawal failed.')
          : `Withdrawal ${result.status.toLowerCase()} — Binance id ${result.binance_withdraw_id || '—'}.`,
      });
      setWdAmount('');
      setWdAddress('');
      setWdTag('');
      loadDashboard();
    } catch (err) {
      setWithdrawMsg({ type: 'error', text: err.message || 'Could not submit withdrawal.' });
    } finally {
      setWithdrawing(false);
    }
  };

  const handleCheckStatus = async (id) => {
    setCheckingId(id);
    try {
      await api.checkTreasuryStatus(id);
      loadDashboard();
    } catch (err) {
      alert(err.message || 'Could not check status.');
    } finally {
      setCheckingId(null);
    }
  };

  if (loading) {
    return (
      <div className="admin-panel">
        <div className="admin-table-skeleton">
          {Array.from({ length: 4 }).map((_, i) => <div key={i} className="admin-row-skeleton" />)}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="admin-panel">
        <div className="admin-empty admin-empty--error">
          <p>{error}</p>
          <button className="admin-btn admin-btn--ghost" onClick={loadDashboard}>Try again</button>
        </div>
      </div>
    );
  }

  return (
    <div className="admin-panel">

      {/* ── Balances ─────────────────────────────────────────────── */}
      <div className="admin-form-grid" style={{ marginBottom: 32 }}>
        <div className="admin-field">
          <label className="admin-label">Platform treasury</label>
          {(dashboard?.platform_treasury ?? []).length === 0 && (
            <p style={{ opacity: 0.6 }}>No treasury balances yet.</p>
          )}
          {(dashboard?.platform_treasury ?? []).map(t => (
            <div key={t.asset} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0' }}>
              <span>{t.asset}</span>
              <strong>{t.balance}</strong>
            </div>
          ))}
        </div>

        <div className="admin-field">
          <label className="admin-label">Binance live balances</label>
          {!dashboard?.binance_live_balances && (
            <p style={{ opacity: 0.6 }}>Unavailable — check API key config.</p>
          )}
          {dashboard?.binance_live_balances && Object.entries(dashboard.binance_live_balances).map(([asset, b]) => (
            <div key={asset} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0' }}>
              <span>{asset}</span>
              <strong>{b.free}{b.locked !== '0' && b.locked !== '0.00000000' ? ` (+${b.locked} locked)` : ''}</strong>
            </div>
          ))}
        </div>
      </div>

      {/* ── Convert ──────────────────────────────────────────────── */}
      <form className="admin-form" onSubmit={quote ? undefined : handleGetQuote} style={{ marginBottom: 32 }}>
        <label className="admin-label">Convert to USDT</label>
        <div className="admin-field-row">
          <div className="admin-field">
            <label className="admin-label">From asset</label>
            <input
              className="admin-input"
              value={fromAsset}
              onChange={e => setFromAsset(e.target.value)}
              placeholder="USD"
              disabled={!!quote}
            />
          </div>
          <div className="admin-field">
            <label className="admin-label">Amount</label>
            <input
              className="admin-input"
              type="number"
              min="0"
              step="0.01"
              value={convertAmount}
              onChange={e => setConvertAmount(e.target.value)}
              placeholder="500.00"
              disabled={!!quote}
            />
          </div>
        </div>

        {!quote && (
          <div className="admin-form-actions">
            {convertMsg && (
              <span className={`admin-status admin-status--${convertMsg.type}`}>{convertMsg.text}</span>
            )}
            <button className="admin-btn admin-btn--primary" type="submit" disabled={quoting}>
              {quoting ? 'Getting quote…' : 'Get quote'}
            </button>
          </div>
        )}

        {quote && (
          <div style={{ marginTop: 16, padding: 16, border: '1px solid rgba(255,255,255,0.14)' }}>
            <p>Quote: <strong>{convertAmount} {fromAsset.toUpperCase()}</strong> → <strong>{quote.toAmount} USDT</strong></p>
            <p>Rate: {quote.ratio}</p>
            <p style={{ color: quoteSecondsLeft <= 3 ? '#e0837d' : 'inherit' }}>
              Expires in {quoteSecondsLeft}s — confirm now or it will be discarded.
            </p>
            <div className="admin-form-actions">
              <button
                type="button"
                className="admin-btn admin-btn--ghost"
                onClick={() => setQuote(null)}
                disabled={confirming}
              >
                Cancel
              </button>
              <button
                type="button"
                className="admin-btn admin-btn--primary"
                onClick={handleConfirmQuote}
                disabled={confirming || quoteSecondsLeft === 0}
              >
                {confirming ? 'Confirming…' : 'Confirm conversion'}
              </button>
            </div>
          </div>
        )}
      </form>

      {/* ── Withdraw ─────────────────────────────────────────────── */}
      <form className="admin-form" onSubmit={handleWithdraw} style={{ marginBottom: 32 }}>
        <label className="admin-label">Withdraw USDT on-chain</label>
        <div className="admin-field-row">
          <div className="admin-field">
            <label className="admin-label">Amount (USDT)</label>
            <input
              className="admin-input"
              type="number"
              min="0"
              step="0.000001"
              value={wdAmount}
              onChange={e => setWdAmount(e.target.value)}
              placeholder="500.00"
            />
          </div>
          <div className="admin-field">
            <label className="admin-label">Network</label>
            <select className="admin-input" value={wdNetwork} onChange={e => setWdNetwork(e.target.value)}>
              <option value="TRX">TRX (Tron / TRC20)</option>
              <option value="BSC">BSC</option>
              <option value="ETH">ETH</option>
              <option value="MATIC">MATIC</option>
            </select>
          </div>
        </div>
        <div className="admin-field">
          <label className="admin-label">Destination address</label>
          <input
            className="admin-input"
            value={wdAddress}
            onChange={e => setWdAddress(e.target.value)}
            placeholder="T..."
          />
        </div>
        <div className="admin-field">
          <label className="admin-label">Address tag (optional)</label>
          <input
            className="admin-input"
            value={wdTag}
            onChange={e => setWdTag(e.target.value)}
          />
        </div>
        <div className="admin-form-actions">
          {withdrawMsg && (
            <span className={`admin-status admin-status--${withdrawMsg.type}`}>{withdrawMsg.text}</span>
          )}
          <button className="admin-btn admin-btn--danger" type="submit" disabled={withdrawing}>
            {withdrawing ? 'Sending…' : 'Withdraw'}
          </button>
        </div>
      </form>

      {/* ── Recent conversions ───────────────────────────────────── */}
      <div>
        <label className="admin-label">Recent conversions</label>
        {(dashboard?.recent_conversions ?? []).length === 0 && (
          <p style={{ opacity: 0.6 }}>No conversions yet.</p>
        )}
        {(dashboard?.recent_conversions ?? []).length > 0 && (
          <div className="admin-table admin-table--treasury">
            <div className="admin-table-head">
              <span>Direction</span>
              <span>Amount</span>
              <span>Status</span>
              <span></span>
            </div>
            {dashboard.recent_conversions.map(c => (
              <div className="admin-table-row" key={c.id}>
                <span>{c.direction}</span>
                <span>
                  {c.source_amount} {c.source_currency}
                  {c.settled_amount ? ` → ${c.settled_amount} ${c.settled_currency}` : ''}
                </span>
                <span className={`admin-pill${c.status === 'CONFIRMED' ? ' admin-pill--listed' : ''}`}>
                  {c.status}
                </span>
                <button
                  className="admin-btn admin-btn--sm"
                  onClick={() => handleCheckStatus(c.id)}
                  disabled={checkingId === c.id || c.status !== 'PENDING'}
                >
                  {checkingId === c.id ? '…' : 'Check status'}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Page shell ───────────────────────────────────────────────────────────

export default function AdminPage() {
  const navigate = useNavigate();
  const [tab, setTab] = useState('create');
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    if (!isAdmin()) {
      navigate('/', { replace: true });
      return;
    }
    setChecked(true);
  }, [navigate]);

  if (!checked) return null;

  return (
    <div className="admin-page">
      <header className="admin-header">
        <div>
          <p className="admin-eyebrow">Console</p>
          <h1 className="admin-title">Admin</h1>
        </div>
        <nav className="admin-tabs">
          <button
            className={`admin-tab${tab === 'create' ? ' is-active' : ''}`}
            onClick={() => setTab('create')}
          >
            Create listing
          </button>
          <button
            className={`admin-tab${tab === 'moderate' ? ' is-active' : ''}`}
            onClick={() => setTab('moderate')}
          >
            Post moderation
          </button>
          <button
            className={`admin-tab${tab === 'treasury' ? ' is-active' : ''}`}
            onClick={() => setTab('treasury')}
          >
            Treasury
          </button>
        </nav>
      </header>

      <main className="admin-main">
        {tab === 'create' && <CreateListingTab />}
        {tab === 'moderate' && <ModerationTab />}
        {tab === 'treasury' && <TreasuryTab />}
      </main>
    </div>
  );
}