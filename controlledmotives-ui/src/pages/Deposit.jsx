import { useState, useEffect, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';

/* ─── icons ─────────────────────────────────────────────────────────────── */
const ChevronLeft = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="15 18 9 12 15 6" />
  </svg>
);
const RefreshIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="23 4 23 10 17 10" /><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
  </svg>
);
const BinanceIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
    <path d="M12 0L7.5 4.5 12 9l4.5-4.5L12 0zM3 9l-3 3 3 3 3-3-3-3zm18 0l-3 3 3 3 3-3-3-3zM7.5 13.5L12 18l4.5-4.5L12 9l-4.5 4.5zM12 15l-4.5 4.5L12 24l4.5-4.5L12 15z"/>
  </svg>
);
const QrIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/>
    <rect x="14" y="14" width="3" height="3"/><line x1="17" y1="14" x2="21" y2="14"/><line x1="21" y1="14" x2="21" y2="18"/><line x1="17" y1="18" x2="21" y2="18"/>
  </svg>
);
const CheckCircle = () => (
  <svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
    <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
  </svg>
);
const ClockIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>
  </svg>
);

/* ─── helpers ────────────────────────────────────────────────────────────── */
function fmtUSD(n) {
  if (n == null) return '—';
  return new Intl.NumberFormat('en-US', {
    style: 'currency', currency: 'USD',
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  }).format(parseFloat(n));
}

function fmtCountdown(ms) {
  if (ms <= 0) return '00:00';
  const totalSec = Math.floor(ms / 1000);
  const m = Math.floor(totalSec / 60).toString().padStart(2, '0');
  const s = (totalSec % 60).toString().padStart(2, '0');
  return `${m}:${s}`;
}

/* ─── Step bar ───────────────────────────────────────────────────────────── */
const STEPS = ['Amount', 'Pay', 'Done'];

function StepBar({ current }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', marginBottom: 28 }}>
      {STEPS.map((label, i) => {
        const done   = i < current;
        const active = i === current;
        return (
          <div key={label} style={{ display: 'flex', alignItems: 'center', flex: i < STEPS.length - 1 ? 1 : 'none' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4, flexShrink: 0 }}>
              <div style={{
                width: 26, height: 26, borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: 11, fontWeight: 600,
                background: done ? '#2e9e5b' : active ? '#111' : 'var(--off-white, #fafafa)',
                color: done || active ? '#fff' : 'var(--text-muted, #8e8e8e)',
                border: !done && !active ? '1px solid var(--light-grey, #dbdbdb)' : 'none',
                transition: 'all .2s',
              }}>
                {done ? '✓' : i + 1}
              </div>
              <span style={{
                fontSize: 9, fontWeight: 600, letterSpacing: '.06em',
                textTransform: 'uppercase', whiteSpace: 'nowrap',
                color: active ? 'var(--text-dark, #111)' : 'var(--text-muted, #8e8e8e)',
              }}>{label}</span>
            </div>
            {i < STEPS.length - 1 && (
              <div style={{
                flex: 1, height: 1, margin: '0 4px 16px',
                background: done ? '#2e9e5b' : 'var(--light-grey, #dbdbdb)',
                transition: 'background .3s',
              }} />
            )}
          </div>
        );
      })}
    </div>
  );
}

/* ─── QR Code display ────────────────────────────────────────────────────── */
function QRDisplay({ qrLink, qrContent, amount, expireTime, onExpired }) {
  const [timeLeft, setTimeLeft] = useState(0);

  useEffect(() => {
    if (!expireTime) return;
    const update = () => {
      const left = expireTime - Date.now();
      setTimeLeft(Math.max(0, left));
      if (left <= 0 && onExpired) onExpired();
    };
    update();
    const t = setInterval(update, 1000);
    return () => clearInterval(t);
  }, [expireTime, onExpired]);

  const expired = timeLeft <= 0 && expireTime;
  const urgent  = timeLeft < 60000 && timeLeft > 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>

      {/* QR frame */}
      <div style={{
        position: 'relative',
        padding: 16,
        background: '#fff',
        borderRadius: 16,
        border: '1px solid var(--light-grey, #dbdbdb)',
        boxShadow: '0 4px 24px rgba(0,0,0,0.06)',
      }}>
        {/* Binance badge */}
        <div style={{
          position: 'absolute', top: -12, left: '50%', transform: 'translateX(-50%)',
          background: '#F0B90B', color: '#111', fontSize: 10, fontWeight: 700,
          padding: '3px 10px', borderRadius: 20,
          display: 'flex', alignItems: 'center', gap: 5,
          letterSpacing: '.04em', textTransform: 'uppercase',
          whiteSpace: 'nowrap',
        }}>
          <BinanceIcon /> Binance Pay
        </div>

        {expired ? (
          <div style={{
            width: 200, height: 200,
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
            gap: 8, color: 'var(--text-muted, #8e8e8e)', fontSize: 13,
          }}>
            <span style={{ fontSize: 32 }}>⏱</span>
            <span>QR expired</span>
          </div>
        ) : qrLink ? (
          <img
            src={qrLink}
            alt="Binance Pay QR code"
            style={{ width: 200, height: 200, display: 'block', borderRadius: 8 }}
            onError={e => { e.target.style.display = 'none'; }}
          />
        ) : (
          /* Fallback: show QR content as text if image fails */
          <div style={{
            width: 200, height: 200,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: '#f5f5f5', borderRadius: 8,
            fontSize: 10, color: '#8e8e8e', textAlign: 'center', padding: 12,
            wordBreak: 'break-all',
          }}>
            <QrIcon />
          </div>
        )}

        {/* Amount badge */}
        <div style={{
          marginTop: 12, textAlign: 'center',
          fontSize: 18, fontWeight: 700, color: 'var(--text-dark, #111)',
        }}>
          {fmtUSD(amount)} <span style={{ fontSize: 12, fontWeight: 400, color: 'var(--text-muted, #8e8e8e)' }}>USDT</span>
        </div>
      </div>

      {/* Countdown */}
      {expireTime > 0 && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: 6,
          fontSize: 13, color: urgent ? '#c0392b' : 'var(--text-muted, #8e8e8e)',
          fontWeight: urgent ? 600 : 400,
          transition: 'color .3s',
        }}>
          <ClockIcon />
          {expired ? 'Expired' : `Expires in ${fmtCountdown(timeLeft)}`}
        </div>
      )}

      {/* Instructions */}
      <div style={{
        width: '100%', padding: '12px 14px', borderRadius: 10,
        background: '#fffbea', border: '1px solid #f0e68c',
        fontSize: 12, color: '#7a6a00', lineHeight: 1.6,
      }}>
        <strong>How to pay:</strong>
        <ol style={{ margin: '6px 0 0', paddingLeft: 16 }}>
          <li>Open your Binance app</li>
          <li>Tap <strong>Pay</strong> → <strong>Scan</strong></li>
          <li>Scan this QR code</li>
          <li>Confirm the payment</li>
        </ol>
      </div>
    </div>
  );
}

/* ─── Polling indicator ──────────────────────────────────────────────────── */
function PollingDots() {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6, justifyContent: 'center', color: 'var(--text-muted, #8e8e8e)', fontSize: 12 }}>
      <span style={{ animation: 'wl-spin 1s linear infinite', display: 'inline-block', width: 12, height: 12, border: '2px solid #dbdbdb', borderTopColor: '#8e8e8e', borderRadius: '50%' }} />
      Waiting for payment…
    </div>
  );
}

/* ─── Main component ─────────────────────────────────────────────────────── */
export default function Deposit() {
  const navigate = useNavigate();

  /* step: 0=amount, 1=qr/pay, 2=success */
  const [step, setStep] = useState(0);

  /* Step 0 */
  const [amountInput, setAmountInput] = useState('');
  const [amountError, setAmountError] = useState('');
  const [creating,    setCreating]    = useState(false);
  const [createError, setCreateError] = useState('');

  /* Step 1 — order data */
  const [order,    setOrder]    = useState(null);
  const [expired,  setExpired]  = useState(false);

  /* Step 2 — result */
  const [paidAmount, setPaidAmount] = useState(null);

  /* Polling */
  const pollRef    = useRef(null);
  const pollCount  = useRef(0);
  const POLL_MS    = 3000;
  const MAX_POLLS  = 200; // ~10 min

  /* ── auth check ── */
  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) navigate('/login');
  }, [navigate]);

  /* ── polling ── */
  useEffect(() => {
    if (step !== 1 || !order?.prepay_id || expired) return;

    const poll = async () => {
      try {
        const res = await api.depositStatus(order.prepay_id);
        if (res.status === 'PAID' && res.credited) {
          clearInterval(pollRef.current);
          setPaidAmount(res.amount_usd);
          setStep(2);
        }
        pollCount.current += 1;
        if (pollCount.current >= MAX_POLLS) {
          clearInterval(pollRef.current);
        }
      } catch {}
    };

    pollRef.current = setInterval(poll, POLL_MS);
    poll(); // immediate first check
    return () => clearInterval(pollRef.current);
  }, [step, order, expired]);

  /* ── cleanup on unmount ── */
  useEffect(() => () => clearInterval(pollRef.current), []);

  /* ── handlers ── */
  const validateAmount = () => {
    const parsed = parseFloat(amountInput);
    if (!amountInput || parsed <= 0) { setAmountError('Please enter a valid amount.'); return false; }
    if (parsed < 1) { setAmountError('Minimum deposit is $1.00.'); return false; }
    if (parsed > 10000) { setAmountError('Maximum deposit is $10,000.'); return false; }
    setAmountError(''); return true;
  };

  const handleCreate = async () => {
    if (!validateAmount()) return;
    setCreating(true);
    setCreateError('');
    try {
      const res = await api.createDeposit({ amount_usd: amountInput });
      setOrder(res);
      setExpired(false);
      pollCount.current = 0;
      setStep(1);
    } catch (e) {
      setCreateError(e?.message || 'Failed to create order. Try again.');
    } finally {
      setCreating(false);
    }
  };

  const handleNewOrder = () => {
    clearInterval(pollRef.current);
    setOrder(null);
    setExpired(false);
    setAmountInput('');
    setAmountError('');
    setCreateError('');
    setStep(0);
  };

  const handleExpired = () => {
    setExpired(true);
    clearInterval(pollRef.current);
  };

  /* ── render ── */
  return (
    <div className="wl-page" style={{ maxWidth: 540 }}>

      {/* Nav */}
      {step < 2 && (
        <div className="wl-nav">
          {step === 0
            ? <Link to="/wallet" className="wl-nav__back"><ChevronLeft /></Link>
            : <button className="wl-nav__back" onClick={handleNewOrder}><ChevronLeft /></button>
          }
          <h1 className="wl-nav__title">Deposit</h1>
        </div>
      )}

      {step < 2 && <StepBar current={step} />}

      {/* ══════ STEP 0 — Amount ══════ */}
      {step === 0 && (
        <div className="wl-form">

          {/* Info card */}
          <div style={{
            padding: '14px 16px', borderRadius: 10,
            background: '#fffbea', border: '1px solid #f0e68c',
            display: 'flex', gap: 12, alignItems: 'flex-start',
          }}>
            <div style={{
              width: 32, height: 32, borderRadius: 8,
              background: '#F0B90B',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              color: '#111', flexShrink: 0,
            }}>
              <BinanceIcon />
            </div>
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-dark, #111)', marginBottom: 3 }}>
                Pay with Binance Pay
              </div>
              <div style={{ fontSize: 12, color: '#7a6a00', lineHeight: 1.5 }}>
                Scan a QR code with the Binance app to deposit USDT instantly. Near-zero fees.
              </div>
            </div>
          </div>

          {/* Amount input */}
          <div className="wl-field">
            <label className="wl-field__label" htmlFor="dep-amount">
              Amount <span className="wl-field__optional">(USD)</span>
            </label>
            <div className="wl-amount-wrap">
              <input
                id="dep-amount"
                className={`wl-input wl-input--amount${amountError ? ' wl-input--error' : ''}`}
                type="number"
                min="1"
                step="any"
                placeholder="0.00"
                value={amountInput}
                onChange={e => { setAmountInput(e.target.value); setAmountError(''); setCreateError(''); }}
                onBlur={validateAmount}
                autoComplete="off"
              />
            </div>
            {amountError && <span className="wl-field__hint wl-field__hint--error">{amountError}</span>}
          </div>

          {/* Quick amounts */}
          <div style={{ display: 'flex', gap: 8 }}>
            {['10', '25', '50', '100'].map(amt => (
              <button
                key={amt}
                className="wl-action-btn wl-action-btn--ghost"
                style={{ flex: 1, justifyContent: 'center', padding: '8px 0', fontSize: 13 }}
                onClick={() => { setAmountInput(amt); setAmountError(''); setCreateError(''); }}
              >
                ${amt}
              </button>
            ))}
          </div>

          {createError && <div className="wl-error">{createError}</div>}

          <button
            className="wl-submit-btn"
            onClick={handleCreate}
            disabled={creating || !amountInput}
          >
            {creating
              ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                  <span style={{ width: 14, height: 14, border: '2px solid rgba(255,255,255,.4)', borderTopColor: '#fff', borderRadius: '50%', display: 'inline-block', animation: 'wl-spin .6s linear infinite' }} />
                  Generating QR…
                </span>
              : 'Generate QR code'
            }
          </button>

          {/* Fee note */}
          <p style={{ fontSize: 11, color: 'var(--text-muted, #8e8e8e)', textAlign: 'center', margin: 0, lineHeight: 1.5 }}>
            Binance Pay charges ~0% on crypto transfers. Your balance is credited in USD at the current USDT rate.
          </p>
        </div>
      )}

      {/* ══════ STEP 1 — QR / Pay ══════ */}
      {step === 1 && order && (
        <div className="wl-form">

          {/* Amount summary */}
          <div style={{
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            padding: '12px 14px', borderRadius: 8,
            background: '#f0faf4', border: '1px solid #b7e4c7', fontSize: 14,
            marginBottom: 20,
          }}>
            <span style={{ color: 'var(--text-muted, #8e8e8e)' }}>Depositing</span>
            <strong style={{ color: 'var(--text-dark, #111)' }}>{fmtUSD(order.amount_usd)}</strong>
          </div>

          <QRDisplay
            qrLink={order.qr_link}
            qrContent={order.qr_content}
            amount={order.amount_usd}
            expireTime={order.expire_time}
            onExpired={handleExpired}
          />

          <div style={{ marginTop: 20 }}>
            <PollingDots />
          </div>

          {expired && (
            <div style={{ marginTop: 16 }}>
              <div className="wl-error" style={{ marginBottom: 12 }}>
                This QR code has expired. Please generate a new one.
              </div>
              <button
                className="wl-action-btn wl-action-btn--ghost"
                style={{ width: '100%', justifyContent: 'center', gap: 6 }}
                onClick={handleNewOrder}
              >
                <RefreshIcon /> Generate new QR
              </button>
            </div>
          )}

          {!expired && (
            <button
              className="wl-action-btn wl-action-btn--ghost"
              style={{ width: '100%', justifyContent: 'center', marginTop: 12 }}
              onClick={handleNewOrder}
            >
              Cancel
            </button>
          )}
        </div>
      )}

      {/* ══════ STEP 2 — Success ══════ */}
      {step === 2 && (
        <div className="wl-page wl-page--centered" style={{ paddingTop: 0 }}>
          <div className="wl-success">

            <div
              className="wl-success__icon"
              style={{
                color: '#2e9e5b',
                animation: 'wl-pop .3s cubic-bezier(.34,1.56,.64,1)',
              }}
            >
              <CheckCircle />
            </div>

            <h2 className="wl-success__title">Deposit received!</h2>

            <p className="wl-success__body">
              <strong>{fmtUSD(paidAmount)}</strong><br />
              has been added to your USD balance
            </p>

            <p className="wl-success__sub">
              ⚡ Available instantly for transfers and withdrawals
            </p>

            <div className="wl-success__actions" style={{ marginTop: 20 }}>
              <Link to="/wallet" className="wl-submit-btn" style={{ textAlign: 'center' }}>
                Back to wallet
              </Link>
              <button
                className="wl-action-btn wl-action-btn--ghost"
                style={{ justifyContent: 'center' }}
                onClick={handleNewOrder}
              >
                Deposit more
              </button>
            </div>

          </div>
        </div>
      )}

    </div>
  );
}