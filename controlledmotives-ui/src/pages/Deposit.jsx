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
/* Paynow (aggregator) — stacked-cards mark */
const PaynowIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="7" width="16" height="11" rx="2" />
    <path d="M6 3h16v11" />
  </svg>
);
const PhoneIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="7" y="2" width="10" height="20" rx="2" /><line x1="11" y1="18" x2="13" y2="18" />
  </svg>
);
const MobileMoneyIcon = PhoneIcon;
const CardIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="5" width="20" height="14" rx="2" /><line x1="2" y1="10" x2="22" y2="10" />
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
const CheckMini = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="20 6 9 17 4 12" />
  </svg>
);
const PhoneOutgoingIcon = () => (
  <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
    <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.362 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.338 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/>
  </svg>
);

/* ─── top-level payment methods ──────────────────────────────────────────── */
// Binance Pay is switched off for now. Set this to true to bring it back; the
// QR flow further down is untouched.
const ENABLE_BINANCE = false;

const BINANCE_METHOD = {
  id: 'binance',
  label: 'Binance Pay',
  sublabel: 'Crypto QR · near-zero fees',
  icon: BinanceIcon,
  accent: '#F0B90B',
  accentText: '#111',
  feeNote: 'Binance Pay charges ~0% on crypto transfers. Your balance is credited in USD at the current USDT rate.',
};

const PAYNOW_METHOD = {
  id: 'paynow',
  label: 'Paynow',
  sublabel: 'EcoCash, OneMoney, card & more',
  icon: PaynowIcon,
  accent: '#111',
  accentText: '#fff',
  feeNote: 'Paynow routes your payment to EcoCash, OneMoney, Telecash or card. Fees depend on the option you choose.',
};

/* PlusPesa — Tanzanian mobile money (M-Pesa, Tigo Pesa, Airtel Money,
   Halopesa, Azampesa). Customer pays in TZS; balance is credited in USD. */
const PLUSPESA_METHOD = {
  id: 'pluspesa',
  label: 'PlusPesa',
  sublabel: 'M-Pesa, Tigo Pesa, Airtel Money & more',
  icon: MobileMoneyIcon,
  accent: '#0E8A5F',
  accentText: '#fff',
  feeNote: 'Pay with M-Pesa, Tigo Pesa, Airtel Money, Halopesa or Azampesa. You pay in Tanzanian shillings and your balance is credited in USD at the current rate.',
};

const PAYMENT_METHODS = [
  ...(ENABLE_BINANCE ? [BINANCE_METHOD] : []),
  PAYNOW_METHOD,
  PLUSPESA_METHOD,
];

/* ─── Paynow sub-methods ──────────────────────────────────────────────────── */
const PAYNOW_SUBMETHODS = [
  {
    id: 'ecocash', label: 'EcoCash', appName: 'EcoCash', type: 'mobile', icon: PhoneIcon,
    accent: '#EE3831', accentText: '#fff', validate: isValidZwPhone,
    placeholder: '077 xxx xxxx', note: "You'll get a prompt on your phone to approve.",
  },
  {
    id: 'onemoney', label: 'OneMoney', appName: 'OneMoney', type: 'mobile', icon: PhoneIcon,
    accent: '#00A651', accentText: '#fff', validate: isValidZwPhone,
    placeholder: '071 xxx xxxx', note: "You'll get a prompt on your phone to approve.",
  },
  {
    id: 'telecash', label: 'Telecash', appName: 'Telecash', type: 'mobile', icon: PhoneIcon,
    accent: '#0072BC', accentText: '#fff', validate: isValidZwPhone,
    placeholder: '073 xxx xxxx', note: "You'll get a prompt on your phone to approve.",
  },
  {
    id: 'card', label: 'Visa / Mastercard', type: 'card', icon: CardIcon,
    accent: '#1A1F71', accentText: '#fff',
    note: "You'll be redirected to a secure page to enter your card details.",
  },
];

/* ─── PlusPesa sub-method ─────────────────────────────────────────────────── */
// One entry: PlusPesa works out the network (M-Pesa, Tigo, Airtel, Halotel,
// Azam) from the phone number, so there is nothing for the customer to pick.
const PLUSPESA_SUBMETHODS = [
  {
    id: 'tz_mobile', label: 'Mobile money',
    sublabel: 'M-Pesa · Tigo Pesa · Airtel Money · Halopesa · Azampesa',
    type: 'mobile', icon: PhoneIcon,
    accent: '#0E8A5F', accentText: '#fff', validate: isValidTzPhone,
    placeholder: '07xx xxx xxx',
    note: "We detect your network from the number. You'll get a prompt on your phone to enter your PIN.",
  },
];

const SUBMETHODS = {
  paynow:   PAYNOW_SUBMETHODS,
  pluspesa: PLUSPESA_SUBMETHODS,
};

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

function isValidZwPhone(v) {
  const digits = v.replace(/\D/g, '');
  return digits.length >= 9;
}

/* Tanzania: 07xxxxxxxx (10), 7xxxxxxxx (9) or 2557xxxxxxxx / +255… (12) */
function isValidTzPhone(v) {
  const d = v.replace(/\D/g, '');
  if (d.startsWith('255')) return d.length === 12;
  if (d.startsWith('0'))   return d.length === 10;
  return d.length === 9;
}

/* Amount in a local currency, no decimals (e.g. TZS 26,000). */
function fmtLocal(n, currency) {
  if (n == null || !currency) return null;
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency', currency, maximumFractionDigits: 0,
    }).format(parseFloat(n));
  } catch {
    return `${currency} ${n}`;
  }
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

/* ─── Payment method selector (horizontal scroll) ───────────────────────── */
function MethodScroll({ methods, selectedId, onSelect }) {
  return (
    <div
      style={{
        display: 'flex', gap: 10, overflowX: 'auto', paddingBottom: 2,
        scrollbarWidth: 'none', WebkitOverflowScrolling: 'touch',
      }}
      className="wl-method-scroll"
    >
      {methods.map(m => {
        const Icon = m.icon;
        const selected = m.id === selectedId;
        return (
          <button
            key={m.id}
            type="button"
            onClick={() => onSelect(m.id)}
            style={{
              position: 'relative',
              flex: '0 0 auto',
              minWidth: 168,
              display: 'flex', alignItems: 'flex-start', gap: 10,
              padding: '12px 14px',
              borderRadius: 12,
              cursor: 'pointer',
              textAlign: 'left',
              background: selected ? '#fffdf5' : '#fff',
              border: selected ? `1.5px solid ${m.accent}` : '1px solid var(--light-grey, #dbdbdb)',
              boxShadow: selected ? `0 2px 10px ${m.accent}33` : 'none',
              transition: 'all .15s',
            }}
          >
            <div style={{
              width: 30, height: 30, borderRadius: 8, flexShrink: 0,
              background: m.accent, color: m.accentText,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <Icon />
            </div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-dark, #111)', whiteSpace: 'nowrap' }}>
                {m.label}
              </div>
              <div style={{ fontSize: 11, color: 'var(--text-muted, #8e8e8e)', marginTop: 1, whiteSpace: 'nowrap' }}>
                {m.sublabel}
              </div>
            </div>
            {selected && (
              <span style={{
                position: 'absolute', top: -6, right: -6,
                width: 18, height: 18, borderRadius: '50%',
                background: '#2e9e5b', color: '#fff',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                <CheckMini />
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/* ─── Paynow sub-method picker (vertical list) ───────────────────────────── */
function SubMethodList({ options, selectedId, onSelect }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {options.map(o => {
        const Icon = o.icon;
        const selected = o.id === selectedId;
        return (
          <button
            key={o.id}
            type="button"
            onClick={() => onSelect(o.id)}
            style={{
              display: 'flex', alignItems: 'center', gap: 12,
              padding: '12px 14px', borderRadius: 10,
              background: selected ? '#fffdf5' : '#fff',
              border: selected ? `1.5px solid ${o.accent}` : '1px solid var(--light-grey, #dbdbdb)',
              cursor: 'pointer', textAlign: 'left', width: '100%',
              transition: 'all .15s',
            }}
          >
            <div style={{
              width: 32, height: 32, borderRadius: 8, flexShrink: 0,
              background: o.accent, color: o.accentText,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <Icon />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-dark, #111)' }}>{o.label}</div>
              <div style={{ fontSize: 11, color: 'var(--text-muted, #8e8e8e)', marginTop: 1 }}>
                {o.sublabel || (o.type === 'mobile' ? 'Mobile money' : 'Debit / credit card')}
              </div>
            </div>
            <div style={{
              width: 18, height: 18, borderRadius: '50%', flexShrink: 0,
              border: selected ? 'none' : '1.5px solid var(--light-grey, #dbdbdb)',
              background: selected ? '#2e9e5b' : 'transparent',
              display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff',
            }}>
              {selected && <CheckMini />}
            </div>
          </button>
        );
      })}
    </div>
  );
}

/* ─── QR Code display (crypto / Binance) ─────────────────────────────────── */
function QRDisplay({ method, qrLink, amount, expireTime, onExpired }) {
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
  const Icon = method.icon;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>
      <div style={{
        position: 'relative', padding: 16, background: '#fff', borderRadius: 16,
        border: '1px solid var(--light-grey, #dbdbdb)', boxShadow: '0 4px 24px rgba(0,0,0,0.06)',
      }}>
        <div style={{
          position: 'absolute', top: -12, left: '50%', transform: 'translateX(-50%)',
          background: method.accent, color: method.accentText, fontSize: 10, fontWeight: 700,
          padding: '3px 10px', borderRadius: 20,
          display: 'flex', alignItems: 'center', gap: 5,
          letterSpacing: '.04em', textTransform: 'uppercase', whiteSpace: 'nowrap',
        }}>
          <Icon /> {method.label}
        </div>

        {expired ? (
          <div style={{
            width: 200, height: 200, display: 'flex', flexDirection: 'column',
            alignItems: 'center', justifyContent: 'center', gap: 8,
            color: 'var(--text-muted, #8e8e8e)', fontSize: 13,
          }}>
            <span style={{ fontSize: 32 }}>⏱</span>
            <span>QR expired</span>
          </div>
        ) : qrLink ? (
          <img
            src={qrLink}
            alt={`${method.label} QR code`}
            style={{ width: 200, height: 200, display: 'block', borderRadius: 8 }}
            onError={e => { e.target.style.display = 'none'; }}
          />
        ) : (
          <div style={{
            width: 200, height: 200, display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: '#f5f5f5', borderRadius: 8,
            fontSize: 10, color: '#8e8e8e', textAlign: 'center', padding: 12, wordBreak: 'break-all',
          }}>
            <QrIcon />
          </div>
        )}

        <div style={{ marginTop: 12, textAlign: 'center', fontSize: 18, fontWeight: 700, color: 'var(--text-dark, #111)' }}>
          {fmtUSD(amount)} <span style={{ fontSize: 12, fontWeight: 400, color: 'var(--text-muted, #8e8e8e)' }}>USDT</span>
        </div>
      </div>

      {expireTime > 0 && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: 6,
          fontSize: 13, color: urgent ? '#c0392b' : 'var(--text-muted, #8e8e8e)',
          fontWeight: urgent ? 600 : 400, transition: 'color .3s',
        }}>
          <ClockIcon />
          {expired ? 'Expired' : `Expires in ${fmtCountdown(timeLeft)}`}
        </div>
      )}

      <div style={{
        width: '100%', padding: '12px 14px', borderRadius: 10,
        background: '#fffbea', border: '1px solid #f0e68c', fontSize: 12, color: '#7a6a00', lineHeight: 1.6,
      }}>
        <strong>How to pay:</strong>
        <ol style={{ margin: '6px 0 0', paddingLeft: 16 }}>
          <li>Open your Binance app</li>
          <li>Tap Pay → Scan</li>
          <li>Scan this QR code</li>
          <li>Confirm the payment</li>
        </ol>
      </div>
    </div>
  );
}

/* ─── Mobile money prompt (EcoCash / OneMoney / Telecash) ────────────────── */
function MobileMoneyPrompt({ subMethod, phone, amount, amountLocal, localCurrency, expireTime }) {
  const [timeLeft, setTimeLeft] = useState(0);
  useEffect(() => {
    if (!expireTime) return;
    const update = () => setTimeLeft(Math.max(0, expireTime - Date.now()));
    update();
    const t = setInterval(update, 1000);
    return () => clearInterval(t);
  }, [expireTime]);

  const expired = expireTime && timeLeft <= 0;
  const Icon = subMethod.icon;
  const local = fmtLocal(amountLocal, localCurrency);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>
      <div style={{
        width: '100%', padding: '28px 20px', borderRadius: 16,
        background: '#fff', border: '1px solid var(--light-grey, #dbdbdb)',
        boxShadow: '0 4px 24px rgba(0,0,0,0.06)',
        display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14,
      }}>
        <div style={{
          width: 56, height: 56, borderRadius: '50%',
          background: subMethod.accent, color: subMethod.accentText,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <PhoneOutgoingIcon />
        </div>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 700,
          textTransform: 'uppercase', letterSpacing: '.04em', color: subMethod.accent,
        }}>
          <Icon /> {subMethod.label}
        </div>
        <div style={{ fontSize: 18, fontWeight: 700, color: 'var(--text-dark, #111)' }}>
          {local || fmtUSD(amount)}
        </div>
        {local && (
          <div style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', marginTop: -8 }}>
            ≈ {fmtUSD(amount)} credited to your balance
          </div>
        )}
        <div style={{ fontSize: 13, color: 'var(--text-muted, #8e8e8e)', textAlign: 'center', lineHeight: 1.5 }}>
          {expired
            ? 'The payment prompt has expired.'
            : <>We've sent a payment prompt to <strong style={{ color: 'var(--text-dark, #111)' }}>{phone}</strong>.<br />Approve it{subMethod.appName ? ` in your ${subMethod.appName} app` : ' on your phone'} to finish.</>
          }
        </div>
      </div>

      {expireTime > 0 && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: 6, fontSize: 13,
          color: timeLeft < 60000 && !expired ? '#c0392b' : 'var(--text-muted, #8e8e8e)',
        }}>
          <ClockIcon />
          {expired ? 'Expired' : `Expires in ${fmtCountdown(timeLeft)}`}
        </div>
      )}
    </div>
  );
}

/* ─── Card redirect state (Visa / Mastercard) ────────────────────────────── */
function CardRedirect({ amount }) {
  return (
    <div style={{
      display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14,
      padding: '32px 20px', borderRadius: 16,
      background: '#fff', border: '1px solid var(--light-grey, #dbdbdb)',
    }}>
      <span style={{
        width: 32, height: 32, border: '3px solid #dbdbdb', borderTopColor: '#111',
        borderRadius: '50%', display: 'inline-block', animation: 'wl-spin .8s linear infinite',
      }} />
      <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-dark, #111)' }}>
        Redirecting to secure payment page…
      </div>
      <div style={{ fontSize: 13, color: 'var(--text-muted, #8e8e8e)' }}>{fmtUSD(amount)}</div>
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

  /* step: 0=amount/method, 1=pay, 2=success */
  const [step, setStep] = useState(0);

  /* Step 0 — top-level method + amount */
  const [methodId,     setMethodId]     = useState(PAYMENT_METHODS[0].id);
  const [amountInput,  setAmountInput]  = useState('');
  const [amountError,  setAmountError]  = useState('');
  const [creating,     setCreating]     = useState(false);
  const [createError,  setCreateError]  = useState('');

  /* Step 0b — Paynow sub-method picker */
  const [showSubMethods, setShowSubMethods] = useState(false);
  const [subMethodId,    setSubMethodId]    = useState(null);
  const [phone,          setPhone]          = useState('');
  const [phoneError,     setPhoneError]     = useState('');

  /* Step 1 — order data */
  const [order,    setOrder]    = useState(null);
  const [expired,  setExpired]  = useState(false);

  /* Step 2 — result */
  const [paidAmount, setPaidAmount] = useState(null);

  const method    = PAYMENT_METHODS.find(m => m.id === methodId) || PAYMENT_METHODS[0];
  const subMethods = SUBMETHODS[methodId] || [];
  const subMethod  = subMethods.find(s => s.id === subMethodId) || null;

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
    poll();
    return () => clearInterval(pollRef.current);
  }, [step, order, expired]);

  useEffect(() => () => clearInterval(pollRef.current), []);

  /* ── handlers ── */
  const validateAmount = () => {
    const parsed = parseFloat(amountInput);
    if (!amountInput || parsed <= 0) { setAmountError('Please enter a valid amount.'); return false; }
    if (parsed < 1) { setAmountError('Minimum deposit is $1.00.'); return false; }
    if (parsed > 10000) { setAmountError('Maximum deposit is $10,000.'); return false; }
    setAmountError(''); return true;
  };

  const handleSelectMethod = (id) => {
    setMethodId(id);
    setCreateError('');
    setShowSubMethods(false);
    setSubMethodId(null);
    setPhone('');
    setPhoneError('');
  };

  /* Binance: create the order straight away */
  const handleCreate = async () => {
    if (!validateAmount()) return;
    setCreating(true);
    setCreateError('');
    try {
      const res = await api.createDeposit({ amount_usd: amountInput, method: 'binance' });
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

  /* Paynow: amount is confirmed, reveal EcoCash/OneMoney/Telecash/Card list */
  const handleProceedToSubMethods = () => {
    if (!validateAmount()) return;
    setCreateError('');
    setShowSubMethods(true);
    // Only one option (PlusPesa): pre-select it, nothing to choose.
    if (subMethods.length === 1) setSubMethodId(subMethods[0].id);
  };

  /* Paynow: submethod + (phone) confirmed, actually create the deposit */
  const handleSubMethodPay = async () => {
    if (!subMethod) return;
    if (subMethod.type === 'mobile' && !(subMethod.validate || isValidZwPhone)(phone)) {
      setPhoneError('Enter a valid mobile number.');
      return;
    }
    setPhoneError('');
    setCreating(true);
    setCreateError('');
    try {
      const res = await api.createDeposit({
        amount_usd: amountInput,
        method: methodId,
        submethod: subMethod.id,
        ...(subMethod.type === 'mobile' ? { phone } : {}),
      });
      setOrder(res);
      setExpired(false);
      pollCount.current = 0;
      setStep(1);
      if (subMethod.type === 'card' && res.redirect_url) {
        window.location.href = res.redirect_url;
      }
    } catch (e) {
      setCreateError(e?.message || 'Failed to start payment. Try again.');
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
    setShowSubMethods(false);
    setSubMethodId(null);
    setPhone('');
    setPhoneError('');
    setStep(0);
  };

  const handleExpired = () => {
    setExpired(true);
    clearInterval(pollRef.current);
  };

  const usesSubMethods = methodId !== 'binance';

  /* ── render ── */
  return (
    <div className="wl-page" style={{ maxWidth: 540 }}>

      {/* Nav */}
      {step < 2 && (
        <div className="wl-nav">
          {step === 0
            ? (showSubMethods
                ? <button className="wl-nav__back" onClick={() => setShowSubMethods(false)}><ChevronLeft /></button>
                : <Link to="/wallet" className="wl-nav__back"><ChevronLeft /></Link>)
            : <button className="wl-nav__back" onClick={handleNewOrder}><ChevronLeft /></button>
          }
          <h1 className="wl-nav__title">Deposit</h1>
        </div>
      )}

      {step < 2 && <StepBar current={step} />}

      {/* ══════ STEP 0 — Amount + method ══════ */}
      {step === 0 && !showSubMethods && (
        <div className="wl-form">

          {/* Payment method selector */}
          <div className="wl-field">
            <label className="wl-field__label">Payment method</label>
            <MethodScroll
              methods={PAYMENT_METHODS}
              selectedId={methodId}
              onSelect={handleSelectMethod}
            />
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

          {usesSubMethods ? (
            <button className="wl-submit-btn" onClick={handleProceedToSubMethods} disabled={!amountInput}>
              Proceed
            </button>
          ) : (
            <button className="wl-submit-btn" onClick={handleCreate} disabled={creating || !amountInput}>
              {creating
                ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                    <span style={{ width: 14, height: 14, border: '2px solid rgba(255,255,255,.4)', borderTopColor: '#fff', borderRadius: '50%', display: 'inline-block', animation: 'wl-spin .6s linear infinite' }} />
                    Generating QR…
                  </span>
                : 'Generate QR code'
              }
            </button>
          )}

          <p style={{ fontSize: 11, color: 'var(--text-muted, #8e8e8e)', textAlign: 'center', margin: 0, lineHeight: 1.5 }}>
            {method.feeNote}
          </p>
        </div>
      )}

      {/* ══════ STEP 0b — Paynow (EcoCash / OneMoney / Telecash / Card) or PlusPesa (mobile money) ══════ */}
      {step === 0 && showSubMethods && (
        <div className="wl-form">

          <div style={{
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            padding: '12px 14px', borderRadius: 8,
            background: '#f5f5f5', border: '1px solid var(--light-grey, #dbdbdb)', fontSize: 14,
          }}>
            <span style={{ color: 'var(--text-muted, #8e8e8e)' }}>Depositing via {method.label}</span>
            <strong style={{ color: 'var(--text-dark, #111)' }}>{fmtUSD(amountInput)}</strong>
          </div>

          <div className="wl-field">
            <label className="wl-field__label">Choose how to pay</label>
            <SubMethodList
              options={subMethods}
              selectedId={subMethodId}
              onSelect={id => { setSubMethodId(id); setPhoneError(''); setCreateError(''); }}
            />
          </div>

          {subMethod?.type === 'mobile' && (
            <div className="wl-field">
              <label className="wl-field__label" htmlFor="dep-phone">
                {subMethod.label} number
              </label>
              <input
                id="dep-phone"
                className={`wl-input${phoneError ? ' wl-input--error' : ''}`}
                type="tel"
                placeholder={subMethod.placeholder}
                value={phone}
                onChange={e => { setPhone(e.target.value); setPhoneError(''); }}
              />
              {phoneError && <span className="wl-field__hint wl-field__hint--error">{phoneError}</span>}
              <span className="wl-field__hint">{subMethod.note}</span>
            </div>
          )}

          {subMethod?.type === 'card' && (
            <p style={{ fontSize: 12, color: 'var(--text-muted, #8e8e8e)', lineHeight: 1.5, margin: 0 }}>
              {subMethod.note}
            </p>
          )}

          {createError && <div className="wl-error">{createError}</div>}

          <button
            className="wl-submit-btn"
            onClick={handleSubMethodPay}
            disabled={creating || !subMethod}
          >
            {creating
              ? <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                  <span style={{ width: 14, height: 14, border: '2px solid rgba(255,255,255,.4)', borderTopColor: '#fff', borderRadius: '50%', display: 'inline-block', animation: 'wl-spin .6s linear infinite' }} />
                  Starting payment…
                </span>
              : subMethod ? `Pay ${fmtUSD(amountInput)}` : 'Select a payment option'
            }
          </button>
        </div>
      )}

      {/* ══════ STEP 1 — Pay ══════ */}
      {step === 1 && order && (
        <div className="wl-form">

          <div style={{
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            padding: '12px 14px', borderRadius: 8,
            background: '#f0faf4', border: '1px solid #b7e4c7', fontSize: 14,
            marginBottom: 20,
          }}>
            <span style={{ color: 'var(--text-muted, #8e8e8e)' }}>
              Depositing via {methodId === 'paynow' ? subMethod?.label : method.label}
            </span>
            <strong style={{ color: 'var(--text-dark, #111)' }}>{fmtUSD(order.amount_usd)}</strong>
          </div>

          {methodId === 'binance' && (
            <QRDisplay
              method={method}
              qrLink={order.qr_link}
              amount={order.amount_usd}
              expireTime={order.expire_time}
              onExpired={handleExpired}
            />
          )}

          {methodId !== 'binance' && subMethod?.type === 'mobile' && (
            <MobileMoneyPrompt
              subMethod={subMethod}
              phone={phone}
              amount={order.amount_usd}
              amountLocal={order.amount_local}
              localCurrency={order.local_currency}
              expireTime={order.expire_time}
            />
          )}

          {methodId === 'paynow' && subMethod?.type === 'card' && (
            <CardRedirect amount={order.amount_usd} />
          )}

          <div style={{ marginTop: 20 }}>
            <PollingDots />
          </div>

          {expired && (
            <div style={{ marginTop: 16 }}>
              <div className="wl-error" style={{ marginBottom: 12 }}>
                This payment request has expired. Please start again.
              </div>
              <button
                className="wl-action-btn wl-action-btn--ghost"
                style={{ width: '100%', justifyContent: 'center', gap: 6 }}
                onClick={handleNewOrder}
              >
                <RefreshIcon /> Start over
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
              style={{ color: '#2e9e5b', animation: 'wl-pop .3s cubic-bezier(.34,1.56,.64,1)' }}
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