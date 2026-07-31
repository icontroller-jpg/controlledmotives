import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import CollectorCard from '../components/CollectorCard';
import { GalleryArtistsTab, ArtistInvitations } from '../components/GalleryArtists';
import './Profile.css';

/* ── Icons ── */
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

const PlusIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" width="18" height="18">
    <line x1="12" y1="5" x2="12" y2="19"/>
    <line x1="5" y1="12" x2="19" y2="12"/>
  </svg>
);

const VerifiedBadge = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z"
      stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
    <polyline points="9 12 11 14 15 10" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round"/>
  </svg>
);

/* ── Gallery Profile Header ── */
function GalleryHeader({ user, onUpload }) {
  const name     = user.gallery_name || user.username || 'Gallery';
  const initial  = name.charAt(0).toUpperCase();
  const avatar   = user.profile_picture;
  const city     = user.city || '';
  const category = user.category || 'Contemporary Art';
  const bio      = user.bio || '';

  return (
    <div className="gallery-header">
      <div className="gallery-header__inner">

        {/* Top row: verified badge + actions */}
        <div className="gallery-header__top">
          <div className="gallery-badge">
            <VerifiedBadge />
            <span>Verified Gallery</span>
          </div>
          <div className="gallery-header__actions">
            <Link to="/profile/edit" className="ig-btn ig-btn--gallery-edit">Edit profile</Link>
            <button
              className="ig-btn ig-btn--gallery-icon"
              onClick={onUpload}
              aria-label="Add exhibition"
            >
              <PlusIcon />
            </button>
          </div>
        </div>

        {/* Avatar + identity */}
        <div className="gallery-header__identity">
          <div className="gallery-header__avatar">
            {avatar
              ? <img src={avatar} alt={name} className="gallery-header__avatar-img" />
              : <span>{initial}</span>
            }
          </div>
          <div className="gallery-header__identity-text">
            <h1 className="gallery-header__name">{name}</h1>
            {(city || category) && (
              <p className="gallery-header__meta">
                {[city, category].filter(Boolean).join(' · ')}
              </p>
            )}
            {bio && <p className="gallery-header__bio">{bio}</p>}
          </div>
        </div>

      </div>
    </div>
  );
}

/* ── Gallery Stats ── */
function GalleryStats({ postsCount, followersCount, artistsCount }) {
  return (
    <div className="ig-profile__stats ig-profile__stats--gallery">
      <div className="ig-profile__stat">
        <span className="ig-profile__stat-value">{postsCount}</span>
        <span className="ig-profile__stat-label">exhibitions</span>
      </div>
      <div className="ig-profile__stat">
        <span className="ig-profile__stat-value">{followersCount ?? 0}</span>
        <span className="ig-profile__stat-label">followers</span>
      </div>
      <div className="ig-profile__stat">
        <span className="ig-profile__stat-value">{artistsCount ?? 0}</span>
        <span className="ig-profile__stat-label">artists</span>
      </div>
    </div>
  );
}

/* ── Current Exhibition Banner ── */
function CurrentExhibition({ exhibition }) {
  if (!exhibition) return null;
  return (
    <div className="current-exhibition">
      <span className="current-exhibition__label">Current Exhibition</span>
      <div className="current-exhibition__card">
        <div>
          <p className="current-exhibition__name">{exhibition.title}</p>
          {exhibition.dates && <p className="current-exhibition__dates">{exhibition.dates}</p>}
        </div>
        <span className="current-exhibition__live">Live</span>
      </div>
    </div>
  );
}

/* ── Main Profile Component ── */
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
        try { await api.refreshToken(); } catch {}

        const profile  = await api.getMyProfile();
        const username = profile?.user?.username;
        // Store username so ViewProfile can match it against localStorage user_type
        if (username) localStorage.setItem('username', username);

        const userData = {
          ...(profile?.artist  || {}),
          ...(profile?.gallery || {}),
          ...(profile?.user    || {}),
          followers_count: 0,
          following_count: 0,
        };
        setUser(userData);

        api.getUserProfile(username)
          .then((fullProfile) => {
            setUser(prev => ({
              ...prev,
              followers_count: fullProfile?.followers_count ?? 0,
              following_count: fullProfile?.following_count ?? 0,
              artists_count:   fullProfile?.artists_count   ?? 0,
            }));
          })
          .catch(() => {});

        api.getSavedPosts()
          .then((savedData) => {
            const saved = savedData?.results || savedData?.saved_ids || savedData || [];
            setSavedItems(Array.isArray(saved) ? saved : []);
          })
          .catch(() => setSavedItems([]));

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

  const isGallery = user.user_type === 'gallery';
  const name      = user.username || user.email || 'Artist';
  const avatar    = user.profile_picture;
  const bio       = user.bio;
  const category  = user.category;

  const currentExhibition = isGallery && posts.length > 0
    ? {
        title: user.current_exhibition?.title || posts[0]?.title || posts[0]?.caption,
        dates: user.current_exhibition?.dates || '',
      }
    : null;

  // Fix: navigate to upload when + is clicked for gallery
  const handleUpload = () => navigate('/upload');

  return (
    <div className={`ig-profile ${isGallery ? 'ig-profile--gallery' : ''}`}>

      {/* ════════════════════════════════
          GALLERY PROFILE
      ════════════════════════════════ */}
      {isGallery ? (
        <>
          <GalleryHeader user={user} onUpload={handleUpload} />

          <GalleryStats
            postsCount={posts.length}
            followersCount={user.followers_count}
            artistsCount={user.artists_count}
          />

          {currentExhibition && <CurrentExhibition exhibition={currentExhibition} />}

          <div className="ig-profile__tabs">
            <button
              className={`ig-profile__tab ${tab === 'posts' ? 'ig-profile__tab--active' : ''}`}
              onClick={() => setTab('posts')}
            >
              <GridIcon /> Exhibitions
            </button>
            <button
              className={`ig-profile__tab ${tab === 'artists' ? 'ig-profile__tab--active' : ''}`}
              onClick={() => setTab('artists')}
            >
              Artists
            </button>
            <button
              className={`ig-profile__tab ${tab === 'saved' ? 'ig-profile__tab--active' : ''}`}
              onClick={() => setTab('saved')}
            >
              <SavedIcon /> Archive
            </button>
          </div>
        </>
      ) : (

      /* ════════════════════════════════
          REGULAR / ARTIST PROFILE
      ════════════════════════════════ */
        <>
          <div className="ig-profile__header">
            <div className="ig-profile__avatar-wrap">
              {avatar
                ? <img src={avatar} alt={name} className="ig-profile__avatar" onLoad={e => e.target.classList.add('is-loaded')} />
                : <div className="ig-profile__avatar-placeholder">{name.charAt(0).toUpperCase()}</div>
              }
            </div>

            <div className="ig-profile__info">
              <div className="ig-profile__top-row">
                <h1 className="ig-profile__username">{name}</h1>
                <div className="ig-profile__actions">
                  <Link to="/profile/edit" className="ig-btn ig-btn--secondary">Edit profile</Link>
                  <Link to="/wallet"  className="ig-btn ig-btn--icon" aria-label="My wallet"><WalletIcon /></Link>
                  <Link to="/upload"  className="ig-btn ig-btn--icon" aria-label="Add post"><PlusIcon /></Link>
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
        </>
      )}

      {/* Gallery invitations for artist accounts */}
      {!isGallery && (
        <div style={{ padding: '0 0 4px' }}>
          <ArtistInvitations />
        </div>
      )}

      {/* ════════════════════════════════
          SHARED GRID BODY
      ════════════════════════════════ */}
      <div className="ig-profile__body">
        {tab === 'posts' && (
          posts.length > 0 ? (
            <div className="ig-profile__grid">
              {posts.map((post, i) => (
                <CollectorCard
                  key={post.id}
                  index={i}
                  expandable={true}
                  contentType="post"
                  artwork={{
                    ...post,
                    artist:      post.user?.username || post.artist,
                    description: post.caption || post.description,
                    mint_date:   post.created_at,
                    is_for_sale: post.is_for_sale,
                    price:       post.price,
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
              <h3>{isGallery ? 'No exhibitions yet' : 'Share photos'}</h3>
              <p>{isGallery
                ? 'Open your first exhibition to be featured in the Galleries directory.'
                : 'When you share photos, they will appear on your profile.'
              }</p>
              <button className="ig-btn ig-btn--link" onClick={() => navigate('/upload')}>
                {isGallery ? 'Open an exhibition' : 'Share your first photo'}
              </button>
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
              <div className="ig-profile__empty-icon"><SavedIcon /></div>
              <h3>Nothing saved yet</h3>
              <p>Tap the bookmark on any artwork in the Gallery to save it here.</p>
            </div>
          )
        )}

        {tab === 'artists' && isGallery && (
          <GalleryArtistsTab
            isOwner={true}
            galleryId={user.id}
          />
        )}
      </div>
    </div>
  );
}