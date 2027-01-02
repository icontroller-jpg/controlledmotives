
import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { socialAdminDesk } from '../desk/api';
import './Admin.css';

// ── Access guard ─────────────────────────────────────────────────────────

function isAdmin() {
  return localStorage.getItem('is_staff') === 'true';
}

const ART_TYPES = [
  { value: 'painting', label: 'Painting' },
  { value: 'photography', label: 'Photography' },
  { value: 'sculpture', label: 'Sculpture' },
  { value: 'digital', label: 'Digital' },
  { value: 'mixed_media', label: 'Mixed media' },
  { value: 'print', label: 'Print' },
];

// ── Create Listing tab ───────────────────────────────────────────────────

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
  const [status, setStatus] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const setField = (key, value) =>
    setForm(f => ({ ...f, [key]: value }));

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

    if (form.description.trim()) {
      body.append('description', form.description.trim());
    }

    if (form.price) body.append('price', form.price);

    body.append('art_type', form.art_type);
    body.append('is_for_sale', form.is_for_sale ? 'true' : 'false');

    if (form.edition_total) {
      body.append('edition_total', form.edition_total);
    }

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

              <input
                type="file"
                accept="image/*"
                onChange={handleImage}
                hidden
              />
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
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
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
          {status === 'ok' && (
            <span className="admin-status admin-status--ok">
              Listing created
            </span>
          )}

          {status === 'error' && (
            <span className="admin-status admin-status--error">
              {errorMsg}
            </span>
          )}

          <button
            className="admin-btn admin-btn--primary"
            type="submit"
            disabled={submitting}
          >
            {submitting ? 'Creating…' : 'Create listing'}
          </button>
        </div>
      </form>
    </div>
  );
}

// ── Post Moderation tab ───────────────────────────────────────────────────

function ModerationTab() {
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [pendingIds, setPendingIds] = useState(() => new Set());
  const [filter, setFilter] = useState('all');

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

  useEffect(() => {
    load();
  }, [load]);

  const toggleListing = async (post) => {
    const nextValue = !post.is_listed;

    setPendingIds(prev => new Set(prev).add(post.id));

    setPosts(prev =>
      prev.map(p =>
        p.id === post.id ? { ...p, is_listed: nextValue } : p
      )
    );

    try {
      await api.updatePost(post.id, { is_listed: nextValue });
    } catch (err) {
      setPosts(prev =>
        prev.map(p =>
          p.id === post.id ? { ...p, is_listed: post.is_listed } : p
        )
      );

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

        <button
          className="admin-btn admin-btn--ghost"
          onClick={load}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {loading && (
        <div className="admin-table-skeleton">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="admin-row-skeleton" />
          ))}
        </div>
      )}

      {!loading && error && (
        <div className="admin-empty admin-empty--error">
          <p>{error}</p>
          <button className="admin-btn admin-btn--ghost" onClick={load}>
            Try again
          </button>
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

                  <span className="admin-post-title">
                    {post.title || 'Untitled'}
                  </span>
                </div>

                <span className="admin-post-user">
                  @{post.artist?.username || post.username || 'unknown'}
                </span>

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

function TreasuryTab() {
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [buyAmount, setBuyAmount] = useState('');
  const [buyCurrency, setBuyCurrency] = useState('USD');
  const [buyRate, setBuyRate] = useState('');
  const [buyTraderNote, setBuyTraderNote] = useState('');
  const [buyNotes, setBuyNotes] = useState('');
  const [recordingBuy, setRecordingBuy] = useState(false);
  const [buyMsg, setBuyMsg] = useState(null);

  const [wdAmount, setWdAmount] = useState('');
  const [wdAddress, setWdAddress] = useState('');
  const [wdNetwork, setWdNetwork] = useState('TRX');
  const [wdTag, setWdTag] = useState('');
  const [withdrawing, setWithdrawing] = useState(false);
  const [withdrawMsg, setWithdrawMsg] = useState(null);

  const [checkingId, setCheckingId] = useState(null);
  const [partnerInputs, setPartnerInputs] = useState({});
  const [confirmingId, setConfirmingId] = useState(null);
  const [partnerMsg, setPartnerMsg] = useState(null);

  const buyAmountUsdt =
    buyAmount && buyRate && Number(buyRate) > 0
      ? (Number(buyAmount) / Number(buyRate)).toFixed(8)
      : null;

  const loadDashboard = useCallback(() => {
    setLoading(true);
    setError(null);

    api.getTreasuryDashboard()
      .then(setDashboard)
      .catch(err => setError(err.message || 'Could not load treasury dashboard.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleRecordP2PBuy = async (e) => {
    e.preventDefault();
    setBuyMsg(null);

    if (!buyAmount || !buyRate || !buyTraderNote.trim()) {
      setBuyMsg({
        type: 'error',
        text: 'Amount, rate, and trader note are all required.',
      });
      return;
    }

    setRecordingBuy(true);

    try {
      const result = await api.recordBinanceP2PBuy({
        source_amount: buyAmount,
        source_currency: buyCurrency.trim().toUpperCase(),
        p2p_rate: buyRate,
        p2p_trader_note: buyTraderNote.trim(),
        notes: buyNotes.trim(),
      });

      setBuyMsg({
        type: 'ok',
        text: `Logged: ${result.settled_amount} USDT credited to treasury.`,
      });

      setBuyAmount('');
      setBuyRate('');
      setBuyTraderNote('');
      setBuyNotes('');
      loadDashboard();
    } catch (err) {
      setBuyMsg({
        type: 'error',
        text: err.message || 'Could not record the P2P buy.',
      });
    } finally {
      setRecordingBuy(false);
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
      setWithdrawMsg({
        type: 'error',
        text: err.message || 'Could not submit withdrawal.',
      });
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

  const handleConfirmPartner = async (id) => {
    const amount = partnerInputs[id];
    if (!amount) return;

    if (!window.confirm(
      `Confirm the partner actually credited ${amount} INR to the RazorpayX account? This unlocks it for payouts.`
    )) return;

    setConfirmingId(id);
    setPartnerMsg(null);

    try {
      await api.confirmBinancePartnerInr(id, amount);

      setPartnerInputs(prev => {
        const next = { ...prev };
        delete next[id];
        return next;
      });

      setPartnerMsg({
        type: 'ok',
        text: 'Partner INR confirmed — available for payouts.',
      });

      loadDashboard();
    } catch (err) {
      setPartnerMsg({
        type: 'error',
        text: err.message || 'Could not confirm partner INR.',
      });
    } finally {
      setConfirmingId(null);
    }
  };

  if (loading) {
    return (
      <div className="admin-panel">
        <div className="admin-table-skeleton">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="admin-row-skeleton" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="admin-panel">
        <div className="admin-empty admin-empty--error">
          <p>{error}</p>
          <button className="admin-btn admin-btn--ghost" onClick={loadDashboard}>
            Try again
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="admin-panel">

      <div className="admin-form-grid" style={{ marginBottom: 32 }}>
        <div className="admin-field">
          <label className="admin-label">Platform treasury</label>

          {(dashboard?.platform_treasury ?? []).length === 0 && (
            <p style={{ opacity: 0.6 }}>No treasury balances yet.</p>
          )}

          {(dashboard?.platform_treasury ?? []).map(t => (
            <div
              key={t.asset}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                padding: '6px 0',
              }}
            >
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

          {dashboard?.binance_live_balances &&
            Object.entries(dashboard.binance_live_balances).map(([asset, b]) => (
              <div
                key={asset}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  padding: '6px 0',
                }}
              >
                <span>{asset}</span>
                <strong>
                  {b.free}
                  {b.locked !== '0' && b.locked !== '0.00000000'
                    ? ` (+${b.locked} locked)`
                    : ''}
                </strong>
              </div>
            ))}
        </div>

        <div className="admin-field">
          <label className="admin-label">Settled INR available for payouts</label>
          <p style={{ fontSize: 24, fontWeight: 600, margin: '8px 0 0' }}>
            ₹{dashboard?.inr_available_for_payouts ?? '0.00'}
          </p>
        </div>
      </div>

      <form
        className="admin-form"
        onSubmit={handleRecordP2PBuy}
        style={{ marginBottom: 32 }}
      >
        <label className="admin-label">Log a P2P buy</label>

        <p style={{ opacity: 0.6, marginTop: -4, marginBottom: 12, fontSize: 13 }}>
          Execute the trade yourself on Binance P2P first, then record it here —
          this doesn't place a trade, it only logs the rate and credits treasury.
        </p>

        <div className="admin-field-row">
          <div className="admin-field">
            <label className="admin-label">Amount sold</label>
            <input
              className="admin-input"
              type="number"
              min="0"
              step="0.01"
              value={buyAmount}
              onChange={e => setBuyAmount(e.target.value)}
              placeholder="500.00"
            />
          </div>

          <div className="admin-field">
            <label className="admin-label">Currency</label>
            <input
              className="admin-input"
              value={buyCurrency}
              onChange={e => setBuyCurrency(e.target.value)}
              placeholder="USD"
            />
          </div>

          <div className="admin-field">
            <label className="admin-label">Rate (fiat per 1 USDT)</label>
            <input
              className="admin-input"
              type="number"
              min="0"
              step="0.00000001"
              value={buyRate}
              onChange={e => setBuyRate(e.target.value)}
              placeholder="1.00"
            />
          </div>
        </div>

        <div className="admin-field">
          <label className="admin-label">Trader / ad reference</label>
          <input
            className="admin-input"
            value={buyTraderNote}
            onChange={e => setBuyTraderNote(e.target.value)}
            placeholder="e.g. merchant username or ad ID, for your own audit trail"
          />
        </div>

        <div className="admin-field">
          <label className="admin-label">Notes (optional)</label>
          <input
            className="admin-input"
            value={buyNotes}
            onChange={e => setBuyNotes(e.target.value)}
            placeholder="e.g. which Paynow settlement batch this covers"
          />
        </div>

        {buyAmountUsdt && (
          <p style={{ opacity: 0.8, fontSize: 13 }}>
            ≈ {buyAmountUsdt} USDT
          </p>
        )}

        <div className="admin-form-actions">
          {buyMsg && (
            <span className={`admin-status admin-status--${buyMsg.type}`}>
              {buyMsg.text}
            </span>
          )}

          <button
            className="admin-btn admin-btn--primary"
            type="submit"
            disabled={recordingBuy}
          >
            {recordingBuy ? 'Logging…' : 'Log buy'}
          </button>
        </div>
      </form>

      <form
        className="admin-form"
        onSubmit={handleWithdraw}
        style={{ marginBottom: 32 }}
      >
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
            <select
              className="admin-input"
              value={wdNetwork}
              onChange={e => setWdNetwork(e.target.value)}
            >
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
            <span className={`admin-status admin-status--${withdrawMsg.type}`}>
              {withdrawMsg.text}
            </span>
          )}

          <button
            className="admin-btn admin-btn--danger"
            type="submit"
            disabled={withdrawing}
          >
            {withdrawing ? 'Sending…' : 'Withdraw'}
          </button>
        </div>
      </form>

      <div>
        <label className="admin-label">Recent conversions</label>

        {partnerMsg && (
          <p
            className={`admin-status admin-status--${partnerMsg.type}`}
            style={{ marginBottom: 8 }}
          >
            {partnerMsg.text}
          </p>
        )}

        {(dashboard?.recent_conversions ?? []).length === 0 && (
          <p style={{ opacity: 0.6 }}>No conversions yet.</p>
        )}

        {(dashboard?.recent_conversions ?? []).length > 0 && (
          <div className="admin-table admin-table--treasury">
            <div className="admin-table-head">
              <span>Direction</span>
              <span>Amount</span>
              <span>Status</span>
              <span>Actions</span>
            </div>

            {dashboard.recent_conversions.map(c => {
              const isWithdraw = c.direction === 'withdraw';
              const onChainConfirmed = c.status === 'confirmed';

              const needsPartnerConfirm =
                isWithdraw &&
                onChainConfirmed &&
                c.amount_inr_confirmed === null;

              return (
                <div className="admin-table-row" key={c.id}>
                  <span>{c.direction}</span>

                  <span>
                    {c.source_amount} {c.source_currency}
                    {c.settled_amount
                      ? ` → ${c.settled_amount} ${c.settled_currency}`
                      : ''}
                    {!isWithdraw && c.p2p_trader_note
                      ? ` (${c.p2p_trader_note}, rate ${c.p2p_rate})`
                      : ''}
                    {isWithdraw && c.amount_inr_confirmed !== null
                      ? ` — ₹${c.amount_inr_confirmed} confirmed, ₹${c.amount_inr_available} available`
                      : ''}
                  </span>

                  <span className={`admin-pill${c.status === 'confirmed' ? ' admin-pill--listed' : ''}`}>
                    {c.status}
                  </span>

                  <span style={{ display: 'flex', gap: 8 }}>
                    {isWithdraw && c.status === 'pending' && (
                      <button
                        className="admin-btn admin-btn--sm"
                        onClick={() => handleCheckStatus(c.id)}
                        disabled={checkingId === c.id}
                      >
                        {checkingId === c.id ? '…' : 'Check status'}
                      </button>
                    )}

                    {needsPartnerConfirm && (
                      <>
                        <input
                          className="admin-input"
                          style={{ width: 110 }}
                          type="number"
                          min="0"
                          step="0.01"
                          placeholder="₹ received"
                          value={partnerInputs[c.id] || ''}
                          onChange={e =>
                            setPartnerInputs(prev => ({
                              ...prev,
                              [c.id]: e.target.value,
                            }))
                          }
                        />

                        <button
                          className="admin-btn admin-btn--sm admin-btn--primary"
                          onClick={() => handleConfirmPartner(c.id)}
                          disabled={
                            confirmingId === c.id || !partnerInputs[c.id]
                          }
                        >
                          {confirmingId === c.id ? '…' : 'Confirm partner INR'}
                        </button>
                      </>
                    )}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}


// ── Invitations tab ──────────────────────────────────────────────────────

const API_BASE =
  import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';

const INVITE_STATUSES = [
  { value: 'new', label: 'New' },
  { value: 'reviewing', label: 'Reviewing' },
  { value: 'approved', label: 'Approved' },
  { value: 'declined', label: 'Declined' },
];

const DESK_ROLES = [
  { value: 'art_advisor', label: 'Independent art advisor' },
  { value: 'private_banker', label: 'Private banker' },
  { value: 'family_office', label: 'Family office manager' },
  { value: 'estate_counsel', label: 'Estate lawyer' },
  { value: 'gallery', label: 'Gallery director' },
];

async function invitationsRequest(path = '', options = {}) {
  const token =
    localStorage.getItem('access') ||
    localStorage.getItem('access_token');

  const res = await fetch(`${API_BASE}/api/invitations/${path}`, {
    ...options,
    headers: {
      ...(options.headers || {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
    },
  });

  if (res.status === 401) {
    throw new Error('Session expired. Sign in again.');
  }

  if (res.status === 403) {
    throw new Error('Staff access required.');
  }

  if (!res.ok) {
    let message = `Request failed (${res.status}).`;

    try {
      const data = await res.json();
      message =
        data.detail ||
        data.error ||
        data.message ||
        JSON.stringify(data);
    } catch {
      // Keep default message.
    }

    throw new Error(message);
  }

  return res.status === 204 ? null : res.json();
}

function getInvitationStatus(item) {
  const invitation = item.invitation;

  if (!invitation) return 'Not issued';
  if (invitation.revoked_at) return 'Revoked';
  if (invitation.redeemed_at) return 'Redeemed';

  if (
    invitation.expires_at &&
    new Date(invitation.expires_at) <= new Date()
  ) {
    return 'Expired';
  }

  return 'Active';
}

function InvitationsTab() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState('all');
  const [openId, setOpenId] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [pendingIds, setPendingIds] = useState(() => new Set());

  // Selected Advisor Desk role for each applicant.
  const [roleDrafts, setRoleDrafts] = useState({});

  const load = useCallback(() => {
    setLoading(true);
    setError(null);

    invitationsRequest()
      .then(data => {
        setItems(
          Array.isArray(data)
            ? data
            : (data?.results ?? [])
        );
      })
      .catch(err =>
        setError(err.message || 'Could not load invitations.')
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const save = async (item, patch) => {
    setPendingIds(prev => new Set(prev).add(item.id));

    try {
      const updated = await invitationsRequest(`${item.id}/`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });

      setItems(prev =>
        prev.map(p =>
          p.id === item.id ? { ...p, ...updated } : p
        )
      );

      if ('admin_notes' in patch) {
        setDrafts(prev => {
          const next = { ...prev };
          delete next[item.id];
          return next;
        });
      }

      if (patch.status === 'approved') {
        const refreshed = await invitationsRequest();

        const refreshedItems = Array.isArray(refreshed)
          ? refreshed
          : (refreshed?.results ?? []);

        setItems(refreshedItems);
      }
    } catch (err) {
      alert(err.message || 'Could not update this request.');
    } finally {
      setPendingIds(prev => {
        const next = new Set(prev);
        next.delete(item.id);
        return next;
      });
    }
  };

  const approve = item => {
    const role = roleDrafts[item.id] || 'art_advisor';
    const roleLabel =
      DESK_ROLES.find(r => r.value === role)?.label || role;

    if (
      !window.confirm(
        `Approve ${item.name} and send an Advisor Desk ${roleLabel} invitation to ${item.email}?`
      )
    ) {
      return;
    }

    save(item, {
      status: 'approved',
      desk_role: role,
    });
  };

  const countOf = status =>
    items.filter(i => i.status === status).length;

  const visible = items.filter(
    i => filter === 'all' || i.status === filter
  );

  const labelOf = status =>
    INVITE_STATUSES.find(s => s.value === status)?.label ?? status;

  return (
    <div className="admin-panel">
      <div className="admin-toolbar">
        <div className="admin-filter-group">
          {[{ value: 'all', label: 'All' }, ...INVITE_STATUSES].map(f => (
            <button
              key={f.value}
              className={`admin-filter-btn${filter === f.value ? ' is-active' : ''}`}
              onClick={() => setFilter(f.value)}
            >
              {f.label}
              {f.value === 'all'
                ? ` (${items.length})`
                : ` (${countOf(f.value)})`}
            </button>
          ))}
        </div>

        <button
          className="admin-btn admin-btn--ghost"
          onClick={load}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {loading && (
        <div className="admin-table-skeleton">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="admin-row-skeleton" />
          ))}
        </div>
      )}

      {!loading && error && (
        <div className="admin-empty admin-empty--error">
          <p>{error}</p>
          <button className="admin-btn admin-btn--ghost" onClick={load}>
            Try again
          </button>
        </div>
      )}

      {!loading && !error && visible.length === 0 && (
        <div className="admin-empty">
          <p>No invitation requests match this filter.</p>
        </div>
      )}

      {!loading && !error && visible.length > 0 && (
        <div className="admin-table">
          <div className="admin-table-head">
            <span>Request</span>
            <span>Interest</span>
            <span>Status</span>
            <span></span>
          </div>

          {visible.map(item => {
            const pending = pendingIds.has(item.id);
            const open = openId === item.id;
            const notes = drafts[item.id] ?? item.admin_notes ?? '';
            const excerpt =
              (item.interest || '').length > 80
                ? `${item.interest.slice(0, 80)}…`
                : (item.interest || '—');

            const invitationStatus = getInvitationStatus(item);

            return (
              <div key={item.id}>
                <div className="admin-table-row">
                  <div className="admin-post-cell">
                    <div
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 2,
                        minWidth: 0,
                      }}
                    >
                      <span className="admin-post-title">
                        {item.name}
                      </span>
                      <span className="admin-post-user">
                        {item.email}
                      </span>
                    </div>
                  </div>

                  <span className="admin-post-user">
                    {excerpt}
                  </span>

                  <span
                    className={`admin-pill${item.status === 'approved' ? ' admin-pill--listed' : ''}`}
                  >
                    {labelOf(item.status)}
                  </span>

                  <button
                    className="admin-btn admin-btn--sm"
                    onClick={() => setOpenId(open ? null : item.id)}
                    aria-expanded={open}
                  >
                    {open ? 'Close' : 'Review'}
                  </button>
                </div>

                {open && (
                  <div
                    style={{
                      display: 'grid',
                      gap: 16,
                      padding: '8px 0 28px',
                    }}
                  >
                    <div>
                      <label className="admin-label">Interest</label>
                      <p style={{ margin: '4px 0 0', lineHeight: 1.6 }}>
                        {item.interest}
                      </p>
                    </div>

                    <div className="admin-field-row">
                      <div className="admin-field">
                        <label className="admin-label">Looking for</label>
                        <p style={{ margin: '4px 0 0' }}>
                          {(item.artwork_types ?? []).join(', ') || '—'}
                        </p>
                      </div>

                      <div className="admin-field">
                        <label className="admin-label">
                          Approximate range
                        </label>
                        <p style={{ margin: '4px 0 0' }}>
                          {item.budget_range || '—'}
                        </p>
                      </div>

                      <div className="admin-field">
                        <label className="admin-label">Received</label>
                        <p style={{ margin: '4px 0 0' }}>
                          {item.created_at
                            ? new Date(item.created_at).toLocaleString()
                            : '—'}
                        </p>
                      </div>
                    </div>

                    {item.reviewed_by && (
                      <p style={{ margin: 0, opacity: 0.6, fontSize: 13 }}>
                        Last updated by {item.reviewed_by}
                        {item.reviewed_at
                          ? ` on ${new Date(item.reviewed_at).toLocaleString()}`
                          : ''}
                      </p>
                    )}

                    {item.status === 'approved' && (
                      <div className="admin-field">
                        <label className="admin-label">
                          Invitation status
                        </label>

                        <p style={{ margin: '4px 0' }}>
                          {invitationStatus}
                        </p>

                        {item.invitation?.expires_at && (
                          <p style={{ opacity: 0.65, fontSize: 13 }}>
                            Expires:{' '}
                            {new Date(
                              item.invitation.expires_at
                            ).toLocaleString()}
                          </p>
                        )}

                        {item.invitation?.redeemed_at && (
                          <p style={{ opacity: 0.65, fontSize: 13 }}>
                            Redeemed:{' '}
                            {new Date(
                              item.invitation.redeemed_at
                            ).toLocaleString()}
                          </p>
                        )}
                      </div>
                    )}

                    <div className="admin-field">
                      <label className="admin-label">Team notes</label>
                      <textarea
                        className="admin-input admin-textarea"
                        rows={3}
                        value={notes}
                        onChange={e =>
                          setDrafts(prev => ({
                            ...prev,
                            [item.id]: e.target.value,
                          }))
                        }
                        placeholder="For the team only. The applicant never sees this."
                      />
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        alignItems: 'center',
                        gap: 8,
                      }}
                    >
                      <button
                        className="admin-btn admin-btn--sm admin-btn--ghost"
                        onClick={() => save(item, { admin_notes: notes })}
                        disabled={
                          pending ||
                          notes === (item.admin_notes ?? '')
                        }
                      >
                        {pending ? 'Saving…' : 'Save notes'}
                      </button>

                      {item.status !== 'reviewing' &&
                        item.status !== 'approved' && (
                          <button
                            className="admin-btn admin-btn--sm"
                            onClick={() =>
                              save(item, { status: 'reviewing' })
                            }
                            disabled={pending}
                          >
                            Mark reviewing
                          </button>
                        )}

                      {item.status !== 'approved' && (
                        <>
                          <div
                            className="admin-field"
                            style={{ minWidth: 220, margin: 0 }}
                          >
                            <label className="admin-label">
                              Advisor Desk staff role
                            </label>

                            <select
                              className="admin-input"
                              value={roleDrafts[item.id] || 'art_advisor'}
                              onChange={e =>
                                setRoleDrafts(prev => ({
                                  ...prev,
                                  [item.id]: e.target.value,
                                }))
                              }
                              disabled={pending}
                            >
                              {DESK_ROLES.map(role => (
                                <option
                                  key={role.value}
                                  value={role.value}
                                >
                                  {role.label}
                                </option>
                              ))}
                            </select>
                          </div>

                          <button
                            className="admin-btn admin-btn--sm admin-btn--primary"
                            onClick={() => approve(item)}
                            disabled={pending}
                          >
                            {pending
                              ? 'Generating…'
                              : 'Generate staff invitation'}
                          </button>
                        </>
                      )}

                      {item.status !== 'declined' &&
                        item.status !== 'approved' && (
                          <button
                            className="admin-btn admin-btn--sm admin-btn--danger"
                            onClick={() =>
                              save(item, { status: 'declined' })
                            }
                            disabled={pending}
                          >
                            Decline
                          </button>
                        )}
                    </div>

                    {item.status !== 'approved' && (
                      <p style={{ opacity: 0.6, fontSize: 12, margin: 0 }}>
                        Approval sends a seven-day Advisor Desk staff
                        invitation. Clients should receive room-specific
                        viewing access separately.
                      </p>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── Advisor Desk membership verification ────────────────────────────────

const MEMBER_STATUS = {
  pending: 'Awaiting verification',
  verified: 'Verified',
  suspended: 'Suspended',
};

function MembershipVerificationTab() {
  const [members, setMembers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('pending');
  const [pendingIds, setPendingIds] = useState(() => new Set());

  const load = useCallback(async () => {
    setLoading(true);
    setError('');

    try {
      const data = await socialAdminDesk('admin/overview/');
      setMembers(data.members || []);
    } catch (err) {
      setError(err.message || 'Could not load Advisor Desk members.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const updateStatus = async (member, status) => {
    const action = status === 'verified' ? 'verify' : 'suspend';

    if (!window.confirm(
      `${action === 'verify' ? 'Verify' : 'Suspend'} ${member.full_name} (${member.email})?`
    )) {
      return;
    }

    setPendingIds(prev => new Set(prev).add(member.id));

    try {
      await socialAdminDesk(`admin/members/${member.id}/status/`, {
        method: 'POST',
        body: { status },
      });

      await load();
    } catch (err) {
      alert(err.message || `Could not ${action} this member.`);
    } finally {
      setPendingIds(prev => {
        const next = new Set(prev);
        next.delete(member.id);
        return next;
      });
    }
  };

  const visible = members.filter(member =>
    filter === 'all' || member.status === filter
  );

  const count = status =>
    members.filter(member => member.status === status).length;

  return (
    <div className="admin-panel">
      <div className="admin-toolbar">
        <div className="admin-filter-group">
          {[
            { value: 'pending', label: 'Awaiting verification' },
            { value: 'verified', label: 'Verified' },
            { value: 'suspended', label: 'Suspended' },
            { value: 'all', label: 'All members' },
          ].map(option => (
            <button
              key={option.value}
              className={`admin-filter-btn${filter === option.value ? ' is-active' : ''}`}
              onClick={() => setFilter(option.value)}
            >
              {option.label}
              {' '}
              ({option.value === 'all'
                ? members.length
                : count(option.value)})
            </button>
          ))}
        </div>

        <button
          className="admin-btn admin-btn--ghost"
          onClick={load}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {loading && (
        <div className="admin-table-skeleton">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="admin-row-skeleton" />
          ))}
        </div>
      )}

      {!loading && error && (
        <div className="admin-empty admin-empty--error">
          <p>{error}</p>
          <button className="admin-btn admin-btn--ghost" onClick={load}>
            Try again
          </button>
        </div>
      )}

      {!loading && !error && visible.length === 0 && (
        <div className="admin-empty">
          <p>No members in this category.</p>
        </div>
      )}

      {!loading && !error && visible.length > 0 && (
        <div className="admin-table">
          <div className="admin-table-head">
            <span>Member</span>
            <span>Firm</span>
            <span>Status</span>
            <span>Actions</span>
          </div>

          {visible.map(member => {
            const busy = pendingIds.has(member.id);

            return (
              <div className="admin-table-row" key={member.id}>
                <div className="admin-post-cell">
                  <div style={{
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 3,
                    minWidth: 0,
                  }}>
                    <strong className="admin-post-title">
                      {member.full_name || 'Unnamed member'}
                    </strong>
                    <span className="admin-post-user">
                      {member.email}
                    </span>
                    <span className="admin-post-user">
                      {member.role || '—'}
                    </span>
                  </div>
                </div>

                <span className="admin-post-user">
                  {member.firm || '—'}
                </span>

                <span className={`admin-pill${member.status === 'verified' ? ' admin-pill--listed' : ''}`}>
                  {MEMBER_STATUS[member.status] || member.status}
                </span>

                <div style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: 6,
                }}>
                  {member.status !== 'verified' && (
                    <button
                      className="admin-btn admin-btn--sm admin-btn--primary"
                      onClick={() => updateStatus(member, 'verified')}
                      disabled={busy}
                    >
                      {busy ? 'Updating…' : 'Verify'}
                    </button>
                  )}

                  {member.status === 'verified' && !member.is_operator && (
                    <button
                      className="admin-btn admin-btn--sm admin-btn--danger"
                      onClick={() => updateStatus(member, 'suspended')}
                      disabled={busy}
                    >
                      {busy ? 'Updating…' : 'Suspend'}
                    </button>
                  )}
                </div>

                {member.verified_at && (
                  <span className="admin-post-user">
                    Verified: {new Date(member.verified_at).toLocaleString()}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      )}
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

  const tabs = [
    ['create', 'Create listing'],
    ['moderate', 'Post moderation'],
    ['treasury', 'Treasury'],
    ['invitations', 'Invitations'],
    ['verification', 'Membership verification'],
  ];

  return (
    <div className="admin-page">
      <header className="admin-header">
        <div>
          <p className="admin-eyebrow">Console</p>
          <h1 className="admin-title">Admin</h1>
        </div>

        <nav className="admin-tabs">
          {tabs.map(([value, label]) => (
            <button
              key={value}
              className={`admin-tab${tab === value ? ' is-active' : ''}`}
              onClick={() => setTab(value)}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="admin-main">
        {tab === 'create' && <CreateListingTab />}
        {tab === 'moderate' && <ModerationTab />}
        {tab === 'treasury' && <TreasuryTab />}
        {tab === 'invitations' && <InvitationsTab />}
        {tab === 'verification' && <MembershipVerificationTab />}
      </main>
    </div>
  );
}