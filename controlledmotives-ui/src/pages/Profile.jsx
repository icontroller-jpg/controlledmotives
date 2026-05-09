import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import CollectorCard from '../components/CollectorCard';
import './Profile.css';

const GridIcon = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
    <rect x="0" y="0" width="5" height="5"/><rect x="7" y="0" width="5" height="5"/>
    <rect x="0" y="7" width="5" height="5"/><rect x="7" y="7" width="5" height="5"/>
  </svg>
);

const SavedIcon = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M19 21l-7-5-7 5V5a2 2 0 012-2h10a2 2 0 012 2z"/>
  </svg>
);

const WalletIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="7" width="20" height="14" rx="2"/>
    <path d="M16 3H8a2 2 0 00-2 2v2h12V5a2 2 0 00-2-2z"/>
    <circle cx="17" cy="14" r="1" fill="currentColor" stroke="none"/>
  </svg>
);

export default function Profile() {
  const [user,       setUser]       = useState(null);
  const [posts,      setPosts]      = useState([]);
  const [savedItems, setSavedItems] = useState([]);
  const [loading,    setLoading]    = useState(true);
  const [tab,        setTab]        = useState('posts');
  const navigate                    = useNavigate();

  useEffect(() => {
      const token = localStorage.getItem('access_token');
      if (!token) { navigate('/login'); return; }

      const loadProfile = async () => {
        try {
          // Try refresh but don't block on failure
          try { await api.refreshToken(); } catch {}

          const profile = await api.getMyProfile();
          const username = profile?.user?.username;

          const userData = {
            ...(profile?.user   || {}),
            ...(profile?.artist || {}),
            followers_count: 0,
            following_count: 0,
          };
          setUser(userData);

          // Fire these in parallel — non-critical
          api.getUserProfile(username)
            .then((fullProfile) => {
              setUser(prev => ({
                ...prev,
                followers_count: fullProfile?.followers_count ?? 0,
                following_count: fullProfile?.following_count ?? 0,
              }));
            })
            .catch(() => {});

          api.getSavedPosts()
            .then((savedData) => {
              const saved = savedData?.results || savedData?.saved_ids || savedData || [];
              setSavedItems(Array.isArray(saved) ? saved : []);
            })
            .catch(() => setSavedItems([]));

          // Wait for posts
          const postsData = await api.getUserPosts(username);
          const all = Array.isArray(postsData) ? postsData : (postsData?.results || []);
          setPosts(all.filter(p => p.user?.username === username));

        } catch (err) {
          console.error('Profile load error:', err);
          if (err?.message?.includes('401') || err?.message?.includes('Session expired')) {
            localStorage.removeItem('access_token');
            localStorage.removeItem('refresh_token');
            navigate('/login');
          }
        } finally {
          setLoading(false);
        }
      };

      loadProfile();
    }, [navigate]);

  if (loading) return (
    <div className="ig-profile ig-profile--loading">
      <div className="ig-skel-header" />
    </div>
  );

  if (!user) return null;

  const name     = user.username || user.email || 'Artist';
  const avatar   = user.profile_picture;
  const bio      = user.bio;
  const category = user.category;

  return (
    <div className="ig-profile">

      {/* ── Header ── */}
      <div className="ig-profile__header">
        <div className="ig-profile__avatar-wrap">
          {avatar
            ? <img src={avatar} alt={name} className="ig-profile__avatar" />
            : <div className="ig-profile__avatar-placeholder">{name.charAt(0).toUpperCase()}</div>
          }
        </div>

        <div className="ig-profile__info">
          <div className="ig-profile__top-row">
            <h1 className="ig-profile__username">{name}</h1>
            <div className="ig-profile__actions">
              <Link to="/profile/edit" className="ig-btn ig-btn--secondary">Edit profile</Link>
              <Link to="/wallet" className="ig-btn ig-btn--icon" aria-label="My wallet">
                <WalletIcon />
              </Link>
              <Link to="/upload" className="ig-btn ig-btn--icon" aria-label="Add post">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                  strokeLinecap="round" strokeLinejoin="round" width="18" height="18">
                  <line x1="12" y1="5" x2="12" y2="19"/>
                  <line x1="5" y1="12" x2="19" y2="12"/>
                </svg>
              </Link>
            </div>
          </div>

          <div className="ig-profile__stats">
            <div className="ig-profile__stat">
              <span className="ig-profile__stat-value">{posts.length}</span>
              <span className="ig-profile__stat-label">posts</span>
            </div>
            <div className="ig-profile__stat">
              <span className="ig-profile__stat-value">{user.followers_count ?? 0}</span>
              <span className="ig-profile__stat-label">followers</span>
            </div>
            <div className="ig-profile__stat">
              <span className="ig-profile__stat-value">{user.following_count ?? 0}</span>
              <span className="ig-profile__stat-label">following</span>
            </div>
          </div>

          <div className="ig-profile__bio-block">
            {category && <span className="ig-profile__category">{category}</span>}
            {bio && <p className="ig-profile__bio">{bio}</p>}
          </div>
        </div>
      </div>

      {/* ── Tabs ── */}
      <div className="ig-profile__tabs">
        <button
          className={`ig-profile__tab ${tab === 'posts' ? 'ig-profile__tab--active' : ''}`}
          onClick={() => setTab('posts')}
        >
          <GridIcon /> Posts
        </button>
        <button
          className={`ig-profile__tab ${tab === 'saved' ? 'ig-profile__tab--active' : ''}`}
          onClick={() => setTab('saved')}
        >
          <SavedIcon /> Saved
        </button>
      </div>

      {/* ── Grid ── */}
      <div className="ig-profile__body">
        {tab === 'posts' && (
          posts.length > 0 ? (
            <div className="ig-profile__grid">
              {posts.map((post, i) => (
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
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2"
                  strokeLinecap="round" strokeLinejoin="round" width="48" height="48">
                  <rect x="3" y="3" width="18" height="18" rx="2"/>
                  <circle cx="8.5" cy="8.5" r="1.5"/>
                  <path d="M21 15l-5-5L5 21"/>
                </svg>
              </div>
              <h3>Share photos</h3>
              <p>When you share photos, they will appear on your profile.</p>
              <Link to="/upload" className="ig-btn ig-btn--link">Share your first photo</Link>
            </div>
          )
        )}

        {tab === 'saved' && (
          savedItems.length > 0 ? (
            <div className="ig-profile__grid">
              {savedItems.map((item, i) => (
                <CollectorCard
                  key={item.artwork_id || item.id || i}
                  index={i}
                  expandable={true}
                  artwork={item.artwork_data || item}
                />
              ))}
            </div>
          ) : (
            <div className="ig-profile__empty">
              <div className="ig-profile__empty-icon">
                <SavedIcon />
              </div>
              <h3>Nothing saved yet</h3>
              <p>Tap the bookmark on any artwork in the Gallery to save it here.</p>
            </div>
          )
        )}
      </div>

    </div>
  );
}