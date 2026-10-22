// src/components/SwitchAccountModal.jsx
import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  getAccounts,
  getActiveUsername,
  switchToAccount,
  removeAccount,
  addAnotherAccount,
} from '../lib/accounts';

const getInitials = u => (u || '??').slice(0, 2).toUpperCase();
const getAvatarColor = u => {
  const colors = ['#F5D6E8', '#D6F5EE', '#E8D6F5', '#F5EED6', '#D6E8F5'];
  return colors[(u?.charCodeAt(0) ?? 0) % colors.length];
};

export default function SwitchAccountModal({ onClose }) {
  const [accounts, setAccounts] = useState(getAccounts);
  const active = getActiveUsername();

  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [onClose]);

  const handleRemove = (e, username) => {
    e.stopPropagation();
    removeAccount(username);          // reloads if it was the active account
    setAccounts(getAccounts());
  };

  return createPortal(
    <div className="suggestions-modal-overlay" onClick={onClose} role="presentation">
      <div
        className="suggestions-modal"
        onClick={e => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="Switch account"
      >
        <div className="suggestions-modal-header">
          Switch account
          <button className="suggestions-modal-close" onClick={onClose} aria-label="Close">
            &times;
          </button>
        </div>

        <div className="suggestions-modal-list">
          {accounts.length === 0 && (
            <p className="suggestions-modal-empty">No saved accounts yet.</p>
          )}

          {accounts.map(a => {
            const isActive = a.username === active;
            return (
              <div
                key={a.username}
                className={`rs-suggest switch-row${isActive ? ' switch-row--active' : ''}`}
                onClick={() => !isActive && switchToAccount(a)}
                role="button"
                tabIndex={0}
                onKeyDown={e => { if (!isActive && (e.key === 'Enter' || e.key === ' ')) switchToAccount(a); }}
              >
                <div
                  className="rs-suggest-av"
                  style={{
                    background: a.avatar ? 'transparent' : getAvatarColor(a.username),
                    overflow: 'hidden', display: 'flex', alignItems: 'center', justifyContent: 'center',
                  }}
                >
                  {a.avatar
                    ? <img src={a.avatar} alt={a.username}
                           style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }} />
                    : getInitials(a.username)}
                </div>

                <div className="rs-suggest-info">
                  <span className="rs-suggest-name">{a.username}</span>
                  <span className="rs-suggest-sub">{isActive ? 'current account' : 'tap to switch'}</span>
                </div>

                <button
                  className="switch-row-remove"
                  onClick={e => handleRemove(e, a.username)}
                  aria-label={`Remove ${a.username}`}
                  title="Remove from this device"
                >
                  &times;
                </button>
              </div>
            );
          })}
        </div>

        <button className="switch-add-btn" onClick={addAnotherAccount}>
          + Add another account
        </button>
      </div>
    </div>,
    document.body
  );
}