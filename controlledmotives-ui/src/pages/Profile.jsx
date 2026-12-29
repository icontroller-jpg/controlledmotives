import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { ArtistInvitations } from '../components/GalleryArtists';
import { ArtistProfileView, GalleryProfileView, CollectorProfileView } from '../components/ProfileViews';
import { getStudioFilm, saveStudioFilm, removeStudioFilm } from '../api/studioFilm';

export default function Profile() {
  const [user,          setUser]          = useState(null);
  const [posts,         setPosts]         = useState([]);
  const [savedItems,    setSavedItems]    = useState([]);
  const [collectorData, setCollectorData] = useState(null);
  const [loading,       setLoading]       = useState(true);
  const [film,          setFilm]          = useState(null);
  const navigate                          = useNavigate();

  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (!token) { navigate('/login'); return; }

    const loadProfile = async () => {
      try {
        try { await api.refreshToken(); } catch {}

        const profile  = await api.getMyProfile();
        const username = profile?.user?.username;
        if (username) localStorage.setItem('username', username);

        // is_verified: the `me` view sends this at both profile.user.is_verified
        // and (for galleries) profile.gallery.is_verified — same underlying
        // CustomUser field either way, so spreading user last here is safe;
        // it isn't a case where the two sources could disagree.
        const userData = {
          ...(profile?.artist  || {}),
          ...(profile?.gallery || {}),
          ...(profile?.user    || {}),
          followers_count: 0,
          following_count: 0,
        };
        setUser(userData);

        const isCollectorAccount = userData.user_type === 'collector';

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

        if (!isCollectorAccount && userData.user_type !== 'gallery' && username) {
          getStudioFilm(username).then(setFilm).catch(() => setFilm(null));
        }

        api.getSavedPosts()
          .then((savedData) => {
            const saved = savedData?.results || savedData?.saved_ids || savedData || [];
            setSavedItems(Array.isArray(saved) ? saved : []);
          })
          .catch(() => setSavedItems([]));

        if (isCollectorAccount) {
          api.getUrl(`/api/collector/${username}/`)
            .then((data) => {
              setCollectorData({
                collection:        data?.collection ?? [],
                following_artists: data?.following_artists ?? [],
              });
              // CHANGED — /api/collector/:username/ now also returns
              // is_verified (backend fix), so pick it up here too. The
              // `me` response above should already carry the same value,
              // but this keeps CollectorHeader correct even if this call
              // resolves after the initial setUser() and the two ever
              // drift (e.g. an admin verifies mid-session).
              if (typeof data?.is_verified === 'boolean') {
                setUser(prev => ({ ...prev, is_verified: data.is_verified }));
              }
            })
            .catch(() => setCollectorData({ collection: [], following_artists: [] }));
        } else {
          const postsData = await api.getUserPosts(username);
          const all = Array.isArray(postsData) ? postsData : (postsData?.results || []);
          setPosts(all.filter(p => p.user?.username === username));
        }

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

  const isGallery   = user.user_type === 'gallery';
  const isCollector = user.user_type === 'collector';

  const name = user.username || user.email || 'Artist';

  const currentExhibition = isGallery && posts.length > 0
    ? {
        title: user.current_exhibition?.title || posts[0]?.title || posts[0]?.caption,
        dates: user.current_exhibition?.dates || '',
      }
    : null;

  const ownedCollection = collectorData?.collection ?? [];
  const followingArtists = collectorData?.following_artists ?? [];
  const totalInvested = ownedCollection.reduce(
    (sum, p) => sum + (parseFloat(p.price) || 0),
    0
  );

  if (isGallery) {
    return (
      <GalleryProfileView
        name={user.gallery_name || name}
        avatar={user.profile_picture}
        bio={user.bio}
        city={user.city}
        category={user.category}
        isVerified={!!user.is_verified}
        joined={user.date_joined}
        followersCount={user.followers_count}
        artistsCount={user.artists_count}
        exhibitions={posts}
        currentExhibition={currentExhibition}
        galleryId={user.id}
        isOwner
        saved={savedItems}
      />
    );
  }

  if (isCollector) {
    return (
      <CollectorProfileView
        name={name}
        avatar={user.profile_picture}
        bio={user.bio}
        isVerified={!!user.is_verified}
        joined={user.date_joined}
        followersCount={user.followers_count}
        followingCount={user.following_count}
        collection={ownedCollection}
        followingArtists={followingArtists}
        totalInvested={totalInvested}
        isOwner
        saved={savedItems}
        onOpenArtist={(u) => navigate(`/profile/${u}`)}
      />
    );
  }

  return (
    <ArtistProfileView
      name={name}
      avatar={user.profile_picture}
      bio={user.bio}
      medium={user.medium}
      location={user.location || user.city}
      isVerified={!!user.is_verified}
      joined={user.date_joined}
      followersCount={user.followers_count}
      works={posts}
      isOwner
      saved={savedItems}
      invitations={<ArtistInvitations />}
      film={film}
      onFilmSave={async (file, caption) => setFilm(await saveStudioFilm(file, caption))}
      onFilmRemove={async () => { await removeStudioFilm(); setFilm(null); }}
    />
  );
}