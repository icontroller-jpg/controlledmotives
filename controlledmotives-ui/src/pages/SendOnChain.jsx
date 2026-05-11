/**
 * SendOnchain.jsx
 * ---------------
 * Multi-step on-chain ETH withdrawal flow.
 *
 * Steps:
 *   1. AMOUNT   — enter ETH amount + to_address
 *   2. OTP      — request & enter email verification code
 *   3. CONFIRM  — review summary before submitting
 *   4. SUCCESS  — tx hash + Etherscan link
 *
 * Wires to:
 *   POST /api/wallet/otp/    { }              → sends email code
 *   POST /api/wallet/send/   { to_address, amount_eth, otp }
 *   GET  /api/wallet/        → to read eth_price_usd + on-chain balance
 *
 * Drop-in replacement for the /wallet/send-onchain route.
 * Uses the existing wl- design system (Wallet.css already imported globally).
 */

import { useState, useEffect, useRef, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';

/* ─── tiny icon set ────────────────────────────────────────────────────── */

const ChevronLeft = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="15 18 9 12 15 6" />
  </svg>
);

const SendIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="22" y1="2" x2="11" y2="13" /><polygon points="22 2 15 22 11 13 2 9 22 2" />
  </svg>
);

const ExternalIcon = () => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6" />
    <polyline points="15 3 21 3 21 9" /><line x1="10" y1="14" x2="21" y2="3" />
  </svg>
);

const ShieldIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
  </svg>
);

const WarnIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
    <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
  </svg>
);

/* ─── helpers ──────────────────────────────────────────────────────────── */

function fmtUSD(n) {
  if (n == null) return '—';
  return new Intl.NumberFormat('en-US', {
    style: 'currency', currency: 'USD',
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  }).format(parseFloat(n));
}

function truncateAddress(addr) {
  if (!addr) return '';
  return addr.slice(0, 6) + '…' + addr.slice(-4);
}

function isValidEthAddress(addr) {
  return /^0x[0-9a-fA-F]{40}$/.test(addr.trim());
}

const STEPS = ['Amount', 'Verify', 'Confirm', 'Done'];

/* ─── Step indicator ───────────────────────────────────────────────────── */
function StepBar({ current }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 0,
      marginBottom: 32, userSelect: 'none',
    }}>
      {STEPS.map((label, i) => {
        const done    = i < current;
        const active  = i === current;
        const future  = i > current;
        return (
          <div key={label} style={{ display: 'flex', alignItems: 'center', flex: i < STEPS.length - 1 ? 1 : 'none' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4 }}>
              <div style={{
                width: 28, height: 28, borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: 12, fontWeight: 600, flexShrink: 0,
                background: done ? '#2e9e5b' : active ? '#111' : 'var(--off-white, #fafafa)',
                color: done || active ? '#fff' : 'var(--text-muted, #8e8e8e)',
                border: future ? '1px solid var(--light-grey, #dbdbdb)' : 'none',
                transition: 'all 0.2s',
              }}>
                {done ? '✓' : i + 1}
              </div>
              <span style={{
                fontSize: 10, fontWeight: 600, letterSpacing: '0.06em',
                textTransform: 'uppercase',
                color: active ? 'var(--text-dark, #111)' : 'var(--text-muted, #8e8e8e)',
                whiteSpace: 'nowrap',
              }}>{label}</span>
            </div>
            {i < STEPS.length - 1 && (
              <div style={{
                flex: 1, height: 1, marginBottom: 18, marginLeft: 4, marginRight: 4,
                background: done ? '#2e9e5b' : 'var(--light-grey, #dbdbdb)',
                transition: 'background 0.3s',
              }} />
            )}
          </div>
        );
      })}
    </div>
  );
}

/* ─── OTP input (6 individual digit boxes) ─────────────────────────────── */
function OTPInput({ value, onChange, disabled }) {
  const inputs = useRef([]);
  const digits = (value || '').padEnd(6, '').split('').slice(0, 6);

  const handleKey = (e, idx) => {
    if (e.key === 'Backspace') {
      e.preventDefault();
      const next = digits.map((d, i) => i === idx ? '' : d).join('').replace(/\s/g, '');
      onChange(next);
      if (idx > 0) inputs.current[idx - 1]?.focus();
      return;
    }
    if (e.key === 'ArrowLeft' && idx > 0) { inputs.current[idx - 1]?.focus(); return; }
    if (e.key === 'ArrowRight' && idx < 5) { inputs.current[idx + 1]?.focus(); return; }
  };

  const handleChange = (e, idx) => {
    const raw = e.target.value.replace(/\D/g, '');
    if (!raw) return;
    const char = raw[raw.length - 1];
    const arr = digits.slice();
    arr[idx] = char;
    const joined = arr.join('').replace(/\s/g, '');
    onChange(joined);
    if (idx < 5) inputs.current[idx + 1]?.focus();
  };

  const handlePaste = (e) => {
    e.preventDefault();
    const pasted = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6);
    onChange(pasted);
    inputs.current[Math.min(pasted.length, 5)]?.focus();
  };

  return (
    <div style={{ display: 'flex', gap: 8 }}>
      {digits.map((d, i) => (
        <input
          key={i}
          ref={el => inputs.current[i] = el}
          type="text"
          inputMode="numeric"
          maxLength={1}
          value={d}
          disabled={disabled}
          onChange={e => handleChange(e, i)}
          onKeyDown={e => handleKey(e, i)}
          onPaste={handlePaste}
          style={{
            width: 44, height: 52, textAlign: 'center',
            fontSize: 22, fontWeight: 600, fontVariantNumeric: 'tabular-nums',
            border: `1px solid ${d ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
            borderRadius: 8,
            background: disabled ? '#f5f5f5' : '#fff',
            color: 'var(--text-dark, #111)',
            outline: 'none',
            fontFamily: "'SF Mono', 'Fira Mono', monospace",
            transition: 'border-color 0.15s',
          }}
        />
      ))}
    </div>
  );
}

/* ─── Main component ───────────────────────────────────────────────────── */
export default function SendOnchain() {
  const navigate = useNavigate();

  /* wallet meta */
  const [wallet, setWallet]   = useState(null);
  const [onChain, setOnChain] = useState(null);
  const [loadingWallet, setLoadingWallet] = useState(true);

  /* step */
  const [step, setStep] = useState(0);   // 0=amount 1=otp 2=confirm 3=success

  /* form state */
  const [toAddress, setToAddress]   = useState('');
  const [amountEth, setAmountEth]   = useState('');
  const [otp, setOtp]               = useState('');

  /* OTP flow */
  const [otpSent, setOtpSent]       = useState(false);
  const [otpSending, setOtpSending] = useState(false);
  const [otpCooldown, setOtpCooldown] = useState(0);

  /* submission */
  const [submitting, setSubmitting] = useState(false);
  const [txResult, setTxResult]     = useState(null);   // {tx_hash, amount_eth, to}

  /* errors */
  const [addressError, setAddressError] = useState('');
  const [amountError, setAmountError]   = useState('');
  const [otpError, setOtpError]         = useState('');
  const [submitError, setSubmitError]   = useState('');

  /* cooldown timer */
  useEffect(() => {
    if (otpCooldown <= 0) return;
    const t = setTimeout(() => setOtpCooldown(c => c - 1), 1000);
    return () => clearTimeout(t);
  }, [otpCooldown]);

  /* load wallet */
  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) { navigate('/login'); return; }

    api.getWallet()
      .then(d => {
        setWallet(d);
        setLoadingWallet(false);
        api.getOnChainBalance()
          .then(b => setOnChain(b))
          .catch(() => {});
      })
      .catch(err => {
        if (err?.message?.includes('401')) {
          localStorage.removeItem('access_token');
          navigate('/login');
        }
        setLoadingWallet(false);
      });
  }, [navigate]);

  /* ── derived ── */
  const ethPrice = parseFloat(wallet?.eth_price_usd) || 0;
  const onChainEth = parseFloat(onChain?.balance_eth) || 0;
  const parsedAmount = parseFloat(amountEth) || 0;
  const usdEquiv = parsedAmount && ethPrice ? parsedAmount * ethPrice : null;

  /* gas estimate (static 0.000042 ETH ≈ 21000 gas × 2 gwei) */
  const GAS_ETH = 0.000042;
  const maxSendable = Math.max(0, onChainEth - GAS_ETH);

  /* ── validation ── */
  const validateAmount = useCallback(() => {
    if (!amountEth || parsedAmount <= 0) {
      setAmountError('Please enter a valid amount.'); return false;
    }
    if (parsedAmount > maxSendable) {
      setAmountError(`Max sendable is ${maxSendable.toFixed(6)} ETH (after estimated gas).`);
      return false;
    }
    setAmountError(''); return true;
  }, [amountEth, parsedAmount, maxSendable]);

  const validateAddress = useCallback(() => {
    if (!toAddress) { setAddressError('Address is required.'); return false; }
    if (!isValidEthAddress(toAddress)) {
      setAddressError('Not a valid Ethereum address (must start with 0x, 42 chars).');
      return false;
    }
    setAddressError(''); return true;
  }, [toAddress]);

  /* ── OTP request ── */
  const requestOTP = async () => {
    setOtpSending(true);
    setOtpError('');
    try {
      await api.post('/api/wallet/otp/', {});
      setOtpSent(true);
      setOtpCooldown(60);
    } catch (e) {
      setOtpError(e?.message || 'Failed to send code. Try again.');
    } finally {
      setOtpSending(false);
    }
  };

  /* ── step transitions ── */
  const goToVerify = () => {
    const addrOk = validateAddress();
    const amtOk  = validateAmount();
    if (!addrOk || !amtOk) return;
    setStep(1);
    requestOTP();
  };

  const goToConfirm = () => {
    if (otp.length < 6) { setOtpError('Enter your 6-digit code.'); return; }
    setOtpError('');
    setStep(2);
  };

  /* ── submit ── */
  const submit = async () => {
    setSubmitting(true);
    setSubmitError('');
    try {
      const res = await api.post('/api/wallet/send/', {
        to_address: toAddress.trim(),
        amount_eth: amountEth,
        otp: otp,
      });
      setTxResult(res);
      setStep(3);
    } catch (e) {
      const msg = e?.response?.data?.error || e?.message || 'Transaction failed.';
      setSubmitError(msg);
      /* if OTP error, bounce back */
      if (msg.toLowerCase().includes('otp') || msg.toLowerCase().includes('code')) {
        setOtpError(msg);
        setOtp('');
        setStep(1);
      }
    } finally {
      setSubmitting(false);
    }
  };

  /* ── render ── */
  if (loadingWallet) return (
    <div className="wl-page">
      <div className="wl-skel-balance" />
      <div className="wl-skel-actions" />
    </div>
  );

  return (
    <div className="wl-page" style={{ maxWidth: 560 }}>

      {/* Nav */}
      {step < 3 && (
        <div className="wl-nav">
          {step === 0 ? (
            <Link to="/wallet" className="wl-nav__back" aria-label="Back to wallet">
              <ChevronLeft />
            </Link>
          ) : (
            <button className="wl-nav__back" onClick={() => { setStep(s => s - 1); setSubmitError(''); }} aria-label="Go back">
              <ChevronLeft />
            </button>
          )}
          <h1 className="wl-nav__title">Send on-chain</h1>
        </div>
      )}

      {/* Progress bar */}
      {step < 3 && <StepBar current={step} />}

      {/* ════════ STEP 0 — Amount & Address ════════ */}
      {step === 0 && (
        <div className="wl-form">

          {/* On-chain balance */}
          <div className="wl-available">
            <span>On-chain balance:</span>
            <strong>
              {onChain ? `${onChainEth.toFixed(6)} ETH` : 'Loading…'}
            </strong>
            {ethPrice > 0 && onChain && (
              <span style={{ color: 'var(--text-muted, #8e8e8e)', fontSize: 12 }}>
                ≈ {fmtUSD(onChainEth * ethPrice)}
              </span>
            )}
            <span className="wl-available__badge wl-available__badge--onchain">Live</span>
          </div>

          {/* Recipient address */}
          <div className="wl-field">
            <label className="wl-field__label" htmlFor="to_address">
              Recipient address
            </label>
            <input
              id="to_address"
              className={`wl-input wl-input--mono${addressError ? ' wl-input--error' : ''}`}
              type="text"
              placeholder="0x…"
              value={toAddress}
              onChange={e => { setToAddress(e.target.value); setAddressError(''); }}
              onBlur={validateAddress}
              autoComplete="off"
              spellCheck={false}
            />
            {addressError && <span className="wl-field__hint wl-field__hint--error">{addressError}</span>}
          </div>

          {/* Amount */}
          <div className="wl-field">
            <label className="wl-field__label" htmlFor="amount_eth">
              Amount <span className="wl-field__optional">(ETH)</span>
            </label>
            <div className="wl-amount-wrap">
              <input
                id="amount_eth"
                className={`wl-input wl-input--amount${amountError ? ' wl-input--error' : ''}`}
                type="number"
                min="0"
                step="any"
                placeholder="0.000000"
                value={amountEth}
                onChange={e => { setAmountEth(e.target.value); setAmountError(''); }}
                onBlur={validateAmount}
                autoComplete="off"
              />
              <button
                className="wl-amount-max"
                type="button"
                onClick={() => { setAmountEth(maxSendable.toFixed(6)); setAmountError(''); }}
              >
                Max
              </button>
            </div>
            {amountError && <span className="wl-field__hint wl-field__hint--error">{amountError}</span>}
            {parsedAmount > 0 && !amountError && ethPrice > 0 && (
              <span className="wl-field__hint" style={{ color: 'var(--text-muted, #8e8e8e)' }}>
                ≈ {fmtUSD(usdEquiv)} at current price
              </span>
            )}
          </div>

          {/* Gas warning */}
          <div className="wl-warn-banner">
            <WarnIcon />
            <span>
              On-chain transactions are <strong>irreversible</strong>. Always double-check the recipient address.
              A gas reserve of ~{GAS_ETH} ETH is kept for network fees.
            </span>
          </div>

          <button
            className="wl-submit-btn"
            onClick={goToVerify}
            disabled={!toAddress || !amountEth}
          >
            Continue to verification
          </button>
        </div>
      )}

      {/* ════════ STEP 1 — OTP Verification ════════ */}
      {step === 1 && (
        <div className="wl-form">

          {/* Header card */}
          <div style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center',
            gap: 12, padding: '28px 24px', borderRadius: 12,
            border: '1px solid var(--light-grey, #dbdbdb)',
            background: '#f0f4ff', marginBottom: 4, textAlign: 'center',
          }}>
            <div style={{
              width: 48, height: 48, borderRadius: '50%',
              background: '#e8eeff', border: '2px solid #b4c6f5',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              color: '#3452cc',
            }}>
              <ShieldIcon />
            </div>
            <div>
              <div style={{ fontWeight: 600, fontSize: 15, color: 'var(--text-dark, #111)' }}>
                Verification required
              </div>
              <div style={{ fontSize: 13, color: 'var(--text-muted, #8e8e8e)', marginTop: 4 }}>
                {otpSent
                  ? `We sent a 6-digit code to your email.`
                  : 'Sending verification code to your email…'}
              </div>
            </div>
          </div>

          <div className="wl-field">
            <label className="wl-field__label">Enter 6-digit code</label>
            <OTPInput
              value={otp}
              onChange={v => { setOtp(v); setOtpError(''); }}
              disabled={!otpSent}
            />
            {otpError && (
              <span className="wl-field__hint wl-field__hint--error">{otpError}</span>
            )}
          </div>

          {/* Resend */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 13, color: 'var(--text-muted, #8e8e8e)' }}>
              Didn't receive it?
            </span>
            <button
              style={{
                background: 'none', border: 'none', cursor: otpCooldown > 0 ? 'not-allowed' : 'pointer',
                fontSize: 13, fontWeight: 500, padding: 0,
                color: otpCooldown > 0 ? 'var(--text-muted, #8e8e8e)' : '#3452cc',
                fontFamily: 'inherit',
              }}
              disabled={otpCooldown > 0 || otpSending}
              onClick={requestOTP}
            >
              {otpSending ? 'Sending…' : otpCooldown > 0 ? `Resend in ${otpCooldown}s` : 'Resend code'}
            </button>
          </div>

          <button
            className="wl-submit-btn"
            onClick={goToConfirm}
            disabled={otp.length < 6 || !otpSent}
          >
            Verify & Review
          </button>
        </div>
      )}

      {/* ════════ STEP 2 — Confirm ════════ */}
      {step === 2 && (
        <div>
          <div className="wl-confirm-card">

            <div className="wl-confirm-row wl-confirm-row--large">
              <span className="wl-confirm-row__label">Sending</span>
              <div style={{ textAlign: 'right' }}>
                <div className="wl-confirm-row__value" style={{ fontSize: 26, fontWeight: 700 }}>
                  {parseFloat(amountEth).toFixed(6)} ETH
                </div>
                {usdEquiv != null && (
                  <div className="wl-confirm-row__sub">≈ {fmtUSD(usdEquiv)}</div>
                )}
              </div>
            </div>

            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">To</span>
              <span className="wl-confirm-row__value wl-confirm-row__value--mono" style={{ fontSize: 12 }}>
                {toAddress}
              </span>
            </div>

            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">Network</span>
              <span className="wl-confirm-row__value">Ethereum mainnet</span>
            </div>

            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">Estimated gas</span>
              <div style={{ textAlign: 'right' }}>
                <div className="wl-confirm-row__value">~{GAS_ETH} ETH</div>
                {ethPrice > 0 && (
                  <div className="wl-confirm-row__sub">≈ {fmtUSD(GAS_ETH * ethPrice)}</div>
                )}
              </div>
            </div>

            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">Total cost</span>
              <div style={{ textAlign: 'right' }}>
                <div className="wl-confirm-row__value wl-confirm-row__value--bold">
                  {(parsedAmount + GAS_ETH).toFixed(6)} ETH
                </div>
                {ethPrice > 0 && (
                  <div className="wl-confirm-row__sub">
                    ≈ {fmtUSD((parsedAmount + GAS_ETH) * ethPrice)}
                  </div>
                )}
              </div>
            </div>

          </div>

          {submitError && <div className="wl-error">{submitError}</div>}

          <p className="wl-gas-note">
            This transaction will be broadcast to the Ethereum network and is <strong>irreversible</strong>.
            Final gas cost is determined by the network at execution time.
          </p>

          <button
            className="wl-submit-btn wl-submit-btn--danger"
            onClick={submit}
            disabled={submitting}
          >
            {submitting
              ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                  <span style={{
                    width: 14, height: 14, border: '2px solid rgba(255,255,255,0.4)',
                    borderTopColor: '#fff', borderRadius: '50%',
                    display: 'inline-block',
                    animation: 'wl-spin 0.6s linear infinite',
                  }} />
                  Broadcasting…
                </span>
              : <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                  <SendIcon /> Confirm & Send
                </span>
            }
          </button>
        </div>
      )}

      {/* ════════ STEP 3 — Success ════════ */}
      {step === 3 && txResult && (
        <div className="wl-page wl-page--centered" style={{ paddingTop: 0 }}>
          <div className="wl-success">

            <div className="wl-success__icon wl-success__icon--onchain">
              ✓
            </div>

            <h2 className="wl-success__title">Sent!</h2>

            <p className="wl-success__body">
              <strong>{parseFloat(txResult.amount_eth || amountEth).toFixed(6)} ETH</strong><br />
              to {truncateAddress(txResult.to || toAddress)}
            </p>

            {usdEquiv != null && (
              <p className="wl-success__sub">≈ {fmtUSD(usdEquiv)} at time of send</p>
            )}

            {txResult.tx_hash && (
              <a
                href={`https://etherscan.io/tx/${txResult.tx_hash}`}
                target="_blank"
                rel="noopener noreferrer"
                className="wl-etherscan-btn"
              >
                View on Etherscan <ExternalIcon />
              </a>
            )}

            <div className="wl-success__actions" style={{ marginTop: 20 }}>
              <Link to="/wallet" className="wl-submit-btn" style={{ textAlign: 'center' }}>
                Back to wallet
              </Link>
              <Link to="/wallet/history" className="wl-action-btn wl-action-btn--ghost" style={{ justifyContent: 'center' }}>
                View history
              </Link>
            </div>

          </div>
        </div>
      )}

    </div>
  );
}