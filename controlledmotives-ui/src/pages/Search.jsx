import { useState, useCallback, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import CollectorCard from '../components/CollectorCard';
import './Search.css';

const TABS = ['All', 'Works', 'Artists', 'Galleries'];

const normalize = (data) =>
  Array.isArray(data) ? data : (data?.results ?? []);

// ── User card (artist / collector) ────────────────────────────────────────

function UserCard({ user, index }) {
  const navigate = useNavigate();

  const username    = user.username;
  // FIXED — was reading `user.profile_image_url`, which doesn't exist
  // anywhere in the API responses this app actually uses. Every other
  // screen (Profile.jsx, ViewProfile.jsx) reads the avatar off
  // `profile_picture` — this just brings Search in line with that, so
  // search results show the same picture the user set on their profile
  // instead of always falling back to the initial-letter placeholder.
  const avatar      = user.profile_image_url;{

  const isCollector = user.is_collector;

  const handleClick = () => {
    if (isCollector) {
      navigate(`/collector/${username}`);
    } else {
      navigate(`/profile/${username}`);
    }
  };

  const handleSend = (e) => {
    e.stopPropagation();
    navigate(`/wallet/send?to=${username}`);
  };

  return (
    <div
      className="sr-user"
      style={{ animationDelay: `${index * 0.05}s` }}
      onClick={handleClick}
    >
    <div className="sr-user__avatar">
      {avatar ? (
        <img
          src={avatar}
          alt={username}
          onLoad={e => e.target.classList.add('is-loaded')}
        />
      ) : (
        <span>{(username || '?').charAt(0).toUpperCase()}</span>
      )}
    </div>

      <div className="sr-user__info">
        <p className="sr-user__name">{username}</p>
        <p className="sr-user__handle">@{username}</p>
        {isCollector && (
          <span className="sr-user__collector-badge">Verified Collector</span>
        )}
      </div>

      <div className="sr-user__actions">
        <button
          className="sr-user__send-btn"
          onClick={handleSend}
          title={`Send to @${username}`}
        >
          Send
        </button>
        <span className="sr-user__arrow">→</span>
      </div>
    </div>
  );
}

// ── Gallery user card (user_type === 'gallery') ────────────────────────────

function GalleryUserCard({ user, index }) {
  const navigate = useNavigate();

  const username    = user.username;
  // FIXED — same field-name mismatch as UserCard above.
  const avatar      = user.profile_picture;
  const galleryName = user.gallery_name || username;
  const city        = user.city;
  const isVerified  = user.is_verified;

  const handleClick = () => navigate(`/profile/${username}`);

  const handleSend = (e) => {
    e.stopPropagation();
    navigate(`/wallet/send?to=${username}`);
  };

  return (
    <div
      className="sr-gallery-user"
      style={{ animationDelay: `${index * 0.05}s` }}
      onClick={handleClick}
    >
    <div className="sr-gallery-user__avatar">
      {avatar ? (
        <img
          src={avatar}
          alt={galleryName}
          onLoad={e => e.target.classList.add('is-loaded')}
        />
      ) : (
        <span>{(galleryName || '?').charAt(0).toUpperCase()}</span>
      )}
    </div>

      <div className="sr-gallery-user__info">
        <div className="sr-gallery-user__name-row">
          <p className="sr-gallery-user__name">{galleryName}</p>
          {isVerified && (
            <span className="sr-gallery-user__verified" title="Verified Gallery">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <polyline points="20 6 9 17 4 12" />
              </svg>
            </span>
          )}
        </div>
        <p className="sr-gallery-user__handle">@{username}</p>
        {city && <p className="sr-gallery-user__meta">{city}</p>}
      </div>

      <div className="sr-user__actions">
        <button
          className="sr-user__send-btn"
          onClick={handleSend}
          title={`Send to @${username}`}
        >
          Send
        </button>
        <span className="sr-user__arrow">→</span>
      </div>
    </div>
  );
}

// ── Art gallery model card (ArtGallery objects) ────────────────────────────

function GalleryCard({ gallery, index }) {
  const navigate = useNavigate();
  return (
    <div
      className="sr-gallery"
      style={{ animationDelay: `${index * 0.05}s` }}
      onClick={() => navigate(`/gallery`)}
    >
      <div className="sr-gallery__img-wrap">
        {gallery.cover_image || gallery.image_url
          ? <img src={gallery.cover_image || gallery.image_url} alt={gallery.title} />
          : <div className="sr-gallery__placeholder" />
        }
      </div>
      <div className="sr-gallery__info">
        <p className="sr-gallery__title">{gallery.title || gallery.name || 'Untitled Gallery'}</p>
        {gallery.description && <p className="sr-gallery__desc">{gallery.description}</p>}
      </div>
    </div>
  );
}

// ── Main Search ────────────────────────────────────────────────────────────

export default function Search() {
  const [query,    setQuery]    = useState('');
  const [tab,      setTab]      = useState('All');
  const [results,  setResults]  = useState({ artworks: [], users: [], galleryUsers: [], galleries: [] });
  const [loading,  setLoading]  = useState(false);
  const [searched, setSearched] = useState(false);
  const debounceRef = useRef(null);

  const runSearch = useCallback(async (q) => {
    if (!q.trim()) return;
    setLoading(true);
    setSearched(true);

    try {
      const term = q.toLowerCase();

      const [searchData, artworksData, galleriesData, usersData] = await Promise.all([
        api.search(q).catch(() => null),
        api.getArtworks().catch(() => []),
        api.getArtGalleries().catch(() => []),
        api.searchUsers(q).catch(() => ({ results: [] })),
      ]);

      // ── Artworks ──────────────────────────────────────────────────────────
      const searchArtworks   = normalize(searchData?.artworks ?? searchData?.works ?? []);
      const filteredArtworks = normalize(artworksData).filter(a =>
        a.title?.toLowerCase().includes(term) ||
        a.description?.toLowerCase().includes(term) ||
        a.caption?.toLowerCase().includes(term) ||
        a.artist_name?.toLowerCase().includes(term) ||
        a.user?.username?.toLowerCase().includes(term) ||
        a.medium?.toLowerCase().includes(term) ||
        a.category?.toLowerCase().includes(term)
      );
      const artworkMap = new Map();
      [...searchArtworks, ...filteredArtworks].forEach(a => {
        if (a?.id) artworkMap.set(a.id, a);
      });
      const artworks = [...artworkMap.values()];

      // ── Users — flat shape only, same as SendInternal ─────────────────────
      const directUsers = normalize(usersData?.results ?? usersData);
      const allUserMap  = new Map();
      directUsers.forEach(u => {
        const key = u.username || u.id;
        if (key) allUserMap.set(key, u);
      });
      const allUsers = [...allUserMap.values()];

      // ── Split: gallery accounts vs regular users ───────────────────────────
      const galleryUsers = allUsers.filter(u => u.user_type === 'gallery');
      const users        = allUsers.filter(u => u.user_type !== 'gallery');

      // ── ArtGallery model objects ───────────────────────────────────────────
      const searchGalleries   = normalize(searchData?.galleries ?? []);
      const filteredGalleries = normalize(galleriesData).filter(g =>
        g.title?.toLowerCase().includes(term) ||
        g.name?.toLowerCase().includes(term) ||
        g.description?.toLowerCase().includes(term)
      );
      const galleryMap = new Map();
      [...searchGalleries, ...filteredGalleries].forEach(g => {
        if (g?.id) galleryMap.set(g.id, g);
      });

      setResults({
        artworks,
        users,
        galleryUsers,
        galleries: [...galleryMap.values()],
      });
    } catch (err) {
      console.error('Search error:', err);
      setResults({ artworks: [], users: [], galleryUsers: [], galleries: [] });
    } finally {
      setLoading(false);
    }
  }, []);

  const handleChange = (e) => {
    const val = e.target.value;
    setQuery(val);
    clearTimeout(debounceRef.current);
    if (val.trim()) {
      debounceRef.current = setTimeout(() => runSearch(val), 400);
    } else {
      setSearched(false);
      setResults({ artworks: [], users: [], galleryUsers: [], galleries: [] });
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter') {
      clearTimeout(debounceRef.current);
      runSearch(query);
    }
  };

  useEffect(() => () => clearTimeout(debounceRef.current), []);

  const totalCount =
    results.artworks.length +
    results.users.length +
    results.galleryUsers.length +
    results.galleries.length;

  const showArtworks  = tab === 'All' || tab === 'Works';
  const showUsers     = tab === 'All' || tab === 'Artists';
  const showGalleries = tab === 'All' || tab === 'Galleries';

  const galleriesCount = results.galleryUsers.length + results.galleries.length;

  return (
    <div className="search-page">

      <div className="search-page__bar-wrap">
        <div className="search-page__bar">
          <svg className="search-page__icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="11" cy="11" r="7" /><path d="M16.5 16.5l4 4" />
          </svg>
          <input
            className="search-page__input"
            type="text"
            placeholder="Search works, artists, galleries…"
            value={query}
            onChange={handleChange}
            onKeyDown={handleKeyDown}
            autoFocus
          />
          {query && (
            <button
              className="search-page__clear"
              onClick={() => {
                clearTimeout(debounceRef.current);
                setQuery('');
                setSearched(false);
                setResults({ artworks: [], users: [], galleryUsers: [], galleries: [] });
              }}
            >
              ✕
            </button>
          )}
          <button
            className="search-page__submit"
            onClick={() => { clearTimeout(debounceRef.current); runSearch(query); }}
          >
            Search
          </button>
        </div>
      </div>

      {!searched && !loading && (
        <div className="search-page__empty">
          <p className="search-page__empty-hint">Type to search across works, artists and galleries</p>
        </div>
      )}

      {loading && (
        <div className="search-page__loading">
          <div className="search-page__spinner" />
        </div>
      )}

      {searched && !loading && (
        <>
          <div className="search-page__tabs">
            {TABS.map(t => {
              const count =
                t === 'All'       ? totalCount              :
                t === 'Works'     ? results.artworks.length :
                t === 'Artists'   ? results.users.length    :
                t === 'Galleries' ? galleriesCount          : 0;
              return (
                <button
                  key={t}
                  className={`search-page__tab ${tab === t ? 'search-page__tab--active' : ''}`}
                  onClick={() => setTab(t)}
                >
                  {t}
                  {count > 0 && (
                    <span className="search-page__tab-count">{count}</span>
                  )}
                </button>
              );
            })}
          </div>

          {totalCount === 0 && (
            <div className="search-page__empty">
              <p className="search-page__empty-title">No results for "{query}"</p>
              <p className="search-page__empty-hint">Try a different search term</p>
            </div>
          )}

          <div className="search-page__results">

            {/* ── Artists ── */}
            {showUsers && results.users.length > 0 && (
              <section className="search-page__section">
                {tab === 'All' && <h2 className="search-page__section-title">Artists</h2>}
                <div className="search-page__users">
                  {results.users.map((u, i) => (
                    <UserCard key={u.id || i} user={u} index={i} />
                  ))}
                </div>
              </section>
            )}

            {/* ── Works ── */}
            {showArtworks && results.artworks.length > 0 && (
              <section className="search-page__section">
                {tab === 'All' && <h2 className="search-page__section-title">Works</h2>}
                <div className="collector-grid">
                  {results.artworks.map((artwork, i) => (
                    <CollectorCard
                      key={artwork.id}
                      index={i}
                      expandable={true}
                      artwork={artwork}
                    />
                  ))}
                </div>
              </section>
            )}

            {/* ── Galleries ── */}
            {showGalleries && (results.galleryUsers.length > 0 || results.galleries.length > 0) && (
              <section className="search-page__section">
                {tab === 'All' && <h2 className="search-page__section-title">Galleries</h2>}

                {results.galleryUsers.length > 0 && (
                  <div className="search-page__users">
                    {results.galleryUsers.map((u, i) => (
                      <GalleryUserCard key={u.id || i} user={u} index={i} />
                    ))}
                  </div>
                )}

                {results.galleries.length > 0 && (
                  <div className="search-page__galleries">
                    {results.galleries.map((g, i) => (
                      <GalleryCard key={g.id || i} gallery={g} index={i} />
                    ))}
                  </div>
                )}
              </section>
            )}

          </div>
        </>
      )}

    </div>
  );
}