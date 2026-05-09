import { useState, useCallback, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import CollectorCard from '../components/CollectorCard';
import './Search.css';

const TABS = ['All', 'Works', 'Artists', 'Galleries'];

const normalize = (data) =>
  Array.isArray(data) ? data : (data?.results ?? []);

function UserCard({ user, index }) {
  const navigate = useNavigate();

  const username   = user.user?.username || user.username;
  const avatar     = user.profile_picture || user.profile_image_url;
  const bio        = user.bio;
  const category   = user.category;
  const medium     = user.medium;
  const isCollector = user.is_collector || user.user?.is_collector;
  const name       = user.user?.first_name
    ? `${user.user.first_name} ${user.user.last_name}`.trim()
    : username;

  const handleClick = () => {
    if (isCollector) {
      navigate(`/collector/${username}`);
    } else {
      navigate(`/profile/${username}`);
    }
  };

  return (
    <div
      className="sr-user"
      style={{ animationDelay: `${index * 0.05}s` }}
      onClick={handleClick}
    >
      <div className="sr-user__avatar">
        {avatar
          ? <img src={avatar} alt={username} />
          : <span>{(username || '?').charAt(0).toUpperCase()}</span>
        }
      </div>
      <div className="sr-user__info">
        <p className="sr-user__name">{name}</p>
        <p className="sr-user__handle">@{username}</p>
        {category && <p className="sr-user__category">{category}</p>}
        {medium   && <p className="sr-user__bio">{medium}</p>}
        {bio && !medium && <p className="sr-user__bio">{bio}</p>}
        {isCollector && (
          <span className="sr-user__collector-badge">Verified Collector</span>
        )}
      </div>
      <div className="sr-user__arrow">→</div>
    </div>
  );
}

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

export default function Search() {
  const [query,    setQuery]    = useState('');
  const [tab,      setTab]      = useState('All');
  const [results,  setResults]  = useState({ artworks: [], users: [], galleries: [] });
  const [loading,  setLoading]  = useState(false);
  const [searched, setSearched] = useState(false);
  const debounceRef = useRef(null);

  const runSearch = useCallback(async (q) => {
    if (!q.trim()) return;
    setLoading(true);
    setSearched(true);

    try {
      const term = q.toLowerCase();

      // Run dedicated search endpoint + full lists in parallel
      // Then merge & deduplicate so nothing is missed
      const [searchData, artworksData, artistsData, galleriesData] = await Promise.all([
        api.search(q).catch(() => null),
        api.getArtworks().catch(() => []),
        api.getArtists().catch(() => []),
        api.getArtGalleries().catch(() => []),
      ]);

      // ── Artworks (same shape as Home.jsx uses) ────────────────────────────
      const searchArtworks = normalize(searchData?.artworks ?? searchData?.works ?? []);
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
      [...searchArtworks, ...filteredArtworks].forEach(a => { if (a?.id) artworkMap.set(a.id, a); });
      const artworks = [...artworkMap.values()];

      // ── Artists ───────────────────────────────────────────────────────────
      const searchUsers = normalize(searchData?.users ?? searchData?.artists ?? []);
      const filteredUsers = normalize(artistsData).filter(u => {
        const username = u.user?.username || u.username || '';
        const fullname = `${u.user?.first_name || ''} ${u.user?.last_name || ''}`.toLowerCase();
        return (
          username.toLowerCase().includes(term) ||
          fullname.includes(term) ||
          u.bio?.toLowerCase().includes(term) ||
          u.category?.toLowerCase().includes(term) ||
          u.medium?.toLowerCase().includes(term)
        );
      });
      const userMap = new Map();
      [...searchUsers, ...filteredUsers].forEach(u => { if (u?.id) userMap.set(u.id, u); });
      const users = [...userMap.values()];

      // ── Galleries ─────────────────────────────────────────────────────────
      const searchGalleries = normalize(searchData?.galleries ?? []);
      const filteredGalleries = normalize(galleriesData).filter(g =>
        g.title?.toLowerCase().includes(term) ||
        g.name?.toLowerCase().includes(term) ||
        g.description?.toLowerCase().includes(term)
      );
      const galleryMap = new Map();
      [...searchGalleries, ...filteredGalleries].forEach(g => { if (g?.id) galleryMap.set(g.id, g); });
      const galleries = [...galleryMap.values()];

      setResults({ artworks, users, galleries });
    } catch (err) {
      console.error('Search error:', err);
      setResults({ artworks: [], users: [], galleries: [] });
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
      setResults({ artworks: [], users: [], galleries: [] });
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter') {
      clearTimeout(debounceRef.current);
      runSearch(query);
    }
  };

  useEffect(() => () => clearTimeout(debounceRef.current), []);

  const totalCount = results.artworks.length + results.users.length + results.galleries.length;

  const showArtworks  = tab === 'All' || tab === 'Works';
  const showUsers     = tab === 'All' || tab === 'Artists';
  const showGalleries = tab === 'All' || tab === 'Galleries';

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
                setResults({ artworks: [], users: [], galleries: [] });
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
            {TABS.map(t => (
              <button
                key={t}
                className={`search-page__tab ${tab === t ? 'search-page__tab--active' : ''}`}
                onClick={() => setTab(t)}
              >
                {t}
                {t === 'Artworks'     && results.artworks.length  > 0 && <span className="search-page__tab-count">{results.artworks.length}</span>}
                {t === 'Artists'   && results.users.length     > 0 && <span className="search-page__tab-count">{results.users.length}</span>}
                {t === 'Galleries' && results.galleries.length > 0 && <span className="search-page__tab-count">{results.galleries.length}</span>}
                {t === 'All'       && totalCount               > 0 && <span className="search-page__tab-count">{totalCount}</span>}
              </button>
            ))}
          </div>

          {totalCount === 0 && (
            <div className="search-page__empty">
              <p className="search-page__empty-title">No results for "{query}"</p>
              <p className="search-page__empty-hint">Try a different search term</p>
            </div>
          )}

          <div className="search-page__results">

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

            {/* Works — passes artwork object directly, same as Home.jsx does */}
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

            {showGalleries && results.galleries.length > 0 && (
              <section className="search-page__section">
                {tab === 'All' && <h2 className="search-page__section-title">Galleries</h2>}
                <div className="search-page__galleries">
                  {results.galleries.map((g, i) => (
                    <GalleryCard key={g.id || i} gallery={g} index={i} />
                  ))}
                </div>
              </section>
            )}

          </div>
        </>
      )}

    </div>
  );
}