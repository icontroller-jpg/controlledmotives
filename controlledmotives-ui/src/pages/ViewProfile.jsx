import { useState, useEffect } from 'react';
import CollectorCard from '../components/CollectorCard';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import './Profile.css';

export default function ViewProfile() {
  const { username } = useParams();

  const [profile, setProfile] = useState(null);
  const [artworks, setArtworks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [tab, setTab] = useState('works');
  const [following, setFollowing] = useState(false);
  const [followLoading, setFollowLoading] = useState(false);

  const navigate = useNavigate();
  const isLoggedIn = !!localStorage.getItem('access_token');

  useEffect(() => {
    if (!username) return;

    const load = async () => {
      try {
        const [profileData, postsData] = await Promise.all([
          api.getUserProfile(username),
          api.getUserPosts(username),
        ]);

        setProfile(profileData);
        setFollowing(profileData?.is_following ?? false);

        const posts = Array.isArray(postsData)
          ? postsData
          : (postsData?.results || []);

        setArtworks(posts.filter(p => p?.id));

        const userType =
          profileData?.user?.user_type ||
          profileData?.user_type ||
          profileData?.profile?.user_type;

        const isGallery =
          userType === 'gallery' || !!profileData?.gallery;

        setTab(isGallery ? 'exhibitions' : 'works');

      } catch (err) {
        console.error(err);
        setError(true);
      } finally {
        setLoading(false);
      }
    };

    load();
  }, [username]);

  const handleFollow = async () => {
    if (!isLoggedIn) return navigate('/login');

    setFollowLoading(true);
    try {
      await api.toggleFollow(profile.user.id);
      setFollowing(v => !v);
    } catch {}
    finally {
      setFollowLoading(false);
    }
  };

  if (loading) return <div className="ig-profile">Loading...</div>;

  if (error) return (
    <div className="ig-profile">
      <h3>Profile not found</h3>
      <button onClick={() => navigate(-1)}>Go back</button>
    </div>
  );

  if (!profile) return null;

  /* ── SAFE NORMALIZATION (THIS FIXES EVERYTHING) ── */
  const user = profile?.user || profile;
  const artist = profile?.artist || {};
  const gallery = profile?.gallery || {};

  const userType =
    user?.user_type ||
    profile?.user_type ||
    null;

  const isGallery =
    userType === 'gallery' || !!gallery?.gallery_name;

  const name =
    gallery?.gallery_name ||
    user?.username ||
    'User';

  const avatar =
    gallery?.profile_picture ||
    artist?.profile_picture ||
    user?.profile_picture;

  const bio =
    gallery?.bio ||
    artist?.bio ||
    '';

  const followers = profile?.followers_count ?? 0;
  const followingCount = profile?.following_count ?? 0;

  const followBtn = (
    <button
      onClick={handleFollow}
      disabled={followLoading}
      className="ig-btn ig-btn--secondary"
    >
      {following ? 'Following' : 'Follow'}
    </button>
  );

  const ShareBtn = (
    <button
      className="ig-btn ig-btn--secondary"
      onClick={() => navigator.clipboard.writeText(window.location.href)}
    >
      Share
    </button>
  );

  const ArtworkGrid = () => (
    <div className="ig-profile__grid">
      {artworks.map((post, i) => (
        <CollectorCard
          key={post.id}
          artwork={{
            ...post,
            artist: post.user?.username,
            description: post.caption,
            mint_date: post.created_at,
          }}
          index={i}
        />
      ))}
    </div>
  );

  /* ── GALLERY ── */
  if (isGallery) {
    return (
      <div className="ig-profile ig-profile--gallery">

        <div className="gallery-header">
          <h1>{name}</h1>
          <p>{bio}</p>

          <div>
            {followBtn}
            {ShareBtn}
          </div>
        </div>

        <div className="ig-profile__stats">
          <span>{artworks.length} exhibitions</span>
          <span>{followers} followers</span>
        </div>

        <div className="ig-profile__tabs">
          <button onClick={() => setTab('exhibitions')}>Exhibitions</button>
          <button onClick={() => setTab('artists')}>Artists</button>
        </div>

        {tab === 'exhibitions' && <ArtworkGrid />}
      </div>
    );
  }

  /* ── ARTIST ── */
  return (
    <div className="ig-profile">

      <div className="ig-profile__header">
        <img src={avatar} alt="" />
        <h1>{name}</h1>

        <div>
          {followBtn}
          {ShareBtn}
        </div>

        <p>{bio}</p>

        <div>
          <span>{artworks.length} works</span>
          <span>{followers} followers</span>
          <span>{followingCount} following</span>
        </div>
      </div>

      <div className="ig-profile__tabs">
        <button onClick={() => setTab('works')}>Works</button>
        <button onClick={() => setTab('saved')}>Saved</button>
      </div>

      {tab === 'works' && <ArtworkGrid />}
    </div>
  );
}