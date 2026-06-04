import { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';

const PROXY = 'https://controlledmotives-jpg.onrender.com';

async function getToken() {
  const refresh = localStorage.getItem('refresh_token');
  if (refresh) {
    try {
      const res = await fetch(`${PROXY}/api/token/refresh/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh }),
      });
      if (res.ok) {
        const data = await res.json();
        localStorage.setItem('access_token', data.access);
        return data.access;
      }
    } catch {}
  }
  return localStorage.getItem('access_token');
}

async function authFetch(path, opts = {}) {
  const token = await getToken();
  return fetch(`${PROXY}${path}`, {
    ...opts,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(opts.headers || {}),
    },
  });
}

/* ─────────────────────────────────────────────────────────
   Small sub-components
───────────────────────────────────────────────────────── */

function ArtistAvatar({ artist, size = 52 }) {
  const name   = artist.username || artist.name || '?';
  const avatar = artist.profile_picture || artist.avatar;
  return (
    <div className="ga-avatar" style={{ width: size, height: size, flexShrink: 0 }}>
      {avatar
        ? <img src={avatar} alt={name} className="ga-avatar__img" />
        : <span className="ga-avatar__initials">{name.charAt(0).toUpperCase()}</span>
      }
    </div>
  );
}

/* ─────────────────────────────────────────────────────────
   Invite Slide Panel (gallery owner only)
───────────────────────────────────────────────────────── */
function InvitePanel({ open, onClose, onInvited }) {
  const [query,   setQuery]   = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [sent,    setSent]    = useState({});   // { username: 'pending'|'sent'|'error' }
  const inputRef = useRef(null);

  useEffect(() => {
    if (open) {
      setQuery(''); setResults([]); setSent({});
      setTimeout(() => inputRef.current?.focus(), 120);
    }
  }, [open]);

  useEffect(() => {
    if (!query.trim()) { setResults([]); return; }
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const data = await api.searchUsers(query.trim());
        const all = [
          ...(data?.users   || []),
          ...(data?.artists || []),
          ...(data?.results || []),
          ...(Array.isArray(data) ? data : []),
        ].filter(r => (r.user_type || r.user?.user_type || 'artist') !== 'gallery');
        setResults(all);
      } catch { setResults([]); }
      setLoading(false);
    }, 350);
    return () => clearTimeout(t);
  }, [query]);

  async function invite(artist) {
    const username = artist.username || artist.user?.username;
    setSent(p => ({ ...p, [username]: 'pending' }));
    try {
      // POST /api/gallery-invites/   { username }
      const res = await authFetch('/api/gallery-invites/', {
        method: 'POST',
        body: JSON.stringify({ username }),
      });
      if (res.ok) {
        setSent(p => ({ ...p, [username]: 'sent' }));
        onInvited?.(artist);
      } else {
        setSent(p => ({ ...p, [username]: 'error' }));
      }
    } catch {
      setSent(p => ({ ...p, [username]: 'error' }));
    }
  }

  return (
    <>
      {/* Backdrop */}
      <div
        className={`ga-backdrop ${open ? 'ga-backdrop--open' : ''}`}
        onClick={onClose}
      />

      {/* Panel */}
      <div className={`ga-panel ${open ? 'ga-panel--open' : ''}`}>
        <div className="ga-panel__header">
          <div>
            <p className="ga-panel__eyebrow">Gallery Roster</p>
            <h2 className="ga-panel__title">Invite an Artist</h2>
          </div>
          <button className="ga-panel__close" onClick={onClose} aria-label="Close">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              strokeWidth="1.5" strokeLinecap="round">
              <path d="M18 6L6 18M6 6l12 12"/>
            </svg>
          </button>
        </div>

        <div className="ga-panel__search">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.5" strokeLinecap="round" className="ga-panel__search-icon">
            <circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>
          </svg>
          <input
            ref={inputRef}
            className="ga-panel__input"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Search by username…"
          />
          {loading && <span className="ga-panel__spinner" />}
        </div>

        <div className="ga-panel__results">
          {!query && (
            <p className="ga-panel__hint">
              Type an artist's username to find and invite them to your gallery roster.
            </p>
          )}

          {query && !loading && results.length === 0 && (
            <p className="ga-panel__hint">No artists found for "{query}"</p>
          )}

          {results.map(r => {
            const username = r.username || r.user?.username || '';
            const name     = r.first_name
              ? `${r.first_name} ${r.last_name || ''}`.trim()
              : username;
            const medium   = r.medium || r.artist?.medium || '';
            const status   = sent[username];
            return (
              <div key={username} className="ga-result">
                <ArtistAvatar artist={{ ...r, username }} size={44} />
                <div className="ga-result__info">
                  <p className="ga-result__name">{name}</p>
                  <p className="ga-result__meta">@{username}{medium ? ` · ${medium}` : ''}</p>
                </div>
                <button
                  className={`ga-invite-btn ${status === 'sent' ? 'ga-invite-btn--sent' : ''} ${status === 'error' ? 'ga-invite-btn--error' : ''}`}
                  onClick={() => invite(r)}
                  disabled={!!status}
                >
                  {status === 'sent'    ? '✓ Invited'
                   : status === 'error' ? 'Failed'
                   : status === 'pending' ? '…'
                   : 'Invite'}
                </button>
              </div>
            );
          })}
        </div>

        <div className="ga-panel__footer">
          <p className="ga-panel__footer-note">
            Artists receive a notification and must accept before appearing on your roster.
          </p>
        </div>
      </div>
    </>
  );
}

/* ─────────────────────────────────────────────────────────
   Gallery Artists Tab  (used in both Profile & ViewProfile)

   Props:
     isOwner   — true when the logged-in user owns this gallery
     galleryId — gallery's user id (for API calls)
───────────────────────────────────────────────────────── */
export function GalleryArtistsTab({ isOwner = false, galleryId }) {
  const [artists,     setArtists]     = useState([]);
  const [loading,     setLoading]     = useState(true);
  const [panelOpen,   setPanelOpen]   = useState(false);

  useEffect(() => {
    if (!galleryId) { setLoading(false); return; }
    authFetch(`/api/gallery-artists/${galleryId}/`)
      .then(r => r.ok ? r.json() : [])
      .then(data => {
        const list = data?.results || data || [];
        setArtists(Array.isArray(list) ? list : []);
      })
      .catch(() => setArtists([]))
      .finally(() => setLoading(false));
  }, [galleryId]);

  function handleInvited(artist) {
    // Optimistically show as pending until they accept
  }

  if (loading) return (
    <div className="ga-loading">
      {[...Array(3)].map((_, i) => (
        <div key={i} className="ga-skel" style={{ animationDelay: `${i * 0.1}s` }} />
      ))}
    </div>
  );

  return (
    <>
      <div className="ga-root">

        {/* Header row */}
        <div className="ga-header">
          <div>
            <p className="ga-header__label">Represented Artists</p>
            {artists.length > 0 && (
              <p className="ga-header__count">{artists.length} on roster</p>
            )}
          </div>
          {isOwner && (
            <button className="ga-add-btn" onClick={() => setPanelOpen(true)}>
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none"
                stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <path d="M12 5v14M5 12h14"/>
              </svg>
              Add Artist
            </button>
          )}
        </div>

        {/* Artist roster grid */}
        {artists.length > 0 ? (
          <div className="ga-grid">
            {artists.map((a, i) => {
              const username = a.username || a.user?.username || '';
              const name     = a.first_name
                ? `${a.first_name} ${a.last_name || ''}`.trim()
                : username;
              const medium   = a.medium || a.artist?.medium || '';
              const category = a.category || a.artist?.category || '';
              const bio      = a.bio || a.artist?.bio || '';
              return (
                <Link
                  key={username || i}
                  to={`/profile/${username}`}
                  className="ga-card"
                  style={{ animationDelay: `${i * 0.06}s` }}
                >
                  <div className="ga-card__avatar-wrap">
                    <ArtistAvatar artist={{ ...a, username }} size={64} />
                    <div className="ga-card__avatar-glow" />
                  </div>
                  <div className="ga-card__body">
                    <p className="ga-card__name">{name || username}</p>
                    {(category || medium) && (
                      <p className="ga-card__meta">
                        {[category, medium].filter(Boolean).join(' · ')}
                      </p>
                    )}
                    {bio && <p className="ga-card__bio">{bio}</p>}
                  </div>
                  <div className="ga-card__arrow">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
                      stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
                      <path d="M5 12h14M12 5l7 7-7 7"/>
                    </svg>
                  </div>
                </Link>
              );
            })}
          </div>
        ) : (
          <div className="ga-empty">
            <div className="ga-empty__icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                strokeWidth="1" strokeLinecap="round" strokeLinejoin="round"
                width="40" height="40">
                <circle cx="9" cy="7" r="4"/>
                <path d="M3 21v-2a4 4 0 014-4h4a4 4 0 014 4v2"/>
                <path d="M19 8v6M16 11h6"/>
              </svg>
            </div>
            <p className="ga-empty__title">No artists yet</p>
            <p className="ga-empty__sub">
              {isOwner
                ? 'Invite artists to your roster — they'll appear here once they accept.'
                : 'This gallery hasn't added any artists yet.'
              }
            </p>
            {isOwner && (
              <button className="ga-add-btn ga-add-btn--centered" onClick={() => setPanelOpen(true)}>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none"
                  stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                  <path d="M12 5v14M5 12h14"/>
                </svg>
                Invite your first artist
              </button>
            )}
          </div>
        )}
      </div>

      {isOwner && (
        <InvitePanel
          open={panelOpen}
          onClose={() => setPanelOpen(false)}
          onInvited={handleInvited}
        />
      )}
    </>
  );
}

/* ─────────────────────────────────────────────────────────
   Artist Invitations  (used in artist's own Profile)
   Shows pending gallery invitations the artist can accept/decline
───────────────────────────────────────────────────────── */
export function ArtistInvitations() {
  const [invites,  setInvites]  = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [actioned, setActioned] = useState({});

  useEffect(() => {
    authFetch('/api/gallery-invites/pending/')
      .then(r => r.ok ? r.json() : [])
      .then(data => {
        const list = data?.results || data || [];
        setInvites(Array.isArray(list) ? list : []);
      })
      .catch(() => setInvites([]))
      .finally(() => setLoading(false));
  }, []);

  async function respond(inviteId, action) {
    setActioned(p => ({ ...p, [inviteId]: 'pending' }));
    try {
      const res = await authFetch(`/api/gallery-invites/${inviteId}/${action}/`, {
        method: 'POST',
      });
      setActioned(p => ({ ...p, [inviteId]: res.ok ? action : 'error' }));
    } catch {
      setActioned(p => ({ ...p, [inviteId]: 'error' }));
    }
  }

  if (loading || invites.length === 0) return null;

  return (
    <div className="ga-invitations">
      <div className="ga-invitations__header">
        <span className="ga-invitations__dot" />
        <p className="ga-invitations__title">Gallery Invitations</p>
        <span className="ga-invitations__badge">{invites.length}</span>
      </div>

      {invites.map(invite => {
        const id          = invite.id;
        const galleryName = invite.gallery_name || invite.gallery?.gallery_name || invite.gallery?.username || 'A gallery';
        const city        = invite.gallery?.city || '';
        const status      = actioned[id];

        return (
          <div key={id} className={`ga-invite-card ${status ? `ga-invite-card--${status}` : ''}`}>
            <div className="ga-invite-card__left">
              <div className="ga-invite-card__icon">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
                  stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
                  <path d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>
                  <path d="M9 22V12h6v10"/>
                </svg>
              </div>
              <div>
                <p className="ga-invite-card__gallery">{galleryName}</p>
                {city && <p className="ga-invite-card__city">{city}</p>}
                <p className="ga-invite-card__msg">
                  {status === 'accept' ? 'You joined this gallery' :
                   status === 'decline' ? 'Invitation declined' :
                   status === 'error'   ? 'Something went wrong' :
                   'Invited you to join their roster'}
                </p>
              </div>
            </div>

            {!status && (
              <div className="ga-invite-card__actions">
                <button
                  className="ga-invite-card__btn ga-invite-card__btn--accept"
                  onClick={() => respond(id, 'accept')}
                >
                  Accept
                </button>
                <button
                  className="ga-invite-card__btn ga-invite-card__btn--decline"
                  onClick={() => respond(id, 'decline')}
                >
                  Decline
                </button>
              </div>
            )}

            {status === 'pending' && (
              <span className="ga-invite-card__spinner" />
            )}
          </div>
        );
      })}
    </div>
  );
}