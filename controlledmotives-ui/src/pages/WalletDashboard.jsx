import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import './Wallet.css';

const CopyIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/>
  </svg>
);
const DepositIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="12" y1="2" x2="12" y2="22"/><path d="M17 7l-5 5-5-5"/>
  </svg>
);
const SendIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>
  </svg>
);
const HistoryIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="12 8 12 12 14 14"/><path d="M3.05 11a9 9 0 1 0 .5-4.5"/>
    <polyline points="3 3 3 7 7 7"/>
  </svg>
);
const ExternalIcon = () => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>
  </svg>
);
const RefreshIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
  </svg>
);

// Add this icon near the top with the other icons
const CashOutIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="6" width="20" height="12" rx="2"/>
    <path d="M22 10H2"/><circle cx="12" cy="14" r="2"/>
  </svg>
);

function truncateAddress(addr) {
  if (!addr) return '';
  return addr.slice(0, 6) + '\u2026' + addr.slice(-4);
}

function fmtUSD(amount) {
  if (amount == null) return '\u2014';
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(parseFloat(amount));
}

function ethEquiv(usdAmount, ethPriceUsd) {
  if (usdAmount == null || !ethPriceUsd) return null;
  return (parseFloat(usdAmount) / parseFloat(ethPriceUsd)).toFixed(6);
}

export default function WalletDashboard() {
  const [wallet,     setWallet]     = useState(null);
  const [onChain,    setOnChain]    = useState(null);
  const [recentTxns, setRecentTxns] = useState([]);
  const [loading,    setLoading]    = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [copied,     setCopied]     = useState(false);
  const navigate = useNavigate();

  const load = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    try {
      const [walletData, txnData] = await Promise.allSettled([
        api.getWallet(),
        api.getTransactions({ limit: 5 }),
      ]);

      if (walletData.status === 'fulfilled') {
        setWallet(walletData.value);
        api.getOnChainBalance()
          .then(d => setOnChain(d))
          .catch(() => setOnChain(null));
      }

      if (txnData.status === 'fulfilled') {
        const raw = txnData.value;
        setRecentTxns(Array.isArray(raw) ? raw : (raw?.results || []));
      }
    } catch (err) {
      if (err?.message?.includes('401')) {
        localStorage.removeItem('access_token');
        navigate('/login');
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [navigate]);

  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) { navigate('/login'); return; }
    load();
  }, [load, navigate]);

  const copyAddress = async () => {
    if (!wallet?.address) return;
    try {
      await navigator.clipboard.writeText(wallet.address);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {}
  };

  if (loading) return (
    <div className="wl-page">
      <div className="wl-skel-balance" />
      <div className="wl-skel-actions" />
      <div className="wl-skel-list" />
    </div>
  );

  const ethEquivInternal = ethEquiv(wallet?.usd_balance, wallet?.eth_price_usd);
  const ethEquivOnchain  = onChain?.balance_eth != null && wallet?.eth_price_usd
    ? fmtUSD(parseFloat(onChain.balance_eth) * parseFloat(wallet.eth_price_usd))
    : null;

  return (
    <div className="wl-page">

      {/* Balance header */}
      <div className="wl-hero">
        <div className="wl-hero__label">Your wallet</div>

        {wallet?.address && (
          <button className="wl-address" onClick={copyAddress} title="Copy full address">
            <span className="wl-address__text">{truncateAddress(wallet.address)}</span>
            <span className={'wl-address__icon' + (copied ? ' wl-address__icon--copied' : '')}>
              {copied ? '\u2713' : <CopyIcon />}
            </span>
          </button>
        )}

        <div className="wl-balances">

          {/* Internal — USD primary */}
          <div className="wl-balance-card wl-balance-card--internal">
            <span className="wl-balance-card__label">Internal balance</span>
            <span className="wl-balance-card__amount">
              {wallet?.usd_balance != null ? fmtUSD(wallet.usd_balance) : '\u2014'}
            </span>
            <span className="wl-balance-card__sublabel">
              {ethEquivInternal != null ? ('\u2248 ' + ethEquivInternal + ' ETH \u00b7 ') : ''}
              Instant &middot; no gas
            </span>
          </div>

          {/* On-chain — ETH primary */}
          <div className="wl-balance-card wl-balance-card--onchain">
            <span className="wl-balance-card__label">On-chain balance</span>
            <span className="wl-balance-card__amount">
              {onChain?.balance_eth != null
                ? (parseFloat(onChain.balance_eth).toFixed(6) + ' ETH')
                : <span className="wl-balance-card__fetching">Fetching&hellip;</span>}
            </span>
            <span className="wl-balance-card__sublabel">
              {ethEquivOnchain != null ? ('\u2248 ' + ethEquivOnchain + ' \u00b7 ') : ''}
              Live &middot; Ethereum mainnet
              {wallet?.address && (
                <a
                  href={'https://etherscan.io/address/' + wallet.address}

                  target="_blank"
                  rel="noopener noreferrer"
                  className="wl-etherscan-link"
                  onClick={e => e.stopPropagation()}
                >
                  <ExternalIcon />
                </a>
              )}
            </span>
          </div>

        </div>
      </div>

      {/* Quick actions */}
      <div className="wl-actions">
      <Link to="/wallet/deposit" className="wl-action-btn wl-action-btn--primary">
          <DepositIcon /> Deposit
        </Link>
        <Link to="/wallet/send" className="wl-action-btn wl-action-btn--primary">
          <SendIcon /> Send to user
        </Link>
        <Link to="/wallet/send-onchain" className="wl-action-btn wl-action-btn--secondary">
          <SendIcon /> Send on-chain
        </Link>
        <Link to="/wallet/cash-out" className="wl-action-btn wl-action-btn--cashout">
          <CashOutIcon /> Cash out
        </Link>
        <Link to="/wallet/history" className="wl-action-btn wl-action-btn--ghost">
          <HistoryIcon /> History
        </Link>
        <button
          className={'wl-action-btn wl-action-btn--ghost' + (refreshing ? ' wl-action-btn--spinning' : '')}
          onClick={() => load(true)}
          disabled={refreshing}
          aria-label="Refresh balances"
        >
          <RefreshIcon />
          {refreshing ? 'Refreshing\u2026' : 'Refresh'}
        </button>
      </div>

      {/* Recent transactions */}
      <div className="wl-section">
        <div className="wl-section__header">
          <h2 className="wl-section__title">Recent activity</h2>
          <Link to="/wallet/history" className="wl-section__link">See all</Link>
        </div>

        {recentTxns.length > 0 ? (
          <ul className="wl-txn-list">
            {recentTxns.map((txn, i) => (
              <TxnRow key={txn.id || i} txn={txn} />
            ))}
          </ul>
        ) : (
          <div className="wl-empty">
            <p>No transactions yet.</p>
            <Link to="/wallet/send" className="ig-btn ig-btn--link">Make your first transfer</Link>
          </div>
        )}
      </div>

    </div>
  );
}

function TxnRow({ txn }) {
  const isCredit   = txn.direction === 'credit' || txn.type === 'receive';
  const isOnChain  = txn.tx_hash != null;
  const amountSign = isCredit ? '+' : '-';

  const displayAmount = txn.amount_usd != null
    ? fmtUSD(txn.amount_usd)
    : txn.amount != null
      ? fmtUSD(txn.amount)
      : null;

  const label = txn.counterparty_username || txn.to_address
    ? (isCredit
        ? ('From ' + (txn.counterparty_username || truncateAddress(txn.from_address)))
        : ('To '   + (txn.counterparty_username || truncateAddress(txn.to_address))))
    : txn.description || (isOnChain ? 'On-chain transfer' : 'Internal transfer');

  return (
    <li className="wl-txn-row">
      <div className={'wl-txn-row__icon ' + (isCredit ? 'wl-txn-row__icon--credit' : 'wl-txn-row__icon--debit')}>
        {isCredit ? '\u2193' : '\u2191'}
      </div>
      <div className="wl-txn-row__info">
        <span className="wl-txn-row__label">{label}</span>
        <span className="wl-txn-row__meta">
          {isOnChain ? (
            <a
              href={'https://etherscan.io/tx/' + txn.tx_hash}
              target="_blank"
              rel="noopener noreferrer"
              className="wl-txn-row__hash"
            >
              {truncateAddress(txn.tx_hash)} <ExternalIcon />
            </a>
          ) : (
            <span className="wl-txn-row__badge">Internal</span>
          )}
          {txn.created_at && (
            <span className="wl-txn-row__date">
              {new Date(txn.created_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
            </span>
          )}
        </span>
      </div>
      {displayAmount != null && (
        <span className={'wl-txn-row__amount ' + (isCredit ? 'wl-txn-row__amount--credit' : 'wl-txn-row__amount--debit')}>
          {amountSign}{displayAmount}
        </span>
      )}
    </li>
  );
}