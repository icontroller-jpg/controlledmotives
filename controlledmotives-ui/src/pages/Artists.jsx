import { useState, useEffect } from 'react';
import { api } from '../api';
import ArtistCard from '../components/ArtistCard';
import { SchemaMarkup, buildItemListSchema, buildBreadcrumbSchema } from '../components/SEO/StructuredData';
import './Artists.css';

// A crawler only ever sees the schema emitted on first load, before any
// client-side search/filter interaction — so the ItemList below is built
// from the full unfiltered `artists` list, not `filtered`, and capped to
// keep the JSON-LD payload reasonable on large rosters.
const ITEMLIST_CAP = 100;

export default function Artists() {
  const [artists, setArtists] = useState([]);
  const [filtered, setFiltered] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');

  useEffect(() => {
    api.getArtists()
      .then(data => {
        const items = Array.isArray(data) ? data : (data.results || []);
        setArtists(items);
        setFiltered(items);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let result = [...artists];
    if (filter === 'trending') result = result.filter(a => a.is_trending);
    if (filter === 'major') result = result.filter(a => a.is_major);
    if (search.trim()) {
      const q = search.toLowerCase();
      result = result.filter(a =>
        (a.user?.username || '').toLowerCase().includes(q) ||
        (a.bio || '').toLowerCase().includes(q) ||
        (a.category || '').toLowerCase().includes(q)
      );
    }
    setFiltered(result);
  }, [artists, search, filter]);

  // NOTE: `imageUrl` here assumes a.profile_picture (or a.user.profile_picture)
  // — ArtistCard.jsx wasn't in what I've seen, so confirm this matches the
  // field it actually renders. If it's under a different key, swap it here.
  const itemListSchema = buildItemListSchema({
    listName: "Artists",
    items: artists.slice(0, ITEMLIST_CAP).map(a => ({
      name: a.user?.username || a.username || 'Artist',
      url: `https://controlledmotives.com/profile/${a.user?.username || a.username}`,
      imageUrl: a.profile_picture || a.user?.profile_picture || undefined,
    })).filter(item => item.url.endsWith('/undefined') === false)
  });

  const breadcrumbSchema = buildBreadcrumbSchema([
    { name: "Home", url: "https://controlledmotives.com/" },
    { name: "Artists", url: "https://controlledmotives.com/artists" }
  ]);

  return (
    <div className="artists page-enter">
      {!loading && artists.length > 0 && (
        <>
          <SchemaMarkup data={itemListSchema} />
          <SchemaMarkup data={breadcrumbSchema} />
        </>
      )}

      <div className="artists__header">
        <div className="artists__header-inner">
          <p className="artists__eyebrow">Discover</p>
          <h1 className="artists__title">Artists</h1>
          <p className="artists__subtitle">Independent creators from around the world.</p>
        </div>
      </div>

      <div className="artists__body">
        <div className="artists__controls">
          <div className="artists__filters">
            {[['all', 'All Artists'], ['trending', 'Trending'], ['major', 'Featured']].map(([val, label]) => (
              <button
                key={val}
                className={`artists__filter ${filter === val ? 'artists__filter--active' : ''}`}
                onClick={() => setFilter(val)}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="artists__search-wrap">
            <input
              type="text"
              className="artists__search"
              placeholder="Search artists…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
            <svg className="artists__search-icon" viewBox="0 0 20 20" fill="none">
              <circle cx="9" cy="9" r="6" stroke="currentColor" strokeWidth="1.5"/>
              <path d="m14 14 3 3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
            </svg>
          </div>
        </div>

        {!loading && (
          <p className="artists__count">{filtered.length} {filtered.length === 1 ? 'artist' : 'artists'}</p>
        )}

        {loading ? (
          <div className="artists__grid">
            {[...Array(12)].map((_, i) => (
              <div key={i} className="artists__skeleton-item" style={{ animationDelay: `${i * 0.05}s` }}>
                <div className="skeleton skeleton--square" />
                <div className="skeleton skeleton--line" />
                <div className="skeleton skeleton--line skeleton--line-short" />
              </div>
            ))}
          </div>
        ) : filtered.length > 0 ? (
          <div className="artists__grid">
            {filtered.map((ar, i) => <ArtistCard key={ar.id} artist={ar} index={i} />)}
          </div>
        ) : (
          <div className="artists__empty">
            <p>No artists found. <button onClick={() => { setSearch(''); setFilter('all'); }}>Reset filters</button></p>
          </div>
        )}
      </div>
    </div>
  );
}