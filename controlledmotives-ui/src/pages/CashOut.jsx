import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { loadStripe } from '@stripe/stripe-js';
import {
  Elements,
  CardElement,
  useStripe,
  useElements,
} from '@stripe/react-stripe-js';
import { api } from '../api';

/* ─── icons ─────────────────────────────────────────────────────────────── */
const ChevronLeft = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="15 18 9 12 15 6" />
  </svg>
);
const CheckIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="20 6 9 17 4 12" />
  </svg>
);
const CardIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="1" y="4" width="22" height="16" rx="2" /><line x1="1" y1="10" x2="23" y2="10" />
  </svg>
);
const BankIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="3" y1="21" x2="21" y2="21" /><line x1="3" y1="10" x2="21" y2="10" />
    <polyline points="5 6 12 3 19 6" /><line x1="4" y1="10" x2="4" y2="21" /><line x1="20" y1="10" x2="20" y2="21" />
    <line x1="8" y1="14" x2="8" y2="17" /><line x1="12" y1="14" x2="12" y2="17" /><line x1="16" y1="14" x2="16" y2="17" />
  </svg>
);
const PlusIcon = () => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);
const TrashIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="3 6 5 6 21 6" /><path d="M19 6l-1 14H6L5 6" /><path d="M10 11v6M14 11v6" /><path d="M9 6V4h6v2" />
  </svg>
);
const ZapIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
  </svg>
);
const ClockIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" />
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

const BRAND_LABELS = {
  visa: 'Visa', mastercard: 'Mastercard', amex: 'Amex',
  discover: 'Discover', unionpay: 'UnionPay',
};

function CardPill({ card, selected, onClick, onDelete, deleting }) {
  return (
    <div
      onClick={onClick}
      style={{
        display: 'flex', alignItems: 'center', gap: 12,
        padding: '14px 16px',
        border: `1px solid ${selected ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
        borderRadius: 10,
        background: selected ? '#fafafa' : '#fff',
        cursor: 'pointer',
        transition: 'all 0.15s',
        position: 'relative',
      }}
    >
      <div style={{
        width: 42, height: 28, borderRadius: 4,
        background: card.brand === 'visa' ? '#1a1f71'
          : card.brand === 'mastercard' ? '#eb001b'
          : '#333',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        flexShrink: 0,
      }}>
        <span style={{ color: '#fff', fontSize: 9, fontWeight: 700, letterSpacing: '.04em' }}>
          {(BRAND_LABELS[card.brand] || card.brand || 'CARD').toUpperCase()}
        </span>
      </div>

      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 14, fontWeight: 500, color: 'var(--text-dark, #111)' }}>
          •••• {card.last4}
        </div>
        <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)' }}>
          Expires {card.exp_month}/{String(card.exp_year).slice(-2)}
          {card.supports_instant && (
            <span style={{
              marginLeft: 8, fontSize: 10, fontWeight: 600,
              padding: '1px 5px', borderRadius: 4,
              background: '#e8eeff', color: '#3452cc',
              letterSpacing: '.04em', textTransform: 'uppercase',
            }}>Instant OK</span>
          )}
        </div>
      </div>

      <div style={{
        width: 20, height: 20, borderRadius: '50%', flexShrink: 0,
        border: `2px solid ${selected ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
        background: selected ? '#111' : 'transparent',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: '#fff',
      }}>
        {selected && <CheckIcon />}
      </div>

      <button
        onClick={e => { e.stopPropagation(); onDelete(card.id); }}
        disabled={deleting === card.id}
        style={{
          position: 'absolute', top: 8, right: 8,
          background: 'none', border: 'none', cursor: 'pointer',
          color: 'var(--text-muted, #8e8e8e)', padding: 4, borderRadius: 4,
          opacity: deleting === card.id ? 0.4 : 1,
          transition: 'color 0.15s',
        }}
        title="Remove card"
      >
        <TrashIcon />
      </button>
    </div>
  );
}

/* ─── Bank / UPI pill + add-form ─────────────────────────────────────────── */
function BankAccountPill({ account, selected, onClick, onDelete, deleting }) {
  const isUpi = account.account_type === 'upi';
  const label = isUpi ? account.vpa : `•••• ${account.account_number_last4}`;
  const sub   = isUpi ? 'UPI' : `IFSC ${account.ifsc}`;
  return (
    <div
      onClick={onClick}
      style={{
        display: 'flex', alignItems: 'center', gap: 12,
        padding: '14px 16px',
        border: `1px solid ${selected ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
        borderRadius: 10,
        background: selected ? '#fafafa' : '#fff',
        cursor: 'pointer',
        transition: 'all 0.15s',
        position: 'relative',
      }}
    >
      <div style={{
        width: 36, height: 36, borderRadius: 8, background: '#f0f0f0',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: 'var(--text-muted, #8e8e8e)', flexShrink: 0,
      }}>
        <BankIcon />
      </div>

      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 14, fontWeight: 500, color: 'var(--text-dark, #111)' }}>
          {label}
        </div>
        <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)' }}>
          {sub}
        </div>
      </div>

      <div style={{
        width: 20, height: 20, borderRadius: '50%', flexShrink: 0,
        border: `2px solid ${selected ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
        background: selected ? '#111' : 'transparent',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: '#fff',
      }}>
        {selected && <CheckIcon />}
      </div>

      <button
        onClick={e => { e.stopPropagation(); onDelete(account.id); }}
        disabled={deleting === account.id}
        style={{
          position: 'absolute', top: 8, right: 8,
          background: 'none', border: 'none', cursor: 'pointer',
          color: 'var(--text-muted, #8e8e8e)', padding: 4, borderRadius: 4,
          opacity: deleting === account.id ? 0.4 : 1,
          transition: 'color 0.15s',
        }}
        title="Remove account"
      >
        <TrashIcon />
      </button>
    </div>
  );
}

function AddBankAccountForm({ onSuccess, onCancel }) {
  const [subType, setSubType] = useState('bank'); // 'bank' | 'upi'
  const [holder,  setHolder]  = useState('');
  const [acctNum, setAcctNum] = useState('');
  const [ifsc,    setIfsc]    = useState('');
  const [vpa,     setVpa]     = useState('');
  const [saving,  setSaving]  = useState(false);
  const [error,   setError]   = useState('');

  const handleSave = async () => {
    setSaving(true);
    setError('');
    try {
      const body = subType === 'bank'
        ? { account_type: 'bank', account_holder_name: holder, account_number: acctNum, ifsc }
        : { account_type: 'upi', vpa };
      const account = await api.addPayoutBankAccount(body);
      onSuccess(account);
    } catch (e) {
      setError(e?.message || 'Failed to save account. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{ display: 'flex', gap: 8 }}>
        {[
          { key: 'bank', label: 'Bank account' },
          { key: 'upi',  label: 'UPI' },
        ].map(opt => (
          <button
            key={opt.key}
            type="button"
            onClick={() => setSubType(opt.key)}
            className="wl-action-btn"
            style={{
              flex: 1, justifyContent: 'center',
              background: subType === opt.key ? '#111' : '#fff',
              color: subType === opt.key ? '#fff' : 'var(--text-dark, #111)',
            }}
          >
            {opt.label}
          </button>
        ))}
      </div>

      {subType === 'bank' ? (
        <>
          <input
            className="wl-input"
            placeholder="Account holder name"
            value={holder}
            onChange={e => setHolder(e.target.value)}
            autoComplete="off"
          />
          <input
            className="wl-input"
            placeholder="Account number"
            value={acctNum}
            onChange={e => setAcctNum(e.target.value)}
            autoComplete="off"
          />
          <input
            className="wl-input"
            placeholder="IFSC code"
            value={ifsc}
            onChange={e => setIfsc(e.target.value.toUpperCase())}
            autoComplete="off"
          />
        </>
      ) : (
        <input
          className="wl-input"
          placeholder="UPI ID (e.g. name@okhdfcbank)"
          value={vpa}
          onChange={e => setVpa(e.target.value)}
          autoComplete="off"
        />
      )}

      {error && <div className="wl-error">{error}</div>}

      <div style={{ display: 'flex', gap: 8 }}>
        <button
          className="wl-submit-btn"
          style={{ flex: 1, padding: '11px 0' }}
          onClick={handleSave}
          disabled={saving}
        >
          {saving
            ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                <span style={{ width: 14, height: 14, border: '2px solid rgba(255,255,255,.4)', borderTopColor: '#fff', borderRadius: '50%', display: 'inline-block', animation: 'wl-spin .6s linear infinite' }} />
                Saving…
              </span>
            : 'Save account'
          }
        </button>
        <button className="wl-action-btn wl-action-btn--ghost" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>

      <p style={{ fontSize: 11, color: 'var(--text-muted, #8e8e8e)', margin: 0, lineHeight: 1.5 }}>
        Bank and UPI details are sent directly to RazorpayX to create a payout destination. We only store your account's last 4 digits.
      </p>
    </div>
  );
}

/* ─── Stripe card collector ──────────────────────────────────────────────── */
const CARD_ELEMENT_OPTS = {
  style: {
    base: {
      fontSize: '15px',
      fontFamily: '-apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif',
      color: '#111',
      '::placeholder': { color: '#8e8e8e' },
    },
    invalid: { color: '#c0392b' },
  },
};

function AddCardForm({ onSuccess, onCancel }) {
  const stripe   = useStripe();
  const elements = useElements();
  const [saving, setSaving] = useState(false);
  const [error,  setError]  = useState('');

  const handleSave = async () => {
    if (!stripe || !elements) return;
    setSaving(true);
    setError('');
    try {
      const { client_secret } = await api.getPayoutSetupIntent();
      const result = await stripe.confirmCardSetup(client_secret, {
        payment_method: { card: elements.getElement(CardElement) },
      });
      if (result.error) { setError(result.error.message); return; }
      const pm_id = result.setupIntent.payment_method;
      const card  = await api.attachPayoutCard({ payment_method_id: pm_id });
      onSuccess(card);
    } catch (e) {
      setError(e?.message || 'Failed to save card. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{
        padding: '12px 14px',
        border: '1px solid var(--light-grey, #dbdbdb)',
        borderRadius: 8, background: '#fff',
      }}>
        <CardElement options={CARD_ELEMENT_OPTS} />
      </div>

      {error && <div className="wl-error">{error}</div>}

      <div style={{ display: 'flex', gap: 8 }}>
        <button
          className="wl-submit-btn"
          style={{ flex: 1, padding: '11px 0' }}
          onClick={handleSave}
          disabled={saving || !stripe}
        >
          {saving
            ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                <span style={{ width: 14, height: 14, border: '2px solid rgba(255,255,255,.4)', borderTopColor: '#fff', borderRadius: '50%', display: 'inline-block', animation: 'wl-spin .6s linear infinite' }} />
                Saving…
              </span>
            : 'Save card'
          }
        </button>
        <button className="wl-action-btn wl-action-btn--ghost" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>

      <p style={{ fontSize: 11, color: 'var(--text-muted, #8e8e8e)', margin: 0, lineHeight: 1.5 }}>
        Card details are collected and stored securely by Stripe. Your raw card number never touches our servers.
      </p>
    </div>
  );
}

/* ─── Step bar ───────────────────────────────────────────────────────────── */
const STEPS = ['Amount', 'Destination', 'Speed', 'Confirm'];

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

/* ─── Spinner ────────────────────────────────────────────────────────────── */
const Spinner = () => (
  <span style={{
    width: 14, height: 14,
    border: '2px solid rgba(255,255,255,.4)',
    borderTopColor: '#fff',
    borderRadius: '50%',
    display: 'inline-block',
    animation: 'wl-spin .6s linear infinite',
  }} />
);

/* ─── Main component ─────────────────────────────────────────────────────── */
export default function CashOut() {
  const navigate = useNavigate();

  /* wallet */
  const [wallet,  setWallet]  = useState(null);
  const [loading, setLoading] = useState(true);

  /* Stripe */
  const [stripePromise, setStripePromise] = useState(null);

  /* step */
  const [step, setStep] = useState(0);

  /* Step 0 — source + amount */
  const [sourceAsset, setSourceAsset] = useState('USD');
  const [amountInput, setAmountInput] = useState('');
  const [amountError, setAmountError] = useState('');

  /* Step 1 — payout method + destination */
  const [payoutMethod, setPayoutMethod] = useState('card'); // 'card' | 'bank'

  const [cards,        setCards]        = useState([]);
  const [cardsLoading, setCardsLoading] = useState(false);
  const [selectedCard, setSelectedCard] = useState(null);
  const [showAddCard,  setShowAddCard]  = useState(false);
  const [deletingCard, setDeletingCard] = useState(null);
  const [cardError,    setCardError]    = useState('');

  const [bankAccounts,        setBankAccounts]        = useState([]);
  const [bankAccountsLoading, setBankAccountsLoading]  = useState(false);
  const [selectedBankAccount, setSelectedBankAccount]  = useState(null);
  const [showAddBank,         setShowAddBank]          = useState(false);
  const [deletingBank,        setDeletingBank]         = useState(null);
  const [bankError,           setBankError]            = useState('');

  /* Step 2 — speed */
  const [method, setMethod] = useState('standard');

  /* Step 3 — OTP */
  const [otpSent,     setOtpSent]     = useState(false);
  const [otpInput,    setOtpInput]    = useState('');
  const [otpSending,  setOtpSending]  = useState(false);
  const [otpError,    setOtpError]    = useState('');
  const [otpCooldown, setOtpCooldown] = useState(0);

  /* Step 3 — confirm / submit */
  const [submitting,  setSubmitting]  = useState(false);
  const [submitError, setSubmitError] = useState('');

  /* Step 4 — result */
  const [result, setResult] = useState(null);

  /* ── load wallet ── */
  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) { navigate('/login'); return; }
    api.getWallet()
      .then(d => { setWallet(d); setLoading(false); })
      .catch(() => setLoading(false));
  }, [navigate]);

  /* ── load cards or bank accounts when entering step 1, depending on method ── */
  useEffect(() => {
    if (step !== 1) return;

    if (payoutMethod === 'card') {
      setCardsLoading(true);
      api.getPayoutCards()
        .then(data => {
          setCards(data);
          if (data.length > 0 && !selectedCard) {
            const def = data.find(c => c.is_default) || data[0];
            setSelectedCard(def.id);
          }
          setCardsLoading(false);
        })
        .catch(() => setCardsLoading(false));
    } else {
      setBankAccountsLoading(true);
      api.getPayoutBankAccounts()
        .then(data => {
          setBankAccounts(data);
          if (data.length > 0 && !selectedBankAccount) {
            const def = data.find(a => a.is_default) || data[0];
            setSelectedBankAccount(def.id);
          }
          setBankAccountsLoading(false);
        })
        .catch(() => setBankAccountsLoading(false));
    }
  }, [step, payoutMethod]);

  /* ── initialise Stripe lazily when entering step 1 with card selected ── */
  useEffect(() => {
    if (step !== 1 || payoutMethod !== 'card' || stripePromise) return;
    api.getPayoutSetupIntent()
      .then(({ publishable_key, stripe_account_id }) => {
        setStripePromise(loadStripe(publishable_key, { stripeAccount: stripe_account_id }));
      })
      .catch(() => {});
  }, [step, payoutMethod, stripePromise]);

  /* ── OTP cooldown ticker ── */
  useEffect(() => {
    if (otpCooldown <= 0) return;
    const t = setTimeout(() => setOtpCooldown(c => c - 1), 1000);
    return () => clearTimeout(t);
  }, [otpCooldown]);

  /* ── derived ── */
  const ethPrice   = parseFloat(wallet?.eth_price_usd) || 0;
  const usdBalance = parseFloat(wallet?.usd_balance)   || 0;
  const ethBalance = parseFloat(wallet?.eth_balance)   || 0;
  const parsedAmount = parseFloat(amountInput) || 0;

  const ethEquiv = sourceAsset === 'USD' && ethPrice > 0 ? parsedAmount / ethPrice : null;
  const usdEquiv = sourceAsset === 'ETH' && ethPrice > 0 ? parsedAmount * ethPrice : null;
  const effectiveUSD = sourceAsset === 'ETH' ? (usdEquiv || 0) : parsedAmount;

  const INSTANT_FEE_PCT = 1.5;

  const selectedCardObj = cards.find(c => c.id === selectedCard);
  const canInstant = selectedCardObj?.supports_instant;

  const selectedBankObj = bankAccounts.find(a => a.id === selectedBankAccount);
  const isUpi = selectedBankObj?.account_type === 'upi';

  // Card instant payouts carry a fee; bank/UPI payouts via RazorpayX don't
  // by default in this wiring (IMPS/UPI are effectively free — adjust here
  // if you want to charge for them).
  const feeUSD = payoutMethod === 'card' && method === 'instant'
    ? effectiveUSD * INSTANT_FEE_PCT / 100
    : 0;
  const netUSD = effectiveUSD - feeUSD;

  /* ── validation ── */
  const validateAmount = useCallback(() => {
    if (!amountInput || parsedAmount <= 0) { setAmountError('Please enter a valid amount.'); return false; }
    if (parsedAmount < 5) { setAmountError('Minimum withdrawal is $5.00.'); return false; }
    if (sourceAsset === 'USD' && parsedAmount > usdBalance) { setAmountError('Amount exceeds your USD balance.'); return false; }
    if (sourceAsset === 'ETH' && parsedAmount > ethBalance) { setAmountError('Amount exceeds your ETH balance.'); return false; }
    setAmountError(''); return true;
  }, [amountInput, parsedAmount, sourceAsset, usdBalance, ethBalance]);

  /* ── step actions ── */
  const goToDestination = () => { if (!validateAmount()) return; setStep(1); };

  const goToSpeed = () => {
    if (payoutMethod === 'card') {
      if (!selectedCard) { setCardError('Please select or add a card.'); return; }
      setCardError('');
      if (!canInstant) setMethod('standard');
    } else {
      if (!selectedBankAccount) { setBankError('Please select or add an account.'); return; }
      setBankError('');
      setMethod(isUpi ? 'instant' : 'standard');
    }
    setStep(2);
  };

  const goToConfirm = () => setStep(3);

  const goBack = () => {
    setStep(s => s - 1);
    setSubmitError('');
    setOtpSent(false);
    setOtpInput('');
    setOtpError('');
    setOtpCooldown(0);
  };

  const handleCardAdded = (newCard) => {
    setCards(prev => [newCard, ...prev]);
    setSelectedCard(newCard.id);
    setShowAddCard(false);
  };

  const handleDeleteCard = async (cardId) => {
    setDeletingCard(cardId);
    try {
      await api.deletePayoutCard(cardId);
      setCards(prev => prev.filter(c => c.id !== cardId));
      if (selectedCard === cardId) {
        const remaining = cards.filter(c => c.id !== cardId);
        setSelectedCard(remaining.length > 0 ? remaining[0].id : null);
      }
    } catch {}
    finally { setDeletingCard(null); }
  };

  const handleBankAdded = (newAccount) => {
    setBankAccounts(prev => [newAccount, ...prev]);
    setSelectedBankAccount(newAccount.id);
    setShowAddBank(false);
  };

  const handleDeleteBankAccount = async (accountId) => {
    setDeletingBank(accountId);
    try {
      await api.deletePayoutBankAccount(accountId);
      setBankAccounts(prev => prev.filter(a => a.id !== accountId));
      if (selectedBankAccount === accountId) {
        const remaining = bankAccounts.filter(a => a.id !== accountId);
        setSelectedBankAccount(remaining.length > 0 ? remaining[0].id : null);
      }
    } catch {}
    finally { setDeletingBank(null); }
  };

  const sendOtp = async () => {
    setOtpSending(true);
    setOtpError('');
    try {
      await api.requestWithdrawalOtp();
      setOtpSent(true);
      setOtpCooldown(60);
    } catch (e) {
      setOtpError(e?.message || 'Failed to send code. Try again.');
    } finally {
      setOtpSending(false);
    }
  };

  const handleWithdraw = async () => {
    if (!otpSent)              { setOtpError('Please request a verification code first.'); return; }
    if (!otpInput.trim())      { setOtpError('Please enter your verification code.'); return; }
    if (otpInput.length !== 6) { setOtpError('Code must be 6 digits.'); return; }

    setSubmitting(true);
    setSubmitError('');
    try {
      const res = payoutMethod === 'card'
        ? await api.requestPayout({
            card_id:      selectedCard,
            amount_usd:   sourceAsset === 'ETH' ? String(effectiveUSD.toFixed(2)) : amountInput,
            method,
            source_asset: sourceAsset,
            otp:          otpInput.trim(),
          })
        : await api.requestPayoutRazorpayX({
            bank_account_id: selectedBankAccount,
            amount_usd:      sourceAsset === 'ETH' ? String(effectiveUSD.toFixed(2)) : amountInput,
            mode:            isUpi ? 'UPI' : (method === 'instant' ? 'IMPS' : 'NEFT'),
            otp:             otpInput.trim(),
          });
      setResult(res);
      setStep(4);
    } catch (e) {
      setSubmitError(e?.message || 'Withdrawal failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  /* ── render ── */
  if (loading) return (
    <div className="wl-page">
      <div className="wl-skel-balance" />
      <div className="wl-skel-actions" />
    </div>
  );

  return (
    <div className="wl-page" style={{ maxWidth: 540 }}>

      {/* Nav */}
      {step < 4 && (
        <div className="wl-nav">
          {step === 0
            ? <Link to="/wallet" className="wl-nav__back"><ChevronLeft /></Link>
            : <button className="wl-nav__back" onClick={goBack}><ChevronLeft /></button>
          }
          <h1 className="wl-nav__title">Cash out</h1>
        </div>
      )}

      {step < 4 && <StepBar current={step} />}

      {/* ══════ STEP 0 — Source & Amount ══════ */}
      {step === 0 && (
        <div className="wl-form">
          <div className="wl-field">
            <label className="wl-field__label">Withdraw from</label>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              {[
                { key: 'USD', label: 'USD balance', value: fmtUSD(usdBalance), badge: 'Instant · no gas' },
                { key: 'ETH', label: 'ETH balance',  value: `${ethBalance.toFixed(6)} ETH`, badge: ethPrice > 0 ? `≈ ${fmtUSD(ethBalance * ethPrice)}` : '' },
              ].map(opt => (
                <div
                  key={opt.key}
                  onClick={() => { setSourceAsset(opt.key); setAmountInput(''); setAmountError(''); }}
                  style={{
                    padding: '14px 16px', borderRadius: 10, cursor: 'pointer',
                    border: `1px solid ${sourceAsset === opt.key ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
                    background: sourceAsset === opt.key ? '#f0faf4' : '#fff',
                    transition: 'all .15s',
                  }}
                >
                  <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '.08em', textTransform: 'uppercase', color: 'var(--text-muted, #8e8e8e)', marginBottom: 6 }}>{opt.label}</div>
                  <div style={{ fontSize: 18, fontWeight: 600, color: 'var(--text-dark, #111)', marginBottom: 4, wordBreak: 'break-all' }}>{opt.value}</div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted, #8e8e8e)' }}>{opt.badge}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="wl-field">
            <label className="wl-field__label" htmlFor="amount">
              Amount <span className="wl-field__optional">({sourceAsset})</span>
            </label>
            <div className="wl-amount-wrap">
              <input
                id="amount"
                className={`wl-input wl-input--amount${amountError ? ' wl-input--error' : ''}`}
                type="number" min="0" step="any"
                placeholder={sourceAsset === 'USD' ? '0.00' : '0.000000'}
                value={amountInput}
                onChange={e => { setAmountInput(e.target.value); setAmountError(''); }}
                onBlur={validateAmount}
                autoComplete="off"
              />
              <button
                className="wl-amount-max"
                type="button"
                onClick={() => {
                  setAmountInput(sourceAsset === 'USD' ? usdBalance.toFixed(2) : ethBalance.toFixed(6));
                  setAmountError('');
                }}
              >
                Max
              </button>
            </div>
            {amountError && <span className="wl-field__hint wl-field__hint--error">{amountError}</span>}
            {parsedAmount > 0 && !amountError && (
              <span className="wl-field__hint" style={{ color: 'var(--text-muted, #8e8e8e)' }}>
                {sourceAsset === 'USD' && ethEquiv != null && `≈ ${ethEquiv.toFixed(6)} ETH at current price`}
                {sourceAsset === 'ETH' && usdEquiv != null && `≈ ${fmtUSD(usdEquiv)} · will be converted at market rate`}
              </span>
            )}
          </div>

          <button className="wl-submit-btn" onClick={goToDestination} disabled={!amountInput}>
            Continue
          </button>
        </div>
      )}

      {/* ══════ STEP 1 — Destination (card or bank/UPI) ══════ */}
      {step === 1 && (
        <div className="wl-form">
          <div style={{
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            padding: '12px 14px', borderRadius: 8,
            background: '#f0faf4', border: '1px solid #b7e4c7', fontSize: 14,
          }}>
            <span style={{ color: 'var(--text-muted, #8e8e8e)' }}>Withdrawing</span>
            <strong style={{ color: 'var(--text-dark, #111)' }}>
              {sourceAsset === 'ETH' ? `${parsedAmount.toFixed(6)} ETH (≈ ${fmtUSD(effectiveUSD)})` : fmtUSD(effectiveUSD)}
            </strong>
          </div>

          <div style={{ display: 'flex', gap: 8 }}>
            {[
              { key: 'card', label: 'Debit card', icon: <CardIcon /> },
              { key: 'bank', label: 'Bank / UPI',  icon: <BankIcon /> },
            ].map(opt => (
              <button
                key={opt.key}
                type="button"
                onClick={() => {
                  setPayoutMethod(opt.key);
                  setCardError('');
                  setBankError('');
                  setShowAddCard(false);
                  setShowAddBank(false);
                }}
                className="wl-action-btn"
                style={{
                  flex: 1, justifyContent: 'center', gap: 6,
                  background: payoutMethod === opt.key ? '#111' : '#fff',
                  color: payoutMethod === opt.key ? '#fff' : 'var(--text-dark, #111)',
                }}
              >
                {opt.icon} {opt.label}
              </button>
            ))}
          </div>

          {payoutMethod === 'card' ? (
            <>
              <div className="wl-field">
                <label className="wl-field__label" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <CardIcon /> Pay out to
                </label>

                {cardsLoading && (
                  <div style={{ padding: 20, textAlign: 'center', color: 'var(--text-muted, #8e8e8e)', fontSize: 13 }}>
                    Loading cards…
                  </div>
                )}

                {!cardsLoading && cards.length > 0 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {cards.map(card => (
                      <CardPill
                        key={card.id} card={card}
                        selected={selectedCard === card.id}
                        onClick={() => { setSelectedCard(card.id); setCardError(''); }}
                        onDelete={handleDeleteCard}
                        deleting={deletingCard}
                      />
                    ))}
                  </div>
                )}

                {!cardsLoading && cards.length === 0 && !showAddCard && (
                  <div style={{
                    padding: '20px', textAlign: 'center', borderRadius: 10,
                    border: '1px dashed var(--light-grey, #dbdbdb)',
                    color: 'var(--text-muted, #8e8e8e)', fontSize: 13,
                  }}>
                    No cards saved yet.
                  </div>
                )}

                {cardError && <div className="wl-error" style={{ marginTop: 4 }}>{cardError}</div>}
              </div>

              {!showAddCard ? (
                <button
                  className="wl-action-btn wl-action-btn--ghost"
                  style={{ justifyContent: 'center', gap: 6 }}
                  onClick={() => setShowAddCard(true)}
                >
                  <PlusIcon /> Add debit card
                </button>
              ) : (
                <div className="wl-field">
                  <label className="wl-field__label">New debit card</label>
                  {stripePromise ? (
                    <Elements stripe={stripePromise}>
                      <AddCardForm onSuccess={handleCardAdded} onCancel={() => setShowAddCard(false)} />
                    </Elements>
                  ) : (
                    <div style={{ padding: 16, textAlign: 'center', color: 'var(--text-muted,#8e8e8e)', fontSize: 13 }}>
                      Loading Stripe…
                    </div>
                  )}
                </div>
              )}
            </>
          ) : (
            <>
              <div className="wl-field">
                <label className="wl-field__label" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <BankIcon /> Pay out to
                </label>

                {bankAccountsLoading && (
                  <div style={{ padding: 20, textAlign: 'center', color: 'var(--text-muted, #8e8e8e)', fontSize: 13 }}>
                    Loading accounts…
                  </div>
                )}

                {!bankAccountsLoading && bankAccounts.length > 0 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {bankAccounts.map(acc => (
                      <BankAccountPill
                        key={acc.id} account={acc}
                        selected={selectedBankAccount === acc.id}
                        onClick={() => { setSelectedBankAccount(acc.id); setBankError(''); }}
                        onDelete={handleDeleteBankAccount}
                        deleting={deletingBank}
                      />
                    ))}
                  </div>
                )}

                {!bankAccountsLoading && bankAccounts.length === 0 && !showAddBank && (
                  <div style={{
                    padding: '20px', textAlign: 'center', borderRadius: 10,
                    border: '1px dashed var(--light-grey, #dbdbdb)',
                    color: 'var(--text-muted, #8e8e8e)', fontSize: 13,
                  }}>
                    No bank accounts or UPI IDs saved yet.
                  </div>
                )}

                {bankError && <div className="wl-error" style={{ marginTop: 4 }}>{bankError}</div>}
              </div>

              {!showAddBank ? (
                <button
                  className="wl-action-btn wl-action-btn--ghost"
                  style={{ justifyContent: 'center', gap: 6 }}
                  onClick={() => setShowAddBank(true)}
                >
                  <PlusIcon /> Add bank account or UPI
                </button>
              ) : (
                <div className="wl-field">
                  <label className="wl-field__label">New bank account or UPI ID</label>
                  <AddBankAccountForm
                    onSuccess={handleBankAdded}
                    onCancel={() => setShowAddBank(false)}
                  />
                </div>
              )}
            </>
          )}

          {!showAddCard && !showAddBank && (
            <button
              className="wl-submit-btn"
              onClick={goToSpeed}
              disabled={payoutMethod === 'card' ? !selectedCard : !selectedBankAccount}
            >
              Continue
            </button>
          )}
        </div>
      )}

      {/* ══════ STEP 2 — Speed ══════ */}
      {step === 2 && (
        <div className="wl-form">
          <div style={{
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            padding: '12px 14px', borderRadius: 8,
            background: '#f0faf4', border: '1px solid #b7e4c7', fontSize: 14,
          }}>
            <span style={{ color: 'var(--text-muted, #8e8e8e)' }}>
              {payoutMethod === 'card'
                ? `To •••• ${selectedCardObj?.last4}`
                : `To ${isUpi ? selectedBankObj?.vpa : `•••• ${selectedBankObj?.account_number_last4}`}`
              }
            </span>
            <strong style={{ color: 'var(--text-dark, #111)' }}>{fmtUSD(effectiveUSD)}</strong>
          </div>

          {payoutMethod === 'card' ? (
            <div className="wl-field">
              <label className="wl-field__label">Payout speed</label>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>

                {/* Instant */}
                <div
                  onClick={() => canInstant && setMethod('instant')}
                  style={{
                    display: 'flex', alignItems: 'flex-start', gap: 14,
                    padding: '16px', borderRadius: 10, cursor: canInstant ? 'pointer' : 'not-allowed',
                    border: `1px solid ${method === 'instant' ? '#3452cc' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'instant' ? '#f0f4ff' : canInstant ? '#fff' : '#fafafa',
                    opacity: canInstant ? 1 : 0.5,
                    transition: 'all .15s',
                  }}
                >
                  <div style={{ width: 36, height: 36, borderRadius: 8, background: '#e8eeff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#3452cc', flexShrink: 0 }}>
                    <ZapIcon />
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-dark, #111)', marginBottom: 2 }}>
                      Instant payout
                      {!canInstant && <span style={{ marginLeft: 8, fontSize: 11, color: '#c0392b' }}>Not supported by this card</span>}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', lineHeight: 1.5 }}>
                      Arrives within minutes · {INSTANT_FEE_PCT}% fee
                      {parsedAmount > 0 && canInstant && (
                        <span style={{ marginLeft: 6, color: '#3452cc', fontWeight: 500 }}>
                          (−{fmtUSD(effectiveUSD * INSTANT_FEE_PCT / 100)})
                        </span>
                      )}
                    </div>
                  </div>
                  <div style={{
                    width: 20, height: 20, borderRadius: '50%', flexShrink: 0, marginTop: 2,
                    border: `2px solid ${method === 'instant' ? '#3452cc' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'instant' ? '#3452cc' : 'transparent',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff',
                  }}>
                    {method === 'instant' && <CheckIcon />}
                  </div>
                </div>

                {/* Standard */}
                <div
                  onClick={() => setMethod('standard')}
                  style={{
                    display: 'flex', alignItems: 'flex-start', gap: 14,
                    padding: '16px', borderRadius: 10, cursor: 'pointer',
                    border: `1px solid ${method === 'standard' ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'standard' ? '#fafafa' : '#fff',
                    transition: 'all .15s',
                  }}
                >
                  <div style={{ width: 36, height: 36, borderRadius: 8, background: '#f0f0f0', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted, #8e8e8e)', flexShrink: 0 }}>
                    <ClockIcon />
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-dark, #111)', marginBottom: 2 }}>Standard payout</div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', lineHeight: 1.5 }}>
                      Arrives in 1–2 business days · Free
                    </div>
                  </div>
                  <div style={{
                    width: 20, height: 20, borderRadius: '50%', flexShrink: 0, marginTop: 2,
                    border: `2px solid ${method === 'standard' ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'standard' ? '#111' : 'transparent',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff',
                  }}>
                    {method === 'standard' && <CheckIcon />}
                  </div>
                </div>

              </div>
            </div>
          ) : isUpi ? (
            <div className="wl-field">
              <div style={{
                display: 'flex', alignItems: 'flex-start', gap: 14,
                padding: '16px', borderRadius: 10,
                border: '1px solid #3452cc', background: '#f0f4ff',
              }}>
                <div style={{ width: 36, height: 36, borderRadius: 8, background: '#e8eeff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#3452cc', flexShrink: 0 }}>
                  <ZapIcon />
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-dark, #111)', marginBottom: 2 }}>UPI payout</div>
                  <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', lineHeight: 1.5 }}>
                    Arrives within minutes · Free
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <div className="wl-field">
              <label className="wl-field__label">Payout speed</label>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>

                {/* IMPS — instant */}
                <div
                  onClick={() => setMethod('instant')}
                  style={{
                    display: 'flex', alignItems: 'flex-start', gap: 14,
                    padding: '16px', borderRadius: 10, cursor: 'pointer',
                    border: `1px solid ${method === 'instant' ? '#3452cc' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'instant' ? '#f0f4ff' : '#fff',
                    transition: 'all .15s',
                  }}
                >
                  <div style={{ width: 36, height: 36, borderRadius: 8, background: '#e8eeff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#3452cc', flexShrink: 0 }}>
                    <ZapIcon />
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-dark, #111)', marginBottom: 2 }}>IMPS (instant)</div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', lineHeight: 1.5 }}>
                      Arrives within minutes, 24/7 · Free
                    </div>
                  </div>
                  <div style={{
                    width: 20, height: 20, borderRadius: '50%', flexShrink: 0, marginTop: 2,
                    border: `2px solid ${method === 'instant' ? '#3452cc' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'instant' ? '#3452cc' : 'transparent',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff',
                  }}>
                    {method === 'instant' && <CheckIcon />}
                  </div>
                </div>

                {/* NEFT — standard */}
                <div
                  onClick={() => setMethod('standard')}
                  style={{
                    display: 'flex', alignItems: 'flex-start', gap: 14,
                    padding: '16px', borderRadius: 10, cursor: 'pointer',
                    border: `1px solid ${method === 'standard' ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'standard' ? '#fafafa' : '#fff',
                    transition: 'all .15s',
                  }}
                >
                  <div style={{ width: 36, height: 36, borderRadius: 8, background: '#f0f0f0', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted, #8e8e8e)', flexShrink: 0 }}>
                    <ClockIcon />
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-dark, #111)', marginBottom: 2 }}>NEFT (standard)</div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', lineHeight: 1.5 }}>
                      Arrives in batches through the day · Free
                    </div>
                  </div>
                  <div style={{
                    width: 20, height: 20, borderRadius: '50%', flexShrink: 0, marginTop: 2,
                    border: `2px solid ${method === 'standard' ? '#111' : 'var(--light-grey, #dbdbdb)'}`,
                    background: method === 'standard' ? '#111' : 'transparent',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff',
                  }}>
                    {method === 'standard' && <CheckIcon />}
                  </div>
                </div>

              </div>
            </div>
          )}

          <button className="wl-submit-btn" onClick={goToConfirm}>
            Continue
          </button>
        </div>
      )}

      {/* ══════ STEP 3 — Confirm + OTP ══════ */}
      {step === 3 && (
        <div>
          <div className="wl-confirm-card">

            <div className="wl-confirm-row wl-confirm-row--large">
              <span className="wl-confirm-row__label">You receive</span>
              <div style={{ textAlign: 'right' }}>
                <div className="wl-confirm-row__value" style={{ fontSize: 26, fontWeight: 700, color: '#2e9e5b' }}>
                  {fmtUSD(netUSD)}
                </div>
              </div>
            </div>

            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">From</span>
              <span className="wl-confirm-row__value">
                {sourceAsset === 'ETH'
                  ? `${parsedAmount.toFixed(6)} ETH (≈ ${fmtUSD(effectiveUSD)})`
                  : fmtUSD(effectiveUSD)}{' '}balance
              </span>
            </div>

            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">To</span>
              <span className="wl-confirm-row__value">
                {payoutMethod === 'card'
                  ? `${BRAND_LABELS[selectedCardObj?.brand] || selectedCardObj?.brand || 'Card'} ••••${selectedCardObj?.last4}`
                  : isUpi
                    ? selectedBankObj?.vpa
                    : `Bank account ••••${selectedBankObj?.account_number_last4}`
                }
              </span>
            </div>

            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">Method</span>
              <span className="wl-confirm-row__value">
                {payoutMethod === 'card'
                  ? (method === 'instant' ? '⚡ Instant (minutes)' : '🕐 Standard (1–2 days)')
                  : isUpi
                    ? '⚡ UPI (minutes)'
                    : (method === 'instant' ? '⚡ IMPS (minutes)' : '🕐 NEFT (same day, batched)')
                }
              </span>
            </div>

            {payoutMethod === 'card' && method === 'instant' && (
              <div className="wl-confirm-row">
                <span className="wl-confirm-row__label">Fee ({INSTANT_FEE_PCT}%)</span>
                <span className="wl-confirm-row__value" style={{ color: '#c0392b' }}>
                  −{fmtUSD(feeUSD)}
                </span>
              </div>
            )}

            <div className="wl-confirm-row" style={{ background: '#fafafa' }}>
              <span className="wl-confirm-row__label" style={{ fontWeight: 600 }}>Total deducted</span>
              <span className="wl-confirm-row__value wl-confirm-row__value--bold">
                {fmtUSD(effectiveUSD)}
              </span>
            </div>

          </div>

          {/* OTP section */}
          <div className="wl-field" style={{ marginTop: 20 }}>
            <label className="wl-field__label">Verification code</label>
            <p style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', margin: '4px 0 12px' }}>
              We'll send a 6-digit code to your email to confirm this withdrawal.
            </p>

            <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
              <input
                className="wl-input"
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="000000"
                value={otpInput}
                onChange={e => { setOtpInput(e.target.value.replace(/\D/g, '')); setOtpError(''); }}
                disabled={!otpSent}
                style={{
                  flex: 1,
                  letterSpacing: '0.25em',
                  fontSize: 20,
                  textAlign: 'center',
                  fontWeight: 600,
                }}
              />
              <button
                className="wl-action-btn wl-action-btn--ghost"
                onClick={sendOtp}
                disabled={otpSending || otpCooldown > 0}
                style={{ whiteSpace: 'nowrap', flexShrink: 0 }}
              >
                {otpSending
                  ? 'Sending…'
                  : otpCooldown > 0
                    ? `Resend (${otpCooldown}s)`
                    : otpSent ? 'Resend' : 'Send code'}
              </button>
            </div>

            {otpSent && !otpError && (
              <p style={{ fontSize: 12, color: '#2e9e5b', margin: 0 }}>
                ✓ Code sent — check your email
              </p>
            )}
            {otpError && <div className="wl-error" style={{ marginTop: 4 }}>{otpError}</div>}
          </div>

          {submitError && <div className="wl-error" style={{ marginTop: 8 }}>{submitError}</div>}

          <button
            className="wl-submit-btn"
            onClick={handleWithdraw}
            disabled={submitting || !otpSent || otpInput.length !== 6}
            style={{ marginTop: 16 }}
          >
            {submitting
              ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                  <Spinner /> Processing…
                </span>
              : `Confirm withdrawal of ${fmtUSD(effectiveUSD)}`
            }
          </button>
        </div>
      )}

      {/* ══════ STEP 4 — Success ══════ */}
      {step === 4 && result && (
        <div className="wl-page wl-page--centered" style={{ paddingTop: 0 }}>
          <div className="wl-success">

            <div className="wl-success__icon" style={{ animation: 'wl-pop .3s cubic-bezier(.34,1.56,.64,1)' }}>
              ✓
            </div>

            <h2 className="wl-success__title">On its way!</h2>

            <p className="wl-success__body">
              <strong>{fmtUSD(parseFloat(result.net_usd))}</strong><br />
              {payoutMethod === 'card'
                ? <>to {BRAND_LABELS[selectedCardObj?.brand] || 'card'} ••••{selectedCardObj?.last4}</>
                : <>to {isUpi ? selectedBankObj?.vpa : `bank account ••••${selectedBankObj?.account_number_last4}`}</>
              }
            </p>

            <p className="wl-success__sub">
              {result.method === 'instant'
                ? '⚡ Should arrive within minutes'
                : '🕐 Arrives in 1–2 business days'}
            </p>

            {parseFloat(result.fee_usd) > 0 && (
              <p style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)' }}>
                Fee charged: {fmtUSD(parseFloat(result.fee_usd))}
              </p>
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