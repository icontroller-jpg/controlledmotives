import { useState, useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { api } from '../api';
import StoriesBar from '../components/StoriesBar';
import CollectorCard from '../components/CollectorCard';
import './Home.css';

const ICONS = {
  home: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 12L12 4l9 8" /><path d="M5 10v9a1 1 0 001 1h4v-5h4v5h4a1 1 0 001-1v-9" />
    </svg>
  ),
  compass: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="9" /><path d="M16.5 7.5l-3.4 5.1-5.1 1.7 1.7-5.1 5.1-3.4z" />
    </svg>
  ),
  search: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="7" /><path d="M16.5 16.5l4 4" />
    </svg>
  ),
  upload: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.5" />
      <path d="M21 15l-5-5L5 21" />
    </svg>
  ),
  bell: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 8a6 6 0 10-12 0c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.73 21a2 2 0 01-3.46 0" />
    </svg>
  ),
  profile: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="8" r="4" /><path d="M4 20c0-4 3.582-7 8-7s8 3 8 7" />
    </svg>
  ),
moments:(
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2" />
        <circle cx="12" cy="12" r="4" />
        <line x1="12" y1="3" x2="12" y2="7" />
        <line x1="12" y1="17" x2="12" y2="21" />
        <line x1="3" y1="12" x2="7" y2="12" />
        <line x1="17" y1="12" x2="21" y2="12" />
      </svg>
    ),
  settings: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z" />
    </svg>
  ),
};

const NAV_ITEMS = [
  { icon: ICONS.home,    label: 'Home',          to: '/' },
  { icon: ICONS.search,  label: 'Search',        to: '/search' },
  { icon: ICONS.moments,  label: 'Moments',        to: '/moments' },

  { icon: ICONS.bell,    label: 'Notifications', to: '/notifications' },
  { icon: ICONS.upload,  label: 'Create',        to: '/upload' },
  { icon: ICONS.profile, label: 'Profile',       to: '/profile' },
];

function LeftNav() {
  const location = useLocation();
  return (
    <nav className="leftnav" aria-label="Main navigation">
      <div className="leftnav-inner">
        <div className="leftnav-top">
          <ul className="leftnav-list">
            {NAV_ITEMS.map(({ icon, label, to }) => {
              const active = location.pathname === to;
              return (
                <li key={to}>
                  <Link
                    to={to}
                    className={`leftnav-item${active ? ' leftnav-item--active' : ''}`}
                    aria-label={label}
                  >
                    <span className="leftnav-icon">{icon}</span>
                    <span className="leftnav-label">{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
        <div className="leftnav-bottom">
          <Link to="/settings" className="leftnav-item" aria-label="Settings">
            <span className="leftnav-icon">{ICONS.settings}</span>
            <span className="leftnav-label">Settings</span>
          </Link>
        </div>
      </div>
    </nav>
  );
}

function RightSidebar() {
  const [suggestions, setSuggestions] = useState([]);
  const [followed,    setFollowed]    = useState({});
  const [me,          setMe]          = useState(null);
  const [loading,     setLoading]     = useState(true);

  useEffect(() => {
    Promise.all([api.getMyProfile(), api.getSuggestedUsers()])
      .then(([profile, suggested]) => {
        setMe({
          username: profile.user?.username ?? null,
          avatar:   profile.artist?.profile_picture ?? null,
        });
        setSuggestions(Array.isArray(suggested) ? suggested : []);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const handleFollow = async (user) => {
    setFollowed(f => ({ ...f, [user.id]: !f[user.id] }));
    try { await api.toggleFollow(user.id); }
    catch { setFollowed(f => ({ ...f, [user.id]: !f[user.id] })); }
  };

  const getInitials = (u) => (u || '??').slice(0, 2).toUpperCase();
  const getColor = (u) => {
    const colors = ['#F5D6E8','#D6F5EE','#E8D6F5','#F5EED6','#D6E8F5'];
    return colors[(u?.charCodeAt(0) ?? 0) % colors.length];
  };

  return (
    <aside className="rightsidebar">
      <div className="rs-profile">
        <div className="rs-avatar" style={{
          background: me?.avatar ? 'transparent' : getColor(me?.username),
          overflow: 'hidden', display: 'flex', alignItems: 'center',
          justifyContent: 'center', fontSize: 14, fontWeight: 500, color: 'var(--text-secondary)',
        }}>
          {me?.avatar
            ? <img src={me.avatar} alt={me.username} style={{ width:'100%', height:'100%', objectFit:'cover', borderRadius:'50%' }} />
            : getInitials(me?.username)}
        </div>
        <div className="rs-info">
          <Link to={`/profile`} className="rs-name">{me?.username ?? '—'}</Link>

          <span className="rs-handle">@{me?.username ?? '—'}</span>
        </div>
        <button className="rs-switch-btn">Switch</button>
      </div>

      <div className="rs-section">
        <div className="rs-section-head">
          <span className="rs-section-title">suggested for you</span>
          <button className="rs-section-action">see all</button>
        </div>
        {loading && Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="rs-suggest" style={{ opacity: 0.4 }}>
            <div className="rs-suggest-av" style={{ background: '#eee' }} />
            <div className="rs-suggest-info"><span className="rs-suggest-name">loading…</span></div>
          </div>
        ))}
        {!loading && suggestions.map(u => (
          <div className="rs-suggest" key={u.id}>
            <div className="rs-suggest-av" style={{
              background: u.profile_image_url ? 'transparent' : getColor(u.username),
              overflow: 'hidden', display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              {u.profile_image_url
                ? <img src={u.profile_image_url} alt={u.username} style={{ width:'100%', height:'100%', objectFit:'cover', borderRadius:'50%' }} />
                : getInitials(u.username)}
            </div>
            <div className="rs-suggest-info">
              <Link to={`/profile/${u.username}`} className="rs-suggest-name">{u.username}</Link>
              <span className="rs-suggest-sub">{followed[u.id] ? 'following' : 'suggested for you'}</span>
            </div>
            <button
              className={`follow-btn${followed[u.id] ? ' follow-btn--following' : ''}`}
              onClick={() => handleFollow(u)}
            >
              {followed[u.id] ? 'following' : 'follow'}
            </button>
          </div>
        ))}
      </div>

      <p className="rs-footer">About · Help · Privacy · Terms<br />© 2026 Controlled Motives</p>
    </aside>
  );
}

export default function Home() {
  const [artworks, setArtworks] = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [error,    setError]    = useState(null);

  useEffect(() => {
    api.getArtworks()
      .then(data => {
        const items = Array.isArray(data) ? data : (data.results ?? []);
        setArtworks(items);
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="home">
      <LeftNav />
      <div className="page-body">
        <main className="feed-main">
          <StoriesBar />

          {loading && Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="cc-skeleton" />
          ))}

          {error && (
            <p style={{ padding: '2rem', color: '#c00', textAlign: 'center' }}>
              Could not load artworks: {error}
            </p>
          )}

          {!loading && !error && artworks.length === 0 && (
            <p style={{ padding: '2rem', textAlign: 'center', color: '#888' }}>
              No artworks yet. Be the first to upload!
            </p>
          )}

          {!loading && artworks
            .filter(a => a && a.id)
            .map((artwork, i) => (
              <CollectorCard
                key={artwork.id}
                artwork={artwork}
                index={i}
                siblings={artworks}
              />
            ))
          }
        </main>
        <RightSidebar />
      </div>
    </div>
  );
}