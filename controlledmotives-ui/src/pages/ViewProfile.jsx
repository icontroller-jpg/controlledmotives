import { useState, useEffect } from 'react';
import CollectorCard from '../components/CollectorCard';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import './Profile.css';

/* ── Shared Icons ── */
const GridIcon = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
    <rect x="0" y="0" width="5" height="5"/><rect x="7" y="0" width="5" height="5"/>
    <rect x="0" y="7" width="5" height="5"/><rect x="7" y="7" width="5" height="5"/>
  </svg>
);

const SavedIcon = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M19 21l-7-5-7 5V5a2 2 0 012-2h10a2 2 0 012 2z"/>
  </svg>
);

const VerifiedBadge = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z"
      stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
    <polyline points="9 12 11 14 15 10" stroke="currentColor" strokeWidth="2" fill="none"
      strokeLinecap="round" strokeLinejoin="round"/>
  </svg>
);

/* ── Gallery Profile Header (view-only variant — no edit/upload actions) ── */
function GalleryHeader({ user, followButton, shareButton, moreButton }) {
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
            {followButton}
            {shareButton}
            {moreButton}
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

/* ── Main ViewProfile Component ── */
export default function ViewProfile() {
  const { username }                      = useParams();
  const [profile, setProfile]             = useState(null);
  const [artworks, setArtworks]           = useState([]);
  const [loading, setLoading]             = useState(true);
  const [error, setError]             = useState(null);
  const [tab, setTab]                     = useState(null); // set after we know the type
  const [following, setFollowing]         = useState(false);
  const [followLoading, setFollowLoading] = useState(false);
  const navigate                          = useNavigate();

  const isLoggedIn = !!localStorage.getItem('access_token');

  useEffect(() => {
    if (!username) return;

    const fetchWithRetry = async (fn, retries = 3, delay = 1500) => {
      for (let i = 0; i < retries; i++) {
        try {
          return await fn();
        } catch (err) {
          const is429 = err?.message?.includes("429") || err?.status === 429;
          if (is429 && i < retries - 1) {
            await new Promise(res => setTimeout(res, delay * (i + 1)));
          } else {
            throw err;
          }
        }
      }
    };

    const loadProfile = async () => {
      try {
        try { await api.refreshToken(); } catch {}

        const profileData = await fetchWithRetry(() => api.getUserProfile(username));
        const worksData   = await fetchWithRetry(() => api.getUserPosts(username));

        setProfile(profileData);
        setFollowing(profileData?.is_following ?? false);

        const all = Array.isArray(worksData) ? worksData : (worksData?.results || []);
        setArtworks(all.filter(p => p.user?.username === username));

        const isGallery =
          profileData?.user?.user_type === "gallery" ||
          !!profileData?.gallery;
        setTab(isGallery ? "exhibitions" : "works");

      } catch (err) {
        console.error("ViewProfile load error:", err);
        const is429 = err?.message?.includes("429"); setError(is429 ? "429" : "error");
      } finally {
        setLoading(false);
      }
    };

    if (!error) loadProfile();
  }, [username, error]);

  const handleFollow = async () => {
    if (!isLoggedIn) { navigate('/login'); return; }
    setFollowLoading(true);
    try {
      await api.toggleFollow(profile.user.id);
      setFollowing(f => !f);
    } catch { /* ignore */ }
    finally { setFollowLoading(false); }
  };

  /* ── Loading ── */
  if (loading) return (
    <div className="ig-profile ig-profile--loading">
      <div className="ig-skel-header" />
    </div>
  );

  if (error) return (
    <div className="ig-profile">
      <div className="ig-profile__empty" style={{ marginTop: '4rem' }}>
        {error === '429' ? (
          <>
            <h3>Server is waking up</h3>
            <p>Too many requests — please wait a moment and try again.</p>
            <button
              className="ig-btn ig-btn--secondary"
              onClick={() => { setError(null); setLoading(true); }}
            >
              Retry
            </button>
          </>
        ) : (
          <>
            <h3>Profile not found</h3>
            <p>This profile doesn’t exist or couldn’t be loaded.</p>
            <button className="ig-btn ig-btn--secondary" onClick={() => navigate(-1)}>Go back</button>
          </>
        )}
      </div>
    </div>
  );

  if (!profile) return null;

  /* ── Derived data ── */
  const { user, artist, gallery, followers_count, following_count } = profile;

  const isGallery =
    user?.user_type === 'gallery' ||
    !!gallery;

  const name     = user?.username || 'Artist';
  const avatar   = isGallery
    ? (gallery?.profile_picture || artist?.profile_picture)
    : artist?.profile_picture;
  const bio      = isGallery ? (gallery?.bio || artist?.bio) : artist?.bio;
  const category = isGallery ? (gallery?.category || artist?.category) : artist?.category;
  const medium   = artist?.medium;
  const location = artist?.location;

  /* Merge gallery fields so GalleryHeader has everything it needs */
  const galleryUser = {
    ...(gallery || {}),
    ...(user    || {}),
    profile_picture: avatar,
    bio,
    category,
  };

  const currentExhibition = isGallery && artworks.length > 0
    ? {
        title: gallery?.current_exhibition?.title || artworks[0]?.title || artworks[0]?.caption,
        dates: gallery?.current_exhibition?.dates || '',
      }
    : null;

  /* ── Shared action buttons ── */
  const followBtn = (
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
  );

  const shareBtn = (
    <button
      className="ig-btn ig-btn--secondary"
      onClick={() => navigator.clipboard?.writeText(window.location.href)}
      aria-label="Share profile"
    >
      Share
    </button>
  );

  const moreBtn = (
    <button className="ig-btn ig-btn--icon" aria-label="More options">
      <svg viewBox="0 0 24 24" fill="currentColor" width="16" height="16">
        <circle cx="5"  cy="12" r="1.5" />
        <circle cx="12" cy="12" r="1.5" />
        <circle cx="19" cy="12" r="1.5" />
      </svg>
    </button>
  );

  /* ── Artwork grid (shared) ── */
  const ArtworkGrid = () =>
    artworks.length > 0 ? (
      <div className="ig-profile__grid">
        {artworks.map((post, i) => (
          <CollectorCard
            key={post.id}
            index={i}
            expandable={true}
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
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"
            width="48" height="48">
            <rect x="3" y="3" width="18" height="18" rx="2"/>
            <circle cx="8.5" cy="8.5" r="1.5"/>
            <path d="M21 15l-5-5L5 21"/>
          </svg>
        </div>
        <h3>{isGallery ? 'No exhibitions yet' : 'No Posts Yet'}</h3>
        <p>{isGallery
          ? "This gallery hasn\u2019t opened any exhibitions yet."
          : "When works are shared, they\u2019ll appear here."
        }</p>
      </div>
    );

  /* ════════════════════════════════════════════════════
      GALLERY LAYOUT
  ════════════════════════════════════════════════════ */
  if (isGallery) {
    return (
      <div className="ig-profile ig-profile--gallery page-enter">

        <GalleryHeader
          user={galleryUser}
          followButton={followBtn}
          shareButton={shareBtn}
          moreButton={moreBtn}
        />

        <GalleryStats
          postsCount={artworks.length}
          followersCount={followers_count}
          artistsCount={gallery?.artists_count ?? profile?.artists_count ?? 0}
        />

        {currentExhibition && <CurrentExhibition exhibition={currentExhibition} />}

        <div className="ig-profile__tabs">
          <button
            className={`ig-profile__tab ${tab === 'exhibitions' ? 'ig-profile__tab--active' : ''}`}
            onClick={() => setTab('exhibitions')}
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
            className={`ig-profile__tab ${tab === 'archive' ? 'ig-profile__tab--active' : ''}`}
            onClick={() => setTab('archive')}
          >
            <SavedIcon /> Archive
          </button>
        </div>

        <div className="ig-profile__body">
          {tab === 'exhibitions' && <ArtworkGrid />}

          {tab === 'artists' && (
            <div className="ig-profile__empty">
              <div className="ig-profile__empty-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                  strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"
                  width="48" height="48">
                  <circle cx="12" cy="8" r="4"/>
                  <path d="M4 20c0-4 3.6-7 8-7s8 3 8 7"/>
                </svg>
              </div>
              <h3>No artists yet</h3>
              <p>Artists featured by this gallery will appear here.</p>
            </div>
          )}

          {tab === 'archive' && (
            <div className="ig-profile__empty">
              <div className="ig-profile__empty-icon"><SavedIcon /></div>
              <h3>Nothing archived</h3>
              <p>Works this gallery has saved will appear here.</p>
            </div>
          )}
        </div>
      </div>
    );
  }

  /* ════════════════════════════════════════════════════
      ARTIST / REGULAR LAYOUT
  ════════════════════════════════════════════════════ */
  return (
    <div className="ig-profile page-enter">

      <div className="ig-profile__header">
        <div className="ig-profile__avatar-wrap">
          {avatar ? (
            <img src={avatar} alt={name} className="ig-profile__avatar" />
          ) : (
            <div className="ig-profile__avatar-placeholder">
              {name.charAt(0).toUpperCase()}
            </div>
          )}
        </div>

        <div className="ig-profile__info">
          <div className="ig-profile__top-row">
            <h1 className="ig-profile__username">{name}</h1>
            <div className="ig-profile__actions">
              {followBtn}
              {shareBtn}
              {moreBtn}
            </div>
          </div>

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

          <div className="ig-profile__bio-block">
            {category && <p className="ig-profile__category">{category}</p>}
            {bio       && <p className="ig-profile__bio">{bio}</p>}
            {(medium || location) && (
              <p className="ig-profile__bio" style={{ color: 'var(--text-muted, #8e8e8e)' }}>
                {[medium, location].filter(Boolean).join(' · ')}
              </p>
            )}
          </div>
        </div>
      </div>

      <div className="ig-profile__tabs">
        <button
          className={`ig-profile__tab ${tab === 'works' ? 'ig-profile__tab--active' : ''}`}
          onClick={() => setTab('works')}
        >
          <GridIcon /> Works ({artworks.length})
        </button>
        <button
          className={`ig-profile__tab ${tab === 'saved' ? 'ig-profile__tab--active' : ''}`}
          onClick={() => setTab('saved')}
        >
          <SavedIcon /> Saved
        </button>
      </div>

      <div className="ig-profile__body">
        {tab === 'works' && <ArtworkGrid />}

        {tab === 'saved' && (
          <div className="ig-profile__empty">
            <div className="ig-profile__empty-icon"><SavedIcon /></div>
            <h3>Nothing saved yet</h3>
            <p>Works this artist saves will appear here.</p>
          </div>
        )}
      </div>
    </div>
  );
}