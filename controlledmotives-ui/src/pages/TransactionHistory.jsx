import { useState, useEffect, useCallback } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { api } from '../api';
import './Wallet.css';

const ArrowLeftIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>
  </svg>
);

const ExternalIcon = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>
  </svg>
);

const FILTERS = [
  { label: 'All',      value: 'all'      },
  { label: 'Internal', value: 'internal' },
  { label: 'On-chain', value: 'onchain'  },
  { label: 'Received', value: 'credit'   },
  { label: 'Sent',     value: 'debit'    },
];

function truncateAddress(addr) {
  if (!addr) return '';
  return `${addr.slice(0, 6)}…${addr.slice(-4)}`;
}

function formatDate(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleString(undefined, {
    month: 'short', day: 'numeric', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

export default function TransactionHistory() {
  const [txns,     setTxns]     = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [loadMore, setLoadMore] = useState(false);
  const [nextPage, setNextPage] = useState(null);
  const [filter,   setFilter]   = useState('all');
  const [expanded, setExpanded] = useState(null);
  const navigate = useNavigate();

  const fetchTxns = useCallback(async (fil = 'all', pageUrl = null, append = false) => {
    if (!append) setLoading(true); else setLoadMore(true);
    try {
      const params = {};
      if (fil === 'internal') params.type = 'internal';
      if (fil === 'onchain')  params.type = 'onchain';
      if (fil === 'credit')   params.direction = 'credit';
      if (fil === 'debit')    params.direction = 'debit';

      const data = pageUrl
        ? await api.getUrl(pageUrl)
        : await api.getTransactions(params);

      const rows = Array.isArray(data) ? data : (data?.results || []);
      setTxns(prev => append ? [...prev, ...rows] : rows);
      setNextPage(data?.next || null);
    } catch (err) {
      if (err?.message?.includes('401')) {
        localStorage.removeItem('access_token');
        navigate('/login');
      }
    } finally {
      setLoading(false);
      setLoadMore(false);
    }
  }, [navigate]);

  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) { navigate('/login'); return; }
    fetchTxns(filter);
  }, [filter, fetchTxns, navigate]);

  const handleFilterChange = (val) => {
    setFilter(val);
    setExpanded(null);
    // fetchTxns called via useEffect on filter change
  };

  const grouped = groupByDate(txns);

  return (
    <div className="wl-page">
      <div className="wl-nav">
        <button className="wl-nav__back" onClick={() => navigate('/wallet')}><ArrowLeftIcon /></button>
        <h1 className="wl-nav__title">Transaction history</h1>
      </div>

      {/* Filter chips */}
      <div className="wl-filters">
        {FILTERS.map(f => (
          <button
            key={f.value}
            className={`wl-filter-chip ${filter === f.value ? 'wl-filter-chip--active' : ''}`}
            onClick={() => handleFilterChange(f.value)}
          >
            {f.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="wl-txn-skeleton">
          {[1,2,3,4,5].map(i => <div key={i} className="wl-txn-skel-row" />)}
        </div>
      ) : txns.length === 0 ? (
        <div className="wl-empty">
          <p>No transactions found.</p>
          <Link to="/wallet/send" className="ig-btn ig-btn--link">Make your first transfer</Link>
        </div>
      ) : (
        <>
          {grouped.map(({ date, rows }) => (
            <div key={date} className="wl-txn-group">
              <div className="wl-txn-group__date">{date}</div>
              <ul className="wl-txn-list">
                {rows.map((txn, i) => {
                  const id        = txn.id || i;
                  const isOpen    = expanded === id;
                  const isCredit  = txn.direction === 'credit' || txn.type === 'receive';
                  const isOnChain = txn.tx_hash != null;
                  const label     = isCredit
                    ? `From ${txn.counterparty_username || truncateAddress(txn.from_address) || 'unknown'}`
                    : `To ${txn.counterparty_username || truncateAddress(txn.to_address) || 'unknown'}`;

                  return (
                    <li key={id}>
                      <button
                        className={`wl-txn-row wl-txn-row--btn ${isOpen ? 'wl-txn-row--open' : ''}`}
                        onClick={() => setExpanded(isOpen ? null : id)}
                      >
                        <div className={`wl-txn-row__icon ${isCredit ? 'wl-txn-row__icon--credit' : 'wl-txn-row__icon--debit'}`}>
                          {isCredit ? '↓' : '↑'}
                        </div>
                        <div className="wl-txn-row__info">
                          <span className="wl-txn-row__label">{label}</span>
                          <span className="wl-txn-row__meta">
                            <span className={`wl-txn-row__badge ${isOnChain ? 'wl-txn-row__badge--onchain' : ''}`}>
                              {isOnChain ? 'On-chain' : 'Internal'}
                            </span>
                            <span className="wl-txn-row__time">
                              {new Date(txn.created_at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}
                            </span>
                          </span>
                        </div>
                        <span className={`wl-txn-row__amount ${isCredit ? 'wl-txn-row__amount--credit' : 'wl-txn-row__amount--debit'}`}>
                          {isCredit ? '+' : '-'}{parseFloat(txn.amount).toFixed(6)} ETH
                        </span>
                      </button>

                      {/* Expanded detail */}
                      {isOpen && (
                        <div className="wl-txn-detail">
                          <div className="wl-txn-detail__row">
                            <span>Full amount</span>
                            <span>{txn.amount} ETH</span>
                          </div>
                          <div className="wl-txn-detail__row">
                            <span>Time</span>
                            <span>{formatDate(txn.created_at)}</span>
                          </div>
                          {txn.note && (
                            <div className="wl-txn-detail__row">
                              <span>Note</span>
                              <span>{txn.note}</span>
                            </div>
                          )}
                          {isOnChain && txn.tx_hash && (
                            <div className="wl-txn-detail__row">
                              <span>Tx hash</span>
                              <a
                                href={`https://etherscan.io/tx/${txn.tx_hash}`}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="wl-txn-row__hash"
                              >
                                {truncateAddress(txn.tx_hash)} <ExternalIcon />
                              </a>
                            </div>
                          )}
                          {txn.gas_used && (
                            <div className="wl-txn-detail__row">
                              <span>Gas paid</span>
                              <span>{txn.gas_used} ETH</span>
                            </div>
                          )}
                          {txn.to_address && (
                            <div className="wl-txn-detail__row">
                              <span>To address</span>
                              <span className="wl-txn-detail__mono">{txn.to_address}</span>
                            </div>
                          )}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}

          {nextPage && (
            <button
              className="wl-load-more"
              onClick={() => fetchTxns(filter, nextPage, true)}
              disabled={loadMore}
            >
              {loadMore ? 'Loading…' : 'Load more'}
            </button>
          )}
        </>
      )}
    </div>
  );
}

/* Group transaction rows by calendar date */
function groupByDate(txns) {
  const map = new Map();
  txns.forEach(txn => {
    const d = txn.created_at
      ? new Date(txn.created_at).toLocaleDateString(undefined, { month: 'long', day: 'numeric', year: 'numeric' })
      : 'Unknown date';
    if (!map.has(d)) map.set(d, []);
    map.get(d).push(txn);
  });
  return Array.from(map.entries()).map(([date, rows]) => ({ date, rows }));
}