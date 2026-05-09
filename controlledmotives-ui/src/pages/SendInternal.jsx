import { useState, useEffect, useRef } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { api } from '../api';
import './Wallet.css';

const ArrowLeftIcon = () => (
  <svg
    width="20"
    height="20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <line x1="19" y1="12" x2="5" y2="12" />
    <polyline points="12 19 5 12 12 5" />
  </svg>
);

const SearchIcon = () => (
  <svg
    width="15"
    height="15"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <circle cx="11" cy="11" r="8" />
    <line x1="21" y1="21" x2="16.65" y2="16.65" />
  </svg>
);

export default function SendInternal() {
  const [balance, setBalance] = useState(null);

  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);

  const [recipient, setRecipient] = useState(null);

  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');

  const [step, setStep] = useState('form');
  const [submitting, setSubmitting] = useState(false);

  const [error, setError] = useState('');
  const [txResult, setTxResult] = useState(null);

  const searchTimer = useRef(null);

  const navigate = useNavigate();

  /* ───────────────────────────────────────────── */
  /* Auth + wallet load                           */
  /* ───────────────────────────────────────────── */

  useEffect(() => {
    const token = localStorage.getItem('access_token');

    if (!token) {
      navigate('/login');
      return;
    }

    api.getWallet()
      .then((d) => {
        setBalance(d?.internal_balance ?? null);
      })
      .catch(console.error);
  }, [navigate]);

  /* Cleanup debounce timer */

  useEffect(() => {
    return () => {
      if (searchTimer.current) {
        clearTimeout(searchTimer.current);
      }
    };
  }, []);

  /* ───────────────────────────────────────────── */
  /* Helpers                                       */
  /* ───────────────────────────────────────────── */

  const getInitials = (u) =>
    (u || '??').slice(0, 2).toUpperCase();

  const getColor = (u) => {
    const colors = [
      '#F5D6E8',
      '#D6F5EE',
      '#E8D6F5',
      '#F5EED6',
      '#D6E8F5',
    ];

    return colors[(u?.charCodeAt(0) ?? 0) % colors.length];
  };

  /* ───────────────────────────────────────────── */
  /* Search users                                  */
  /* ───────────────────────────────────────────── */

  const handleQueryChange = async (value) => {
    setQuery(value);
    setRecipient(null);

    if (searchTimer.current) {
      clearTimeout(searchTimer.current);
    }

    if (!value.trim()) {
      setResults([]);
      return;
    }

    searchTimer.current = setTimeout(async () => {
      try {
        setSearching(true);

        const response = await api.searchUsers(value);

        setResults(response?.results?.users || []);
      } catch (err) {
        console.error(err);
        setResults([]);
      } finally {
        setSearching(false);
      }
    }, 300);
  };

  const selectRecipient = (user) => {
    setRecipient(user);
    setQuery(user.username);
    setResults([]);
    setError('');
  };

  /* ───────────────────────────────────────────── */
  /* Validation                                    */
  /* ───────────────────────────────────────────── */

  const validate = () => {
    if (!recipient) {
      return 'Please select a recipient.';
    }

    const amt = parseFloat(amount);

    if (!amount || isNaN(amt) || amt <= 0) {
      return 'Enter a valid amount.';
    }

    if (
      balance != null &&
      amt > parseFloat(balance)
    ) {
      return 'Insufficient internal balance.';
    }

    return '';
  };

  /* ───────────────────────────────────────────── */
  /* Review                                         */
  /* ───────────────────────────────────────────── */

  const handleReview = () => {
    const err = validate();

    if (err) {
      setError(err);
      return;
    }

    setError('');
    setStep('confirm');
  };

  /* ───────────────────────────────────────────── */
  /* Confirm send                                  */
  /* ───────────────────────────────────────────── */

  const handleConfirm = async () => {
    setSubmitting(true);
    setError('');

    try {
      const result = await api.sendInternal({
        to_username: recipient.username,
        amount: parseFloat(amount),
        note: note || undefined,
      });

      setTxResult(result);
      setStep('success');
    } catch (err) {
      console.error(err);

      setError(
        err?.message ||
        'Transfer failed. Please try again.'
      );

      setStep('form');
    } finally {
      setSubmitting(false);
    }
  };

  /* ───────────────────────────────────────────── */
  /* Reset                                          */
  /* ───────────────────────────────────────────── */

  const reset = () => {
    setQuery('');
    setRecipient(null);
    setAmount('');
    setNote('');

    setStep('form');
    setTxResult(null);
    setError('');
  };

  /* ───────────────────────────────────────────── */
  /* Success screen                                 */
  /* ───────────────────────────────────────────── */

  if (step === 'success') {
    return (
      <div className="wl-page wl-page--centered">
        <div className="wl-success">
          <div className="wl-success__icon">✓</div>

          <h2 className="wl-success__title">
            Sent!
          </h2>

          <p className="wl-success__body">
            <strong>
              {parseFloat(amount).toFixed(6)} ETH
            </strong>{' '}
            sent to{' '}
            <strong>
              @{recipient?.username}
            </strong>{' '}
            instantly.
          </p>

          <p className="wl-success__sub">
            No gas fees — internal transfer.
          </p>

          <div className="wl-success__actions">
            <button
              className="wl-submit-btn"
              onClick={reset}
            >
              Send again
            </button>

            <Link
              to="/wallet"
              className="ig-btn ig-btn--secondary"
            >
              Back to wallet
            </Link>
          </div>
        </div>
      </div>
    );
  }

  /* ───────────────────────────────────────────── */
  /* Confirm screen                                 */
  /* ───────────────────────────────────────────── */

  if (step === 'confirm') {
    return (
      <div className="wl-page">
        <div className="wl-nav">
          <button
            className="wl-nav__back"
            onClick={() => setStep('form')}
          >
            <ArrowLeftIcon />
          </button>

          <h1 className="wl-nav__title">
            Confirm transfer
          </h1>
        </div>

        <div className="wl-confirm-card">
          <div className="wl-confirm-row">
            <span className="wl-confirm-row__label">
              To
            </span>

            <span className="wl-confirm-row__value">
              @{recipient?.username}
            </span>
          </div>

          <div className="wl-confirm-row wl-confirm-row--large">
            <span className="wl-confirm-row__label">
              Amount
            </span>

            <span className="wl-confirm-row__value">
              {parseFloat(amount).toFixed(6)} ETH
            </span>
          </div>

          {note && (
            <div className="wl-confirm-row">
              <span className="wl-confirm-row__label">
                Note
              </span>

              <span className="wl-confirm-row__value">
                {note}
              </span>
            </div>
          )}

          <div className="wl-confirm-row">
            <span className="wl-confirm-row__label">
              Gas fee
            </span>

            <span className="wl-confirm-row__value wl-confirm-row__value--green">
              Free
            </span>
          </div>

          <div className="wl-confirm-row">
            <span className="wl-confirm-row__label">
              Speed
            </span>

            <span className="wl-confirm-row__value">
              Instant
            </span>
          </div>
        </div>

        {error && (
          <p className="wl-error">{error}</p>
        )}

        <button
          className="wl-submit-btn"
          onClick={handleConfirm}
          disabled={submitting}
        >
          {submitting
            ? 'Sending…'
            : 'Confirm & send'}
        </button>
      </div>
    );
  }

  /* ───────────────────────────────────────────── */
  /* Form screen                                    */
  /* ───────────────────────────────────────────── */

  return (
    <div className="wl-page">
      <div className="wl-nav">
        <button
          className="wl-nav__back"
          onClick={() => navigate('/wallet')}
        >
          <ArrowLeftIcon />
        </button>

        <h1 className="wl-nav__title">
          Send to user
        </h1>
      </div>

      {balance != null && (
        <p className="wl-available">
          Available:{' '}
          <strong>
            {parseFloat(balance).toFixed(6)} ETH
          </strong>

          <span className="wl-available__badge">
            internal
          </span>
        </p>
      )}

      <div className="wl-form">

        {/* Recipient */}

        <div className="wl-field">
          <label
            className="wl-field__label"
            htmlFor="recipient-search"
          >
            Recipient
          </label>

          <div className="wl-search-wrap">
            <span className="wl-search-wrap__icon">
              <SearchIcon />
            </span>

            <input
              id="recipient-search"
              className="wl-input wl-input--search"
              type="text"
              placeholder="Search by username..."
              value={query}
              onChange={(e) =>
                handleQueryChange(e.target.value)
              }
              autoComplete="off"
            />

            {searching && (
              <span className="wl-search-wrap__spinner" />
            )}
          </div>

          {results.length > 0 && !recipient && (
            <ul className="wl-user-dropdown">
              {results.map((u) => (
                <li key={u.id || u.username}>
                  <button
                    type="button"
                    className="wl-user-option"
                    onClick={() =>
                      selectRecipient(u)
                    }
                  >
                    {u.profile_picture ? (
                      <img
                        src={u.profile_picture}
                        alt={u.username}
                        className="wl-user-option__avatar"
                      />
                    ) : (
                      <div
                        className="wl-user-option__avatar wl-user-option__avatar--placeholder"
                        style={{
                          backgroundColor:
                            getColor(u.username),
                        }}
                      >
                        {getInitials(u.username)}
                      </div>
                    )}

                    <div className="wl-user-option__meta">
                      <span className="wl-user-option__name">
                        @{u.username}
                      </span>

                      {u.display_name && (
                        <span className="wl-user-option__display">
                          {u.display_name}
                        </span>
                      )}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {recipient && (
            <div className="wl-selected-user">
              {recipient.profile_picture ? (
                <img
                  src={recipient.profile_picture}
                  alt={recipient.username}
                  className="wl-user-option__avatar"
                />
              ) : (
                <div
                  className="wl-user-option__avatar wl-user-option__avatar--placeholder"
                  style={{
                    backgroundColor: getColor(
                      recipient.username
                    ),
                  }}
                >
                  {getInitials(
                    recipient.username
                  )}
                </div>
              )}

              <span className="wl-user-option__name">
                @{recipient.username}
              </span>

              <button
                type="button"
                className="wl-selected-user__clear"
                onClick={() => {
                  setRecipient(null);
                  setQuery('');
                }}
              >
                ✕
              </button>
            </div>
          )}
        </div>

        {/* Amount */}

        <div className="wl-field">
          <label
            className="wl-field__label"
            htmlFor="amount"
          >
            Amount (ETH)
          </label>

          <div className="wl-amount-wrap">
            <input
              id="amount"
              className="wl-input wl-input--amount"
              type="number"
              min="0"
              step="0.000001"
              placeholder="0.000000"
              value={amount}
              onChange={(e) => {
                setAmount(e.target.value);
                setError('');
              }}
            />

            {balance != null && (
              <button
                type="button"
                className="wl-amount-max"
                onClick={() =>
                  setAmount(
                    parseFloat(balance).toFixed(6)
                  )
                }
              >
                Max
              </button>
            )}
          </div>
        </div>

        {/* Note */}

        <div className="wl-field">
          <label
            className="wl-field__label"
            htmlFor="note"
          >
            Note{' '}
            <span className="wl-field__optional">
              (optional)
            </span>
          </label>

          <input
            id="note"
            className="wl-input"
            type="text"
            placeholder="What's this for?"
            maxLength={100}
            value={note}
            onChange={(e) =>
              setNote(e.target.value)
            }
          />
        </div>

        {error && (
          <p className="wl-error">{error}</p>
        )}

        <button
          className="wl-submit-btn"
          onClick={handleReview}
        >
          Review transfer
        </button>
      </div>
    </div>
  );
}