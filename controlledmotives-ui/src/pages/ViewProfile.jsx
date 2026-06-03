import { useState, useEffect } from 'react';
import CollectorCard from '../components/CollectorCard';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import './Profile.css';

/* ── Icons ── */
const GridIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.5" width="12" height="12">
    <rect x="3" y="3" width="7" height="7" rx="1" />
    <rect x="14" y="3" width="7" height="7" rx="1" />
    <rect x="3" y="14" width="7" height="7" rx="1" />
    <rect x="14" y="14" width="7" height="7" rx="1" />
  </svg>
);

const SavedIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
    width="12" height="12">
    <path d="M19 21l-7-5-7 5V5a2 2 0 012-2h10a2 2 0 012 2z"/>
  </svg>
);

const VerifiedBadge = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path
      d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z"
      stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
    />
    <polyline points="9 12 11 14 15 10" stroke="currentColor" strokeWidth="2" fill="none"
      strokeLinecap="round" strokeLinejoin="round"/>
  </svg>
);

/* ── Gallery view header (read-only, visitor perspective) ── */
function GalleryViewHeader({ user, following, followLoading, onFollow, isLoggedIn }) {
  // user is the fully merged galleryUser object — fields may be at any nesting level
  const name    = user.gallery_name || user.name || user.username || 'Gallery';
  const initial = name.charAt(0).toUpperCase();
  const avatar  = (
    user.profile_picture       ||
    user.gallery?.profile_picture ||
    user.artist?.profile_picture
  );
  const city     = user.city     || user.gallery?.city     || '';
  const category = user.category || user.gallery?.category || '';
  const bio      = user.bio      || user.gallery?.bio      || user.artist?.bio || '';

  return (
    <div className="gallery-header">
      <div className="gallery-header__inner">

        {/* Top row: badge + follow/share actions */}
        <div className="gallery-header__top">
          <div className="gallery-badge">
            <VerifiedBadge />
            <span>Verified Gallery</span>
          </div>
          <div className="gallery-header__actions">
            <button
              className="ig-btn ig-btn--secondary"
              onClick={onFollow}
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
            >
              Share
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
          {exhibition.dates && (
            <p className="current-exhibition__dates">{exhibition.dates}</p>
          )}
        </div>
        <span className="current-exhibition__live">Live</span>
      </div>
    </div>
  );
}

/* ═══════════════════════════════════════════
    Main ViewProfile Component
═══════════════════════════════════════════ */
export default function ViewProfile() {
  const { username }                      = useParams();
  const [profile,       setProfile]       = useState(null);
  const [artworks,      setArtworks]      = useState([]);
  const [loading,       setLoading]       = useState(true);
  const [error,         setError]         = useState(false);
  const [tab,           setTab]           = useState('works');
  const [following,     setFollowing]     = useState(false);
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
          api.getUserPosts(username),
        ]);

        // ── Detect gallery accounts ──────────────────────────────────────────
        // The backend doesn't include user_type in getUserProfile responses.
        // We check the /api/galleries/ endpoint to see if this username is
        // registered as a gallery — it's a cheap paginated list call.
        let detectedUserType = (
          profileData.user_type      ||
          profileData.user?.user_type ||
          'artist'
        );

        if (detectedUserType === 'artist') {
          try {
            const PROXY = 'https://controlledmotives-jpg.onrender.com';
            const galRes = await fetch(
              `${PROXY}/api/galleries/?search=${encodeURIComponent(username)}`,
              { headers: { 'Content-Type': 'application/json' } }
            );
            if (galRes.ok) {
              const galData = await galRes.json();
              console.log('[ViewProfile] /api/galleries/ response:', JSON.stringify(galData, null, 2));
              const results = galData?.results || galData || [];
              // Match on every field that might hold the username
              const match = results.find(g =>
                g.username         === username ||
                g.user?.username   === username ||
                g.slug             === username ||
                g.handle           === username
              );
              if (match) {
                console.log('[ViewProfile] gallery match found:', match);
                detectedUserType = 'gallery';
              }
            }
          } catch { /* non-critical — stay as artist */ }
        }

        setProfile({ ...profileData, _detectedUserType: detectedUserType });
        setFollowing(profileData?.is_following ?? false);

        const all = Array.isArray(worksData)
          ? worksData
          : (worksData?.results || []);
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
      await api.toggleFollow(profile.user?.id || profile.id);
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

  /* ── Error ── */
  if (error) return (
    <div className="ig-profile">
      <div className="ig-profile__empty" style={{ marginTop: '4rem' }}>
        <h3>Profile not found</h3>
        <p>This profile doesn't exist or couldn't be loaded.</p>
        <button className="ig-btn ig-btn--secondary" onClick={() => navigate(-1)}>
          Go back
        </button>
      </div>
    </div>
  );

  if (!profile) return null;

  /* ── Normalise data across different API shapes ── */
  const { user, artist, gallery, followers_count, following_count, artists_count } = profile;

  // _detectedUserType is set during load — either from the API directly,
  // or confirmed via the /api/galleries/ lookup when the API omits user_type.
  const userType  = profile._detectedUserType || profile.user_type || user?.user_type || 'artist';
  const isGallery = userType === 'gallery';

  // Flatten: prefer gallery/artist sub-objects, fall back to top-level / user
  const name     = user?.username || profile.username || username || 'Artist';
  const avatar   = (
    gallery?.profile_picture ||
    artist?.profile_picture  ||
    user?.profile_picture    ||
    profile.profile_picture
  );
  const bio = (
    gallery?.bio  || artist?.bio   || user?.bio   || profile.bio
  );
  const category = (
    gallery?.category || artist?.category || user?.category || profile.category
  );
  const medium   = artist?.medium   || user?.medium   || profile.medium;
  const location = gallery?.city    || artist?.location || user?.city || profile.city;

  // Merge everything for GalleryViewHeader — spread profile first (top-level
  // fields like gallery_name / city / category when API doesn't nest them),
  // then nested objects override, with our derived values winning at the end.
  const galleryUser = {
    ...profile,
    ...(gallery  || {}),
    ...(user     || {}),
    ...(artist   || {}),
    bio,
    category,
    followers_count,
  };

  // Current exhibition: most recent post if no dedicated field
  const currentExhibition = isGallery && artworks.length > 0
    ? {
        title: galleryUser.current_exhibition?.title
          || artworks[0]?.title
          || artworks[0]?.caption,
        dates: galleryUser.current_exhibition?.dates || '',
      }
    : null;

  /* ═══════════════════════════════════════════
      GALLERY LAYOUT
  ═══════════════════════════════════════════ */
  if (isGallery) {
    return (
      <div className="ig-profile ig-profile--gallery page-enter">

        <GalleryViewHeader
          user={galleryUser}
          following={following}
          followLoading={followLoading}
          onFollow={handleFollow}
          isLoggedIn={isLoggedIn}
        />

        <GalleryStats
          postsCount={artworks.length}
          followersCount={followers_count}
          artistsCount={artists_count}
        />

        {currentExhibition && <CurrentExhibition exhibition={currentExhibition} />}

        {/* Gallery tabs */}
        <div className="ig-profile__tabs">
          <button
            className={`ig-profile__tab ${tab === 'works' ? 'ig-profile__tab--active' : ''}`}
            onClick={() => setTab('works')}
          >
            <GridIcon /> Exhibitions {artworks.length > 0 && `(${artworks.length})`}
          </button>
          <button
            className={`ig-profile__tab ${tab === 'artists' ? 'ig-profile__tab--active' : ''}`}
            onClick={() => setTab('artists')}
          >
            Artists
          </button>
        </div>

        {/* Gallery body */}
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
                <h3>No exhibitions yet</h3>
                <p>This gallery hasn't opened any exhibitions yet.</p>
              </div>
            )
          )}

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
              <h3>No artists listed</h3>
              <p>Artists featured by this gallery will appear here.</p>
            </div>
          )}
        </div>
      </div>
    );
  }

  /* ═══════════════════════════════════════════
      ARTIST LAYOUT
  ═══════════════════════════════════════════ */
  return (
    <div className="ig-profile page-enter">

      {/* ── Header ── */}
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

              <button className="ig-btn ig-btn--icon" aria-label="More options">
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
            {bio       && <p className="ig-profile__bio">{bio}</p>}
            {(medium || location) && (
              <p className="ig-profile__bio" style={{ color: 'var(--text-muted, #8e8e8e)' }}>
                {[medium, location].filter(Boolean).join(' · ')}
              </p>
            )}
          </div>

        </div>
      </div>

      {/* ── Tabs ── */}
      <div className="ig-profile__tabs">
        <button
          className={`ig-profile__tab ${tab === 'works' ? 'ig-profile__tab--active' : ''}`}
          onClick={() => setTab('works')}
        >
          <GridIcon /> Works {artworks.length > 0 && `(${artworks.length})`}
        </button>
        <button
          className={`ig-profile__tab ${tab === 'saved' ? 'ig-profile__tab--active' : ''}`}
          onClick={() => setTab('saved')}
        >
          <SavedIcon /> Saved
        </button>
      </div>

      {/* ── Body ── */}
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