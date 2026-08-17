import { useState, useEffect } from 'react';
import CollectorCard from '../components/CollectorCard';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { GalleryArtistsTab, ArtistInvitations } from '../components/GalleryArtists';
import  '../components/GalleryArtists.css'
import {
  SchemaMarkup,
  buildArtistSchema,
  buildGallerySchema,
  buildBreadcrumbSchema
} from "../components/SEO/StructuredData";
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

const FollowingIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
    width="12" height="12">
    <circle cx="9" cy="7" r="4" />
    <path d="M2 21v-2a4 4 0 014-4h6a4 4 0 014 4v2" />
    <path d="M17 11l2 2 4-4" />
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

function formatPrice(value) {
  if (!value) return '$0';
  return `$${parseFloat(value).toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
}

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
  // CHANGED — resolved the same way as everything else on this merged
  // object: top-level first (user_profile_by_username nests it under
  // `user.is_verified`, and galleryUser spreads `user` into the root),
  // falling back to the nested gallery/artist shapes for safety.
  const isVerified = user.is_verified ?? user.gallery?.is_verified ?? user.artist?.is_verified ?? false;

  return (
    <div className="gallery-header">
      <div className="gallery-header__inner">

        {/* Top row: badge + follow/share actions */}
        <div className="gallery-header__top">
          {/* CHANGED — was unconditional with a comment explaining it was
              deliberately NOT wired to a real field. It now is: gated on
              is_verified, which user_profile_by_username actually
              returns (`user.is_verified` in the API response). The
              schema.org `verified` prop passed to buildGallerySchema
              below now uses the same value, so the UI badge and the
              structured data can no longer disagree with each other. */}
          {isVerified ? (
            <div className="gallery-badge">
              <VerifiedBadge />
              <span>Verified Gallery</span>
            </div>
          ) : <div />}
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

/* ── Collector view header (read-only, visitor perspective) ──────────
   Mirrors GalleryViewHeader structurally (badge row, then avatar +
   identity), but renders with the gold `.collector-header` / `.collector-
   badge` classes from Profile.css instead of the gallery's dark theme —
   same visual split the owner-facing Profile.jsx already established
   between CollectorHeader and GalleryHeader. Actions are Follow/Share
   (visitor), not Edit/Wallet (owner). ─────────────────────────────── */
function CollectorViewHeader({ user, following, followLoading, onFollow }) {
  const name    = user.username || user.name || 'Collector';
  const initial = name.charAt(0).toUpperCase();
  const avatar  = user.profile_picture;
  // CHANGED — gated on the real field, same as GalleryViewHeader.
  const isVerified = !!user.is_verified;

  return (
    <div className="collector-header">
      <div className="collector-header__inner">

        <div className="collector-header__top">
          {isVerified ? (
            <div className="collector-badge">
              <VerifiedBadge />
              <span>Verified Collector</span>
            </div>
          ) : <div />}
          <div className="gallery-header__actions">
            <button
              className="ig-btn ig-btn--collector-edit"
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
              className="ig-btn ig-btn--collector-icon"
              onClick={() => navigator.clipboard?.writeText(window.location.href)}
            >
              Share
            </button>
          </div>
        </div>

        <div className="collector-header__identity">
          <div className="collector-header__avatar">
            {avatar
              ? <img src={avatar} alt={name} className="collector-header__avatar-img" />
              : <span>{initial}</span>
            }
          </div>
          <div className="gallery-header__identity-text">
            <h1 className="collector-header__name">{name}</h1>
            <p className="collector-header__meta">Collector</p>
          </div>
        </div>

      </div>
    </div>
  );
}

/* ── Collector Stats (read-only view) ── */
function CollectorViewStats({ ownedCount, followersCount, followingCount, totalInvested }) {
  return (
    <div className="ig-profile__stats">
      <div className="ig-profile__stat">
        <span className="ig-profile__stat-value">{ownedCount}</span>
        <span className="ig-profile__stat-label">works owned</span>
      </div>
      <div className="ig-profile__stat">
        <span className="ig-profile__stat-value">{followersCount ?? 0}</span>
        <span className="ig-profile__stat-label">followers</span>
      </div>
      <div className="ig-profile__stat">
        <span className="ig-profile__stat-value">{followingCount ?? 0}</span>
        <span className="ig-profile__stat-label">following</span>
      </div>
      <div className="ig-profile__stat">
        <span className="ig-profile__stat-value">{formatPrice(totalInvested)}</span>
        <span className="ig-profile__stat-label">invested</span>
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
  const [collectorData, setCollectorData] = useState(null);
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

        // user_type isn't returned by getUserProfile (backend gap).
        // Strategy: check the API response first, then fall back to
        // localStorage (works when the viewer IS the profile owner),
        // then use searchUsers which sends auth and returns user_type.
        let detectedUserType =
          profileData.user_type ||
          profileData.user?.user_type;

        if (!detectedUserType) {
          // If this is the logged-in user's own profile, localStorage has it
          const storedUsername = localStorage.getItem('username');
          const storedType     = localStorage.getItem('user_type');
          if (storedUsername === username && storedType) {
            detectedUserType = storedType;
          } else {
            // For other users' profiles use searchUsers (auth=true, works)
            try {
              const searchData = await api.searchUsers(username);
              const allResults = [
                ...(searchData?.users     || []),
                ...(searchData?.artists   || []),
                ...(searchData?.galleries || []),
                ...(searchData?.results   || []),
                ...(Array.isArray(searchData) ? searchData : []),
              ];
              const match = allResults.find(r =>
                (r.username || r.user?.username) === username
              );
              detectedUserType = match?.user_type || match?.user?.user_type || 'artist';
            } catch {
              detectedUserType = 'artist';
            }
          }
        }

        setProfile({ ...profileData, _detectedUserType: detectedUserType });
        setFollowing(profileData?.is_following ?? false);

        const all = Array.isArray(worksData)
          ? worksData
          : (worksData?.results || []);
        setArtworks(all.filter(p => p.user?.username === username));

        if (detectedUserType === 'collector') {
          api.getUrl(`/api/collector/${username}/`)
            .then((data) => {
              setCollectorData({
                collection:        data?.collection ?? [],
                following_artists: data?.following_artists ?? [],
                // NEW — /api/collector/:username/ now returns is_verified
                // (backend fix). getUserProfile's own `user.is_verified`
                // should already match, but this covers the case where
                // this call resolves after the initial setProfile() and
                // the two would otherwise briefly disagree.
                is_verified:       data?.is_verified ?? false,
              });
            })
            .catch(() => setCollectorData({ collection: [], following_artists: [], is_verified: false }));
        }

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

  const userType    = profile._detectedUserType || profile.user_type || user?.user_type || 'artist';
  const isGallery   = userType === 'gallery';
  const isCollector = userType === 'collector';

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
  // NEW — user_profile_by_username returns this at `user.is_verified`
  // for every account type (artist, gallery, collector alike), so this
  // one resolution covers all three branches below.
  const isVerified = user?.is_verified ?? profile.is_verified ?? false;

  const galleryUser = {
    ...profile,
    ...(gallery  || {}),
    ...(user     || {}),
    ...(artist   || {}),
    bio,
    category,
    followers_count,
    is_verified: isVerified,
  };

  const collectorUser = {
    ...profile,
    ...(user || {}),
    profile_picture: avatar,
    // Prefer the dedicated collector endpoint's value once it's loaded
    // (collectorData), since it's the source of truth for this account
    // type; fall back to the getUserProfile value in the meantime so the
    // badge doesn't flash unverified before that second call resolves.
    is_verified: collectorData?.is_verified ?? isVerified,
  };

  const currentExhibition = isGallery && artworks.length > 0
    ? {
        title: galleryUser.current_exhibition?.title
          || artworks[0]?.title
          || artworks[0]?.caption,
        dates: galleryUser.current_exhibition?.dates || '',
      }
    : null;

  const ownedCollection  = collectorData?.collection ?? [];
  const followingArtists = collectorData?.following_artists ?? [];
  const totalInvested = ownedCollection.reduce(
    (sum, p) => sum + (parseFloat(p.price) || 0),
    0
  );

  const pageUrl = `https://controlledmotives.com/profile/${username}`;

  const profileSchema = isGallery
    ? buildGallerySchema({
        name,
        bio,
        imageUrl: avatar,
        city: location,
        pageUrl,
        // CHANGED — was hardcoded `false` with a comment saying to flip
        // it once a real field existed. It now does: same isVerified
        // value the badge above renders from, so the JSON-LD and the
        // visible UI can't disagree.
        verified: isVerified,
      })
    : buildArtistSchema({
        name,
        bio,
        imageUrl: avatar,
        username,
        pageUrl,
        sameAs: [],
      });

  const breadcrumbSchema = buildBreadcrumbSchema([
    { name: "Home", url: "https://controlledmotives.com/" },
    { name: isGallery ? "Brands" : "Artists", url: `https://controlledmotives.com/${isGallery ? 'brands' : 'artists'}` },
    { name, url: pageUrl }
  ]);

  /* ═══════════════════════════════════════════
      GALLERY LAYOUT
  ═══════════════════════════════════════════ */
  if (isGallery) {
    return (
      <div className="ig-profile ig-profile--gallery page-enter">

        <SchemaMarkup data={profileSchema} />
        <SchemaMarkup data={breadcrumbSchema} />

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
            <GalleryArtistsTab
              isOwner={false}
              galleryId={user?.id || profile?.user?.id}
            />
          )}
        </div>
      </div>
    );
  }

  /* ═══════════════════════════════════════════
      COLLECTOR LAYOUT
  ═══════════════════════════════════════════ */
  if (isCollector) {
    return (
      <div className="ig-profile ig-profile--collector page-enter">

        <SchemaMarkup data={profileSchema} />
        <SchemaMarkup data={breadcrumbSchema} />

        <CollectorViewHeader
          user={collectorUser}
          following={following}
          followLoading={followLoading}
          onFollow={handleFollow}
        />

        <CollectorViewStats
          ownedCount={ownedCollection.length}
          followersCount={followers_count}
          followingCount={following_count}
          totalInvested={totalInvested}
        />

        <div className="ig-profile__tabs">
          <button
            className={`ig-profile__tab ${tab === 'works' ? 'ig-profile__tab--active' : ''}`}
            onClick={() => setTab('works')}
          >
            <GridIcon /> Collection {ownedCollection.length > 0 && `(${ownedCollection.length})`}
          </button>
          <button
            className={`ig-profile__tab ${tab === 'following' ? 'ig-profile__tab--active' : ''}`}
            onClick={() => setTab('following')}
          >
            <FollowingIcon /> Following
          </button>
        </div>

        <div className="ig-profile__body">
          {tab === 'works' && (
            ownedCollection.length > 0 ? (
              <div className="ig-profile__grid">
                {ownedCollection.map((post, i) => (
                  <CollectorCard
                    key={post.id}
                    index={i}
                    expandable={true}
                    contentType="post"
                    artwork={post}
                  />
                ))}
              </div>
            ) : (
              <div className="ig-profile__empty">
                <div className="ig-profile__empty-icon"><GridIcon /></div>
                <h3>No works acquired yet</h3>
                <p>Pieces this collector buys will appear here.</p>
              </div>
            )
          )}

          {tab === 'following' && (
            followingArtists.length > 0 ? (
              <div className="ig-profile__grid">
                {followingArtists.map((artistItem, i) => {
                  const artistName =
                    artistItem.user?.first_name ||
                    artistItem.user?.username    ||
                    artistItem.username          ||
                    'Artist';
                  const artistUsername = artistItem.user?.username ?? artistItem.username;
                  return (
                    <div
                      key={artistItem.id ?? i}
                      className="ig-profile__empty"
                      style={{ cursor: artistUsername ? 'pointer' : 'default', padding: '1.5rem' }}
                      onClick={() => artistUsername && navigate(`/profile/${artistUsername}`)}
                    >
                      <h3 style={{ marginBottom: 4 }}>{artistName}</h3>
                      <p>{artistItem.category || 'Artist'}</p>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="ig-profile__empty">
                <div className="ig-profile__empty-icon"><FollowingIcon /></div>
                <h3>Not following anyone yet</h3>
                <p>Artists this collector follows will show up here.</p>
              </div>
            )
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

      <SchemaMarkup data={profileSchema} />
      <SchemaMarkup data={breadcrumbSchema} />

      {/* ── Header ── */}
      <div className="ig-profile__header">

        {/* Avatar */}
        <div className="ig-profile__avatar-wrap">
          {avatar ? (
            // CHANGED — added the same onLoad handler Profile.jsx's owner-view
            // artist avatar already has. .ig-profile__avatar starts at
            // opacity: 0 in Profile.css and only reaches opacity: 1 via the
            // .is-loaded class toggled here; without this handler the image
            // loads successfully over the network but stays permanently
            // invisible ("blank, not broken").
            <img
              src={avatar}
              alt={name}
              className="ig-profile__avatar"
              onLoad={e => e.target.classList.add('is-loaded')}
            />
          ) : (
            <div className="ig-profile__avatar-placeholder">
              {name.charAt(0).toUpperCase()}
            </div>
          )}
        </div>

        {/* Info */}
        <div className="ig-profile__info">

          <div className="ig-profile__top-row">
            <h1 className="ig-profile__username">
              {name}
              {/* NEW — artists had no verified indicator in the visitor
                  view either. Same inline treatment as the owner-facing
                  Profile.jsx artist branch. */}
              {isVerified && (
                <span
                  className="ig-profile__verified-inline"
                  title="Verified"
                  style={{ display: 'inline-flex', marginLeft: 6, verticalAlign: 'middle', color: '#0095f6' }}
                >
                  <VerifiedBadge />
                </span>
              )}
            </h1>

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