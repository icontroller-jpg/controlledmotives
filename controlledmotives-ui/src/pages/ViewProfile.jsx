import { useState, useEffect } from 'react';
import CollectorCard from '../components/CollectorCard';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import './Profile.css';

export default function ViewProfile() {
  const { username }                      = useParams();
  const [profile, setProfile]             = useState(null);
  const [artworks, setArtworks]           = useState([]);
  const [loading, setLoading]             = useState(true);
  const [error, setError]                 = useState(false);
  const [tab, setTab]                     = useState('works');
  const [following, setFollowing]         = useState(false);
  const [followLoading, setFollowLoading] = useState(false);
  const navigate                          = useNavigate();

  const isLoggedIn = !!localStorage.getItem('access_token');

  useEffect(() => {
      if (!username) return;

      const loadProfile = async () => {
        try {
          try { await api.refreshToken(); } catch {}

          const [profileData, worksData] = await Promise.all([
            api.getUserProfile(username),

            api.getUserPosts(username)
          ]);

          setProfile(profileData);
          setFollowing(profileData?.is_following ?? false);
          const all = Array.isArray(worksData) ? worksData : (worksData?.results || []);
          setArtworks(all.filter(p => p.user?.username === username));

        } catch (err) {
          console.error('ViewProfile load error:', err);
          setError(true);
        } finally {
          setLoading(false);
        }
      };

      loadProfile();
    }, [username]);

  const handleFollow = async () => {
    if (!isLoggedIn) { navigate('/login'); return; }
    setFollowLoading(true);
    try {
      await api.toggleFollow(profile.user.id);
      setFollowing(f => !f);
    } catch { /* ignore */ }
    finally { setFollowLoading(false); }
  };

  /* ── Loading state ─────────────────────────────────── */
  if (loading) return (
    <div className="ig-profile ig-profile--loading">
      <div className="ig-skel-header" />
    </div>
  );

  // ✅ Show error state instead of silent redirect to /
  if (error) return (
    <div className="ig-profile">
      <div className="ig-profile__empty" style={{ marginTop: '4rem' }}>
        <h3>Profile not found</h3>
        <p>This profile doesn't exist or couldn't be loaded.</p>
        <button className="ig-btn ig-btn--secondary" onClick={() => navigate(-1)}>Go back</button>
      </div>
    </div>
  );

  if (!profile) return null;

  const { user, artist, followers_count, following_count } = profile;

  const name     = user?.username || 'Artist';
  const avatar   = artist?.profile_picture;
  const bio      = artist?.bio;
  const category = artist?.category;
  const medium   = artist?.medium;
  const location = artist?.location;

  const TABS = [
    {
      key: 'works',
      label: 'Works',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="1.5" width="12" height="12">
          <rect x="3" y="3" width="7" height="7" rx="1" />
          <rect x="14" y="3" width="7" height="7" rx="1" />
          <rect x="3" y="14" width="7" height="7" rx="1" />
          <rect x="14" y="14" width="7" height="7" rx="1" />
        </svg>
      ),
    },
    {
      key: 'saved',
      label: 'Saved',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
          width="12" height="12">
          <path d="M19 21l-7-5-7 5V5a2 2 0 012-2h10a2 2 0 012 2z"/>
        </svg>
      ),
    },
  ];

  return (
    <div className="ig-profile page-enter">

      {/* ── Header ───────────────────────────────────── */}
      <div className="ig-profile__header">

        {/* Avatar */}
        <div className="ig-profile__avatar-wrap">
          {avatar ? (
            <img src={avatar} alt={name} className="ig-profile__avatar" />
          ) : (
            <div className="ig-profile__avatar-placeholder">
              {name.charAt(0).toUpperCase()}
            </div>
          )}
        </div>

        {/* Info */}
        <div className="ig-profile__info">

          <div className="ig-profile__top-row">
            <h1 className="ig-profile__username">{name}</h1>

            <div className="ig-profile__actions">
              <button
                className="ig-btn ig-btn--secondary"
                onClick={handleFollow}
                disabled={followLoading}
                style={
                  !following
                    ? { background: '#0095f6', border: '1px solid #0095f6', color: '#fff' }
                    : {}
                }
              >
                {followLoading ? '…' : following ? 'Following' : 'Follow'}
              </button>

              <button
                className="ig-btn ig-btn--secondary"
                onClick={() => navigator.clipboard?.writeText(window.location.href)}
                aria-label="Share profile"
              >
                Share
              </button>

              <button
                className="ig-btn ig-btn--icon"
                aria-label="More options"
              >
                <svg viewBox="0 0 24 24" fill="currentColor" width="16" height="16">
                  <circle cx="5"  cy="12" r="1.5" />
                  <circle cx="12" cy="12" r="1.5" />
                  <circle cx="19" cy="12" r="1.5" />
                </svg>
              </button>
            </div>
          </div>

          {/* Stats */}
          <div className="ig-profile__stats">
            <div className="ig-profile__stat">
              <span className="ig-profile__stat-value">{artworks.length}</span>
              <span className="ig-profile__stat-label">works</span>
            </div>
            <div className="ig-profile__stat">
              <span className="ig-profile__stat-value">{followers_count ?? 0}</span>
              <span className="ig-profile__stat-label">followers</span>
            </div>
            <div className="ig-profile__stat">
              <span className="ig-profile__stat-value">{following_count ?? 0}</span>
              <span className="ig-profile__stat-label">following</span>
            </div>
          </div>

          {/* Bio block */}
          <div className="ig-profile__bio-block">
            {category && <p className="ig-profile__category">{category}</p>}
            {bio      && <p className="ig-profile__bio">{bio}</p>}
            {(medium || location) && (
              <p className="ig-profile__bio" style={{ color: 'var(--text-muted, #8e8e8e)' }}>
                {[medium, location].filter(Boolean).join(' · ')}
              </p>
            )}
          </div>

        </div>
      </div>

      {/* ── Tabs ─────────────────────────────────────── */}
      <div className="ig-profile__tabs">
        {TABS.map(({ key, label, icon }) => (
          <button
            key={key}
            className={`ig-profile__tab ${tab === key ? 'ig-profile__tab--active' : ''}`}
            onClick={() => setTab(key)}
          >
            {icon}
            {label}
            {key === 'works' && ` (${artworks.length})`}
          </button>
        ))}
      </div>

      {/* ── Body ─────────────────────────────────────── */}
      <div className="ig-profile__body">

        {tab === 'works' && (
          artworks.length > 0 ? (
            <div className="ig-profile__grid">
              {artworks.map((post, i) => (
                <CollectorCard
                      key={post.id}
                      index={i}
                      expandable={true}
                      artwork={{
                          ...post,
                          artist: post.user?.username || post.artist,
                          description: post.caption || post.description,
                          mint_date: post.created_at,
                          is_for_sale: post.is_for_sale,
                          price: post.price,
                          mint_status: post.mint_status,
                        }}
                    />

              ))}
            </div>
          ) : (
            <div className="ig-profile__empty">
              <div className="ig-profile__empty-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                  strokeWidth="1.2" width="28" height="28">
                  <rect x="3" y="3" width="7" height="7" rx="1" />
                  <rect x="14" y="3" width="7" height="7" rx="1" />
                  <rect x="3" y="14" width="7" height="7" rx="1" />
                  <rect x="14" y="14" width="7" height="7" rx="1" />
                </svg>
              </div>
              <h3>No Posts Yet</h3>
              <p>When works are shared, they'll appear here.</p>
            </div>
          )
        )}

        {tab === 'saved' && (
          <div className="ig-profile__empty">
            <div className="ig-profile__empty-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"
                width="28" height="28">
                <path d="M19 21l-7-5-7 5V5a2 2 0 012-2h10a2 2 0 012 2z"/>
              </svg>
            </div>
            <h3>Nothing saved yet</h3>
            <p>Works this artist saves will appear here.</p>
          </div>
        )}

      </div>
    </div>
  );
}