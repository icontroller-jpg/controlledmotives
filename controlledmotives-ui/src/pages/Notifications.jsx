import { useEffect, useState } from 'react';
import { api } from '../api';
import './Notifications.css';

function timeAgo(dateStr) {
  const diff = Math.floor((Date.now() - new Date(dateStr)) / 1000);
  if (diff < 60)     return 'just now';
  if (diff < 3600)   return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400)  return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
  return new Date(dateStr).toLocaleDateString();
}

/* ── Icons ── */
const FlowerIcon = () => (
  <svg width="8" height="8" viewBox="0 0 10 10" fill="none">
    <circle cx="5" cy="5" r="1.5" fill="white" />
    <ellipse cx="5" cy="2"  rx="1.2" ry="1.6" fill="white" />
    <ellipse cx="5" cy="8"  rx="1.2" ry="1.6" fill="white" />
    <ellipse cx="2" cy="5"  rx="1.6" ry="1.2" fill="white" />
    <ellipse cx="8" cy="5"  rx="1.6" ry="1.2" fill="white" />
  </svg>
);

const FollowIcon = () => (
  <svg width="8" height="8" viewBox="0 0 10 10" fill="none">
    <circle cx="4" cy="3.5" r="1.8" fill="white" />
    <path d="M1 9c0-2 1.3-3 3-3s3 1 3 3" stroke="white" strokeWidth="1.2" strokeLinecap="round" fill="none" />
    <path d="M8 4v4M6 6h4" stroke="white" strokeWidth="1.2" strokeLinecap="round" />
  </svg>
);

const GalleryInviteIcon = () => (
  <svg width="8" height="8" viewBox="0 0 10 10" fill="none">
    <path d="M1 9V4.5L5 1.5l4 3V9H6.5V6.5h-3V9H1z" fill="white" />
  </svg>
);

const BackIcon = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
    <path d="M7.5 2L3.5 6l4 4" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

const BellIcon = () => (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
    <path d="M8 2C5.8 2 4 3.8 4 6v4l-1.5 2h11L12 10V6c0-2.2-1.8-4-4-4z" stroke="#534AB7" strokeWidth="1" fill="none" />
    <path d="M6.5 13.5a1.5 1.5 0 003 0" stroke="#534AB7" strokeWidth="1" fill="none" />
  </svg>
);

const ArtworkPlaceholder = () => (
  <svg width="48" height="48" viewBox="0 0 48 48" fill="none" style={{ opacity: 0.35 }}>
    <circle cx="24" cy="24" r="8"  fill="#534AB7" />
    <ellipse cx="24" cy="10" rx="6" ry="8"  fill="#534AB7" />
    <ellipse cx="24" cy="38" rx="6" ry="8"  fill="#534AB7" />
    <ellipse cx="10" cy="24" rx="8" ry="6"  fill="#534AB7" />
    <ellipse cx="38" cy="24" rx="8" ry="6"  fill="#534AB7" />
  </svg>
);

/* ── Notification type helpers ── */
function notifIcon(type) {
  if (type === 'flower')         return <FlowerIcon />;
  if (type === 'gallery_invite') return <GalleryInviteIcon />;
  return <FollowIcon />;
}

function notifText(n) {
  if (n.notif_type === 'flower')         return 'flowered your artwork';
  if (n.notif_type === 'gallery_invite') return n.message || 'invited you to join their gallery roster';
  return 'started following you';
}

function notifTypeLabel(type) {
  if (type === 'flower')         return 'Flower';
  if (type === 'gallery_invite') return 'Gallery Invite';
  return 'Follow';
}

/* ── Avatar ── */
function Avatar({ username, type }) {
  const initials = username ? username.slice(0, 2).toUpperCase() : '??';
  const iconType = type === 'gallery_invite' ? 'gallery' : type;
  return (
    <div className="notif-avatar-wrap">
      <div className={`notif-avatar avatar-${iconType}`}>{initials}</div>
      <div className={`notif-type-icon icon-${iconType}`}>
        {notifIcon(type)}
      </div>
    </div>
  );
}

/* ── Inline Accept/Decline for gallery invites ── */
function GalleryInviteActions({ notif, onActioned }) {
  const [status,  setStatus]  = useState(null); // null | 'loading' | 'accepted' | 'declined' | 'error'
  const [invites, setInvites] = useState(null); // fetched pending invites

  // Fetch the pending invite id that matches this notification's actor
  useEffect(() => {
    api.getGalleryInvitesPending()
      .then(data => {
        const list = data?.results || data || [];
        setInvites(Array.isArray(list) ? list : []);
      })
      .catch(() => setInvites([]));
  }, []);

  async function respond(action) {
    if (!invites) return;
    const match = invites.find(
      inv => inv.username === notif.actor_username ||
             inv.gallery_name === notif.actor_username
    );
    if (!match) {
      setStatus('error');
      return;
    }
    setStatus('loading');
    try {
      if (action === 'accept') {
        await api.acceptGalleryInvite(match.id);
        setStatus('accepted');
      } else {
        await api.declineGalleryInvite(match.id);
        setStatus('declined');
      }
      onActioned?.();
    } catch {
      setStatus('error');
    }
  }

  if (status === 'accepted') return <p className="notif-invite-status notif-invite-status--accepted">✓ Joined the gallery</p>;
  if (status === 'declined') return <p className="notif-invite-status notif-invite-status--declined">Invitation declined</p>;
  if (status === 'error')    return <p className="notif-invite-status notif-invite-status--error">Something went wrong</p>;
  if (status === 'loading' || invites === null) return <span className="notif-invite-spinner" />;

  return (
    <div className="notif-invite-actions" onClick={e => e.stopPropagation()}>
      <button className="notif-invite-btn notif-invite-btn--accept" onClick={() => respond('accept')}>
        Accept
      </button>
      <button className="notif-invite-btn notif-invite-btn--decline" onClick={() => respond('decline')}>
        Decline
      </button>
    </div>
  );
}

/* ── Detail panel ── */
function NotifDetail({ notif, onBack, onDelete }) {
  if (!notif) return null;
  const isFlower  = notif.notif_type === 'flower';
  const isInvite  = notif.notif_type === 'gallery_invite';

  return (
    <div className="notif-detail">
      <div className="notif-detail-header">
        <button className="notif-back-btn" onClick={onBack}>
          <BackIcon /> Back
        </button>
        <span className="notif-detail-title">Detail</span>
        <div style={{ width: 40 }} />
      </div>

      <div className="notif-detail-hero">
        <div className={`notif-detail-avatar avatar-${isInvite ? 'gallery' : notif.notif_type}`}>
          {notif.actor_username?.slice(0, 2).toUpperCase()}
        </div>
        <div>
          <p className="notif-detail-name">{notif.actor_username}</p>
          <p className="notif-detail-sub">
            {isFlower  ? 'Flowered your artwork' :
             isInvite  ? 'Invited you to join their gallery' :
                         'Started following you'}
            {' · '}{timeAgo(notif.created_at)}
          </p>
        </div>
      </div>

      {isInvite && (
        <div className="notif-detail-section">
          <p className="notif-detail-label">Gallery Invitation</p>
          <p style={{ fontSize: 13, color: '#666', margin: '8px 0 16px', lineHeight: 1.5 }}>
            {notif.message || `${notif.actor_username} invited you to join their gallery roster.`}
          </p>
          <GalleryInviteActions notif={notif} onActioned={onBack} />
        </div>
      )}

      {isFlower && notif.artwork_title && (
        <div className="notif-detail-section">
          <p className="notif-detail-label">Artwork</p>
          <div className="notif-artwork-thumb"><ArtworkPlaceholder /></div>
          <p className="notif-artwork-title">{notif.artwork_title}</p>
          <p className="notif-artwork-sub">Digital · 2024</p>
        </div>
      )}

      <div className="notif-detail-section">
        <p className="notif-detail-label">Info</p>
        <div className="notif-detail-row">
          <span className="notif-detail-row-label">From</span>
          <span className="notif-detail-row-val">{notif.actor_username}</span>
        </div>
        <div className="notif-detail-row">
          <span className="notif-detail-row-label">Type</span>
          <span className="notif-detail-row-val">{notifTypeLabel(notif.notif_type)}</span>
        </div>
        <div className="notif-detail-row">
          <span className="notif-detail-row-label">Received</span>
          <span className="notif-detail-row-val">{timeAgo(notif.created_at)}</span>
        </div>
      </div>

      {!isInvite && (
        <div className="notif-detail-actions">
          <button className="notif-cta-btn notif-cta-primary">
            {isFlower ? 'View artwork' : 'View profile'}
          </button>
          <button className="notif-cta-btn notif-cta-secondary" onClick={() => { onDelete(notif.id); onBack(); }}>
            Dismiss
          </button>
        </div>
      )}

      {isInvite && (
        <div className="notif-detail-actions">
          <button className="notif-cta-btn notif-cta-secondary" onClick={() => { onDelete(notif.id); onBack(); }}>
            Dismiss
          </button>
        </div>
      )}
    </div>
  );
}

/* ── Main component ── */
export default function Notifications({ isOpen = true, onClose }) {
  const [items,     setItems]     = useState([]);
  const [loading,   setLoading]   = useState(true);
  const [error,     setError]     = useState(null);
  const [selected,  setSelected]  = useState(null);
  const [isDesktop, setIsDesktop] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia('(min-width: 769px)');
    setIsDesktop(mq.matches);
    const handler = (e) => setIsDesktop(e.matches);
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  }, []);

  useEffect(() => {
    api.getNotifications()
      .then(r => setItems(r.results ?? r))
      .catch(() => setError('Failed to load notifications.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const handleKey = (e) => { if (e.key === 'Escape' && onClose) onClose(); };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [onClose]);

  const markAllRead = () =>
    api.markAllNotificationsRead()
      .then(() => setItems(prev => prev.map(n => ({ ...n, read: true }))))
      .catch(() => {}); // session-expiry already redirects via the api layer; anything else just leaves items as-is

  const clearAll = () =>
    api.clearAllNotifications()
      .then(() => setItems([]))
      .catch(() => {});

  const deleteOne = (id) =>
    api.deleteNotification(id)
      .then(() => setItems(prev => prev.filter(n => n.id !== id)))
      .catch(() => {});

  const openDetail = (notif) => {
    if (!notif.read) {
      api.markNotificationRead(notif.id).catch(() => {});
      setItems(prev => prev.map(n => n.id === notif.id ? { ...n, read: true } : n));
    }
    setSelected(notif);
  };

  const unreadCount = items.filter(n => !n.read).length;

  const panel = (() => {
    if (loading) return (
      <div className="notif-page">
        <div className="notif-loading">
          <div className="notif-skeleton" />
          <div className="notif-skeleton" />
          <div className="notif-skeleton" />
          <div className="notif-skeleton" />
        </div>
      </div>
    );

    if (error) return (
      <div className="notif-page">
        <div className="notif-empty"><p>{error}</p></div>
      </div>
    );

    if (selected) return (
      <div className="notif-page">
        <NotifDetail
          notif={selected}
          onBack={() => setSelected(null)}
          onDelete={(id) => { deleteOne(id); setSelected(null); }}
        />
      </div>
    );

    return (
      <div className="notif-page">
        <div className="notif-header">
          <div className="notif-header-left">
            <span className="notif-title">Notifications</span>
            {unreadCount > 0 && (
              <span className="notif-count-badge">{unreadCount}</span>
            )}
          </div>
          <div className="notif-actions">
            {unreadCount > 0 && (
              <button onClick={markAllRead}>Mark all read</button>
            )}
            {items.length > 0 && (
              <button onClick={clearAll} className="notif-btn-danger">Clear all</button>
            )}
            {isDesktop && onClose && (
              <button className="notif-close-btn" onClick={onClose}>×</button>
            )}
          </div>
        </div>

        {items.length === 0 ? (
          <div className="notif-empty">
            <div className="notif-empty-icon"><BellIcon /></div>
            <p>All clear</p>
            <span>Flowers, follows, and gallery invites will show up here.</span>
          </div>
        ) : (
          <div className="notif-list">
            {items.map(n => (
              <div
                key={n.id}
                className={`notif-item ${!n.read ? 'unread' : ''} ${n.notif_type === 'gallery_invite' ? 'notif-item--invite' : ''}`}
                onClick={() => openDetail(n)}
              >
                <Avatar username={n.actor_username} type={n.notif_type} />
                <div className="notif-body">
                  <p>
                    <span className="notif-actor">{n.actor_username}</span>
                    {' '}{notifText(n)}
                  </p>
                  <span className="notif-time">{timeAgo(n.created_at)}</span>
                  {/* Inline quick-actions for invite — visible in list without opening detail */}
                  {n.notif_type === 'gallery_invite' && (
                    <GalleryInviteActions
                      notif={n}
                      onActioned={() => setItems(prev => prev.filter(x => x.id !== n.id))}
                    />
                  )}
                </div>
                <div className="notif-right">
                  {!n.read && <div className="notif-unread-dot" />}
                  <button
                    className="notif-delete-btn"
                    onClick={e => { e.stopPropagation(); deleteOne(n.id); }}
                    title="Dismiss"
                  >
                    ×
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  })();

  if (isDesktop) {
    return (
      <div className={`notif-overlay${isOpen ? ' open' : ''}`}>
        <div className="notif-backdrop" onClick={onClose} aria-hidden="true" />
        {panel}
      </div>
    );
  }

  return panel;
}