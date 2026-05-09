import { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { api } from '../api';
import './Wallet.css';

const ArrowLeftIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>
  </svg>
);

const ExternalIcon = () => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>
  </svg>
);

const WarnIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
  </svg>
);

function isValidEthAddress(addr) {
  return /^0x[0-9a-fA-F]{40}$/.test(addr);
}

function truncateAddress(addr) {
  if (!addr) return '';
  return `${addr.slice(0, 6)}…${addr.slice(-4)}`;
}

const STEPS = ['form', 'gas', 'confirm', 'success'];

export default function SendOnChain() {
  const [onChainBalance, setOnChainBalance] = useState(null);
  const [toAddress,      setToAddress]      = useState('');
  const [amount,         setAmount]         = useState('');
  const [gasEstimate,    setGasEstimate]    = useState(null);
  const [gasLoading,     setGasLoading]     = useState(false);
  const [confirmText,    setConfirmText]    = useState(''); // typed confirm
  const [step,           setStep]           = useState('form');
  const [submitting,     setSubmitting]     = useState(false);
  const [error,          setError]          = useState('');
  const [txHash,         setTxHash]         = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) { navigate('/login'); return; }
    api.getOnChainBalance()
      .then(d => setOnChainBalance(d?.balance ?? null))
      .catch(() => {});
  }, [navigate]);

  const validate = () => {
    if (!isValidEthAddress(toAddress)) return 'Enter a valid Ethereum address (0x…).';
    const amt = parseFloat(amount);
    if (!amount || isNaN(amt) || amt <= 0) return 'Enter a valid amount.';
    if (onChainBalance != null && amt > parseFloat(onChainBalance)) return 'Insufficient on-chain balance.';
    return '';
  };

  const handleEstimateGas = async () => {
    const err = validate();
    if (err) { setError(err); return; }
    setError('');
    setGasLoading(true);
    try {
      const est = await api.estimateGas({
        to_address: toAddress,
        amount: parseFloat(amount),
      });
      setGasEstimate(est);
      setStep('gas');
    } catch (e) {
      setError(e?.message || 'Could not estimate gas. Check your inputs and try again.');
    } finally {
      setGasLoading(false);
    }
  };

  const handleSend = async () => {
    if (confirmText.trim().toLowerCase() !== 'send') {
      setError('Type "send" to confirm.');
      return;
    }
    setError('');
    setSubmitting(true);
    try {
      const result = await api.sendOnChain({
        to_address: toAddress,
        amount: parseFloat(amount),
      });
      setTxHash(result?.tx_hash || '');
      setStep('success');
    } catch (e) {
      setError(e?.message || 'Transaction failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  /* ── Success ── */
  if (step === 'success') return (
    <div className="wl-page wl-page--centered">
      <div className="wl-success">
        <div className="wl-success__icon wl-success__icon--onchain">⛓</div>
        <h2 className="wl-success__title">Broadcast!</h2>
        <p className="wl-success__body">
          <strong>{parseFloat(amount).toFixed(6)} ETH</strong> sent to{' '}
          <strong>{truncateAddress(toAddress)}</strong>
        </p>
        <p className="wl-success__sub">Transaction submitted to Ethereum mainnet.</p>
        {txHash && (
          <a
            href={`https://etherscan.io/tx/${txHash}`}
            target="_blank"
            rel="noopener noreferrer"
            className="wl-etherscan-btn"
          >
            View on Etherscan <ExternalIcon />
          </a>
        )}
        <div className="wl-success__actions">
          <button className="wl-submit-btn" onClick={() => {
            setToAddress(''); setAmount(''); setGasEstimate(null);
            setStep('form'); setTxHash(''); setConfirmText('');
          }}>
            Send again
          </button>
          <Link to="/wallet" className="ig-btn ig-btn--secondary">Back to wallet</Link>
        </div>
      </div>
    </div>
  );

  /* ── Confirm (2FA-style typed confirm) ── */
  if (step === 'confirm') return (
    <div className="wl-page">
      <div className="wl-nav">
        <button className="wl-nav__back" onClick={() => setStep('gas')}><ArrowLeftIcon /></button>
        <h1 className="wl-nav__title">Confirm transaction</h1>
      </div>

      <div className="wl-warn-banner">
        <WarnIcon />
        <span>This is an irreversible on-chain transaction. Double-check the address.</span>
      </div>

      <div className="wl-confirm-card">
        <div className="wl-confirm-row">
          <span className="wl-confirm-row__label">To address</span>
          <span className="wl-confirm-row__value wl-confirm-row__value--mono">{toAddress}</span>
        </div>
        <div className="wl-confirm-row wl-confirm-row--large">
          <span className="wl-confirm-row__label">Amount</span>
          <span className="wl-confirm-row__value">{parseFloat(amount).toFixed(6)} ETH</span>
        </div>
        <div className="wl-confirm-row">
          <span className="wl-confirm-row__label">Gas (est.)</span>
          <span className="wl-confirm-row__value">
            {gasEstimate?.gas_eth ? `${parseFloat(gasEstimate.gas_eth).toFixed(8)} ETH` : '—'}
          </span>
        </div>
        <div className="wl-confirm-row">
          <span className="wl-confirm-row__label">Total</span>
          <span className="wl-confirm-row__value wl-confirm-row__value--bold">
            {gasEstimate?.total_eth
              ? `${parseFloat(gasEstimate.total_eth).toFixed(8)} ETH`
              : `${parseFloat(amount).toFixed(6)} ETH + gas`}
          </span>
        </div>
        <div className="wl-confirm-row">
          <span className="wl-confirm-row__label">Network</span>
          <span className="wl-confirm-row__value">Ethereum mainnet</span>
        </div>
      </div>

      <div className="wl-field" style={{ marginTop: '24px' }}>
        <label className="wl-field__label" htmlFor="confirm-text">
          Type <strong>send</strong> to confirm
        </label>
        <input
          id="confirm-text"
          className="wl-input"
          type="text"
          placeholder="send"
          value={confirmText}
          onChange={e => { setConfirmText(e.target.value); setError(''); }}
          autoComplete="off"
          spellCheck="false"
        />
      </div>

      {error && <p className="wl-error">{error}</p>}

      <button
        className="wl-submit-btn wl-submit-btn--danger"
        onClick={handleSend}
        disabled={submitting || confirmText.trim().toLowerCase() !== 'send'}
      >
        {submitting ? 'Broadcasting…' : 'Send ETH'}
      </button>
    </div>
  );

  /* ── Gas estimate review ── */
  if (step === 'gas') return (
    <div className="wl-page">
      <div className="wl-nav">
        <button className="wl-nav__back" onClick={() => setStep('form')}><ArrowLeftIcon /></button>
        <h1 className="wl-nav__title">Gas estimate</h1>
      </div>

      <div className="wl-confirm-card">
        <div className="wl-confirm-row">
          <span className="wl-confirm-row__label">To</span>
          <span className="wl-confirm-row__value wl-confirm-row__value--mono">{truncateAddress(toAddress)}</span>
        </div>
        <div className="wl-confirm-row wl-confirm-row--large">
          <span className="wl-confirm-row__label">Amount</span>
          <span className="wl-confirm-row__value">{parseFloat(amount).toFixed(6)} ETH</span>
        </div>
        <div className="wl-confirm-row">
          <span className="wl-confirm-row__label">Estimated gas</span>
          <span className="wl-confirm-row__value">
            {gasEstimate?.gas_eth ? `${parseFloat(gasEstimate.gas_eth).toFixed(8)} ETH` : '—'}
            {gasEstimate?.gas_gwei && (
              <span className="wl-confirm-row__sub"> ({gasEstimate.gas_gwei} Gwei)</span>
            )}
          </span>
        </div>
        <div className="wl-confirm-row">
          <span className="wl-confirm-row__label">Total (est.)</span>
          <span className="wl-confirm-row__value wl-confirm-row__value--bold">
            {gasEstimate?.total_eth ? `${parseFloat(gasEstimate.total_eth).toFixed(8)} ETH` : '—'}
          </span>
        </div>
      </div>

      <p className="wl-gas-note">
        Gas prices fluctuate. The actual fee may differ slightly at broadcast time.
      </p>

      <button className="wl-submit-btn" onClick={() => setStep('confirm')}>
        Proceed to confirm
      </button>
    </div>
  );

  /* ── Form ── */
  return (
    <div className="wl-page">
      <div className="wl-nav">
        <button className="wl-nav__back" onClick={() => navigate('/wallet')}><ArrowLeftIcon /></button>
        <h1 className="wl-nav__title">Send on-chain</h1>
      </div>

      {onChainBalance != null && (
        <p className="wl-available">
          On-chain balance: <strong>{parseFloat(onChainBalance).toFixed(6)} ETH</strong>
          <span className="wl-available__badge wl-available__badge--onchain">mainnet</span>
        </p>
      )}

      <div className="wl-warn-banner">
        <WarnIcon />
        <span>On-chain transactions are irreversible and require gas fees.</span>
      </div>

      <div className="wl-form">
        <div className="wl-field">
          <label className="wl-field__label" htmlFor="to-address">To address</label>
          <input
            id="to-address"
            className={`wl-input wl-input--mono ${toAddress && !isValidEthAddress(toAddress) ? 'wl-input--error' : ''}`}
            type="text"
            placeholder="0x…"
            value={toAddress}
            onChange={e => { setToAddress(e.target.value.trim()); setError(''); }}
            autoComplete="off"
            spellCheck="false"
          />
          {toAddress && !isValidEthAddress(toAddress) && (
            <span className="wl-field__hint wl-field__hint--error">Invalid Ethereum address</span>
          )}
          {toAddress && isValidEthAddress(toAddress) && (
            <span className="wl-field__hint wl-field__hint--ok">✓ Valid address</span>
          )}
        </div>

        <div className="wl-field">
          <label className="wl-field__label" htmlFor="onchain-amount">Amount (ETH)</label>
          <div className="wl-amount-wrap">
            <input
              id="onchain-amount"
              className="wl-input wl-input--amount"
              type="number"
              min="0"
              step="0.000001"
              placeholder="0.000000"
              value={amount}
              onChange={e => { setAmount(e.target.value); setError(''); }}
            />
            {onChainBalance != null && (
              <button
                type="button"
                className="wl-amount-max"
                onClick={() => setAmount(parseFloat(onChainBalance).toFixed(6))}
              >
                Max
              </button>
            )}
          </div>
        </div>

        {error && <p className="wl-error">{error}</p>}

        <button
          className="wl-submit-btn"
          onClick={handleEstimateGas}
          disabled={gasLoading}
        >
          {gasLoading ? 'Estimating gas…' : 'Estimate gas & review'}
        </button>
      </div>
    </div>
  );
}