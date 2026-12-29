import { useState, useEffect } from 'react';
import { ArtistProfileView, GalleryProfileView, CollectorProfileView } from '../components/ProfileViews';
import { getStudioFilm, saveStudioFilm, removeStudioFilm } from '../api/studioFilm';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import {
  SchemaMarkup,
  buildArtistSchema,
  buildGallerySchema,
  buildBreadcrumbSchema
} from "../components/SEO/StructuredData";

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
  const [following,     setFollowing]     = useState(false);
  const [followLoading, setFollowLoading] = useState(false);
  const [film,          setFilm]          = useState(null);
  const navigate                          = useNavigate();

  const isLoggedIn = !!localStorage.getItem('access_token');

  useEffect(() => {
    if (!username) return;
    getStudioFilm(username).then(setFilm).catch(() => setFilm(null));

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
      GALLERY and COLLECTOR layouts (ProfileViews)
  ═══════════════════════════════════════════ */
  const isOwnPage = isLoggedIn && localStorage.getItem('username') === username;

  if (isGallery) {
    return (
      <>
        <SchemaMarkup data={profileSchema} />
        <SchemaMarkup data={breadcrumbSchema} />
        <GalleryProfileView
          name={galleryUser.gallery_name || name}
          avatar={galleryUser.profile_picture || avatar}
          bio={bio}
          city={galleryUser.city || location}
          category={category}
          isVerified={isVerified}
          joined={user?.date_joined}
          followersCount={followers_count}
          artistsCount={artists_count}
          exhibitions={artworks}
          currentExhibition={currentExhibition}
          galleryId={user?.id || profile?.user?.id}
          following={following}
          followLoading={followLoading}
          onFollow={handleFollow}
          isOwner={isOwnPage}
        />
      </>
    );
  }

  if (isCollector) {
    return (
      <>
        <SchemaMarkup data={profileSchema} />
        <SchemaMarkup data={breadcrumbSchema} />
        <CollectorProfileView
          name={name}
          avatar={avatar}
          bio={bio}
          isVerified={collectorUser.is_verified}
          joined={user?.date_joined}
          followersCount={followers_count}
          followingCount={following_count}
          collection={ownedCollection}
          followingArtists={followingArtists}
          totalInvested={totalInvested}
          following={following}
          followLoading={followLoading}
          onFollow={handleFollow}
          isOwner={isOwnPage}
          onOpenArtist={(u) => navigate(`/profile/${u}`)}
        />
      </>
    );
  }

  /* ═══════════════════════════════════════════
      ARTIST LAYOUT — the collector's view (ArtistProfileView).
  ═══════════════════════════════════════════ */
  return (
    <>
      <SchemaMarkup data={profileSchema} />
      <SchemaMarkup data={breadcrumbSchema} />
      <ArtistProfileView
        name={name}
        avatar={avatar}
        bio={bio}
        medium={medium}
        location={location}
        isVerified={isVerified}
        joined={user?.date_joined}
        followersCount={followers_count}
        works={artworks}
        following={following}
        followLoading={followLoading}
        onFollow={handleFollow}
        isOwner={isOwnPage}
        film={film}
        onFilmSave={async (file, caption) => setFilm(await saveStudioFilm(file, caption))}
        onFilmRemove={async () => { await removeStudioFilm(); setFilm(null); }}
      />
    </>
  );
}