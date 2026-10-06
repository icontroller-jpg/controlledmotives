import { useState, useEffect, useRef, useCallback } from 'react';
import ArtworkCard from '../components/ArtworkCard';
import {
  SchemaMarkup,
  buildItemListSchema,
  buildBreadcrumbSchema
} from "../components/SEO/StructuredData";
import { getCached, setCached } from '../lib/offlineCache'; // CHANGED — offline-first cache
import './Gallery.css';

const CATEGORIES = ['All', 'Paintings', 'Photography', 'Abstract', 'Digital', 'Drawing', 'Fashion', 'Sculpture'];
const PAGE_SIZE  = 24;
const PROXY      = 'https://api.controlledmotives.com';
// Crawlers only see whatever's rendered on the loaded page(s) before any
// infinite-scroll interaction — cap the ItemList so the JSON-LD payload
// doesn't grow unbounded as the user scrolls and `items` accumulates.
const ITEMLIST_CAP = 100;

// CHANGED — only the true default view (page 1, no category/search filter)
// gets cached. That's the one every visitor hits on first paint, and the
// one "come back online" should restore; caching every filter/category/
// page combination isn't worth the complexity for what this is solving.
const GALLERY_CACHE_KEY = 'gallery:default';

const CATEGORY_MAP = {
  Paintings:   'painting',
  Photography: 'photograph',
  Abstract:    'abstract',
  Digital:     'digital',
  Drawing:     'drawing',
  Fashion:     'fashion',
  Sculpture:   'sculpture',
};

function toApiCategory(cat) {
  return CATEGORY_MAP[cat] ?? cat;
}

async function fetchCataloguePage(category, q, page) {
  const apiCategory = toApiCategory(category);
  const params = new URLSearchParams({ page, per_page: PAGE_SIZE, category: apiCategory, q });
  try {
    const res  = await fetch(`${PROXY}/api/catalogue/?${params}`);
    const data = await res.json();
    return data;
  } catch {
    return null;
  }
}

async function fetchIngestStatus() {
  try {
    const res = await fetch(`${PROXY}/api/ingest/status/`);
    return await res.json();
  } catch { return null; }
}

export default function Gallery() {
  const [items, setItems]                   = useState([]);
  const [page, setPage]                     = useState(1);
  const [totalPages, setTotalPages]         = useState(1);
  const [totalCount, setTotalCount]         = useState(0);
  const [loading, setLoading]               = useState(false);
  const [initialLoad, setInitialLoad]       = useState(true);
  const [activeCategory, setActiveCategory] = useState('All');
  const [search, setSearch]                 = useState('');
  const [showUpload, setShowUpload]         = useState(false);
  const [userUploads, setUserUploads]       = useState([]);
  const [ingestStatus, setIngestStatus]     = useState(null);
  const [catalogueReady, setCatalogueReady] = useState(false);
  const [stale, setStale]                   = useState(false); // CHANGED — showing a cached, not confirmed-live, snapshot

  const loaderRef     = useRef(null);
  const searchTimeout = useRef(null);
  const currentQuery  = useRef({ category: 'All', search: '' });
  const pollingRef    = useRef(null);
  const isFirstRender = useRef(true);

  const fetchPage = useCallback(async (pg, category, q, reset = false) => {
    // CHANGED — only the unfiltered first page is eligible for the cache.
    const isDefaultFirstPage = reset && pg === 1 && category === 'All' && q === '';
    setLoading(true);
    try {
      const data = await fetchCataloguePage(category, q, pg);
      if (!data) {
        // CHANGED — network/backend unreachable. For the default view,
        // fall back to the last cached snapshot instead of an empty grid;
        // for any other view there's nothing sensible to fall back to.
        if (isDefaultFirstPage) {
          const cached = await getCached(GALLERY_CACHE_KEY);
          if (cached) {
            setTotalCount(cached.total);
            setTotalPages(cached.total_pages);
            setCatalogueReady(cached.total > 0);
            setItems(cached.items);
            setStale(true);
          }
        }
        return;
      }
      setTotalCount(data.total);
      setTotalPages(data.total_pages);
      setCatalogueReady(data.total > 0);
      setItems(prev => reset ? data.items : [...prev, ...data.items]);
      if (isDefaultFirstPage) {
        setStale(false); // CHANGED — confirmed live
        setCached(GALLERY_CACHE_KEY, data); // CHANGED — refresh the cache for next time
      }
    } finally {
      setLoading(false);
      setInitialLoad(false);
    }
  }, []);

  const startPolling = useCallback(() => {
    if (pollingRef.current) return;
    pollingRef.current = setInterval(async () => {
      const status = await fetchIngestStatus();
      if (!status) return;
      setIngestStatus(status);
      if (!status.running) {
        clearInterval(pollingRef.current);
        pollingRef.current = null;
        setPage(1);
        setItems([]);
        setInitialLoad(true);
        fetchPage(1, currentQuery.current.category, currentQuery.current.search, true);
      }
    }, 2500);
  }, [fetchPage]);

  useEffect(() => {
    (async () => {
      // CHANGED — offline-first: paint the last-cached default view
      // immediately (even with zero network), then reconcile below.
      const cached = await getCached(GALLERY_CACHE_KEY);
      if (cached) {
        setTotalCount(cached.total);
        setTotalPages(cached.total_pages);
        setCatalogueReady(cached.total > 0);
        setItems(cached.items);
        setStale(true);
        setInitialLoad(false);
      }

      const status = await fetchIngestStatus();
      if (status?.running) {
        setIngestStatus(status);
        startPolling();
      }
      await fetchPage(1, 'All', '', true);
    })();
    return () => clearInterval(pollingRef.current);
  }, []); // eslint-disable-line

  useEffect(() => {
    if (isFirstRender.current) { isFirstRender.current = false; return; }
    currentQuery.current = { category: activeCategory, search };
    setPage(1); setItems([]); setInitialLoad(true);
    fetchPage(1, activeCategory, search, true);
  }, [activeCategory]); // eslint-disable-line

  useEffect(() => {
    clearTimeout(searchTimeout.current);
    searchTimeout.current = setTimeout(() => {
      currentQuery.current = { category: activeCategory, search };
      setPage(1); setItems([]); setInitialLoad(true);
      fetchPage(1, activeCategory, search, true);
    }, 420);
    return () => clearTimeout(searchTimeout.current);
  }, [search]); // eslint-disable-line

  useEffect(() => {
    const el = loaderRef.current;
    if (!el) return;
    const observer = new IntersectionObserver(
      entries => {
        if (entries[0].isIntersecting && !loading && page < totalPages) {
          const next = page + 1;
          setPage(next);
          fetchPage(next, currentQuery.current.category, currentQuery.current.search, false);
        }
      },
      { rootMargin: '400px' }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [loading, page, totalPages, fetchPage]);

  // CHANGED — if the connection/backend comes back mid-session, re-fetch
  // whatever the user is currently viewing (from page 1) rather than
  // waiting for them to refresh or change a filter.
  useEffect(() => {
    const onOnline = () => {
      setPage(1);
      setItems([]);
      setInitialLoad(true);
      fetchPage(1, currentQuery.current.category, currentQuery.current.search, true);
    };
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, [fetchPage]);

  const handleBulkUpload = newItems => {
    setUserUploads(prev => [...newItems, ...prev]);
    setShowUpload(false);
  };

  const allItems = [...userUploads, ...items];

  const itemListSchema = buildItemListSchema({
    listName: activeCategory === 'All' ? 'Art Collection' : activeCategory,
    items: allItems.slice(0, ITEMLIST_CAP).map(aw => ({
      name: aw.title || 'Untitled',
      url: `https://controlledmotives.com/artwork/${aw.id}`,
      imageUrl: aw.image_url || undefined,
    }))
  });

  const breadcrumbSchema = buildBreadcrumbSchema(
    activeCategory === 'All'
      ? [
          { name: "Home", url: "https://controlledmotives.com/" },
          { name: "Art", url: "https://controlledmotives.com/gallery" },
        ]
      : [
          { name: "Home", url: "https://controlledmotives.com/" },
          { name: "Art", url: "https://controlledmotives.com/gallery" },
          { name: activeCategory, url: `https://controlledmotives.com/gallery?category=${toApiCategory(activeCategory)}` },
        ]
  );

  return (
    <div className="gallery page-enter">

      {!initialLoad && allItems.length > 0 && (
        <>
          <SchemaMarkup data={itemListSchema} />
          <SchemaMarkup data={breadcrumbSchema} />
        </>
      )}

      {ingestStatus?.running && (
        <div className="gallery__ingest-banner">
          <div className="gallery__ingest-bar" style={{ width: `${ingestStatus.pct ?? 0}%` }} />
          <span className="gallery__ingest-label">
            Updating collection —&nbsp;
            <strong>{ingestStatus.done ?? 0}</strong> / {ingestStatus.total ?? 700} works
            &nbsp;({ingestStatus.pct ?? 0}%)
          </span>
        </div>
      )}

      {/* CHANGED — subtle banner while what's on screen is a cached copy, not a confirmed-live one. */}
      {stale && (
        <p style={{ padding: '0.5rem 1rem', margin: 0, textAlign: 'center', color: '#888', fontSize: '0.85rem' }}>
          Showing saved collection — reconnecting…
        </p>
      )}

      <div className="gallery__header">
        <div className="gallery__header-inner">

        </div>

      </div>

      <div className="gallery__body">
        <div className="gallery__filters">
          <div className="gallery__cats">
            {CATEGORIES.map(cat => (
              <button
                key={cat}
                className={`gallery__cat ${activeCategory === cat ? 'gallery__cat--active' : ''}`}
                onClick={() => setActiveCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>
          <div className="gallery__controls">
            <div className="gallery__search-wrap">
              <input
                type="text"
                className="gallery__search"
                placeholder="Search collection…"
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
              <svg className="gallery__search-icon" viewBox="0 0 20 20" fill="none">
                <circle cx="9" cy="9" r="6" stroke="currentColor" strokeWidth="1.5"/>
                <path d="m14 14 3 3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
              </svg>
            </div>
          </div>
        </div>

        {!initialLoad && (
          <div className="gallery__meta">

          </div>
        )}

        {allItems.length > 0 ? (
          <>
            <div className="gallery__grid">
              {allItems.map((aw, i) => (
                <ArtworkCard
                  key={aw.id}
                  artwork={aw}
                  index={i}
                  siblings={allItems}
                />
              ))}
            </div>
            <div ref={loaderRef} className="gallery__loader-trigger" />
            {loading && (
              <p className="gallery__end">Loading more…</p>
            )}
            {page >= totalPages && !loading && (
              <p className="gallery__end">You've seen it all · {allItems.length.toLocaleString()} works</p>
            )}
          </>
        ) : initialLoad ? (
          <p className="gallery__end">Loading…</p>
        ) : (
          <div className="gallery__empty">
            <p className="gallery__empty-title">No works found</p>
            <p className="gallery__empty-sub">
              {catalogueReady
                ? 'Try adjusting your search or filters.'
                : 'The collection is being prepared. Check back shortly.'}
            </p>
            <button
              className="gallery__empty-reset"
              onClick={() => { setSearch(''); setActiveCategory('All'); }}
            >
              Reset filters
            </button>
          </div>
        )}
      </div>

      {showUpload && (
        <BulkUploadModal
          onClose={() => setShowUpload(false)}
          onUpload={handleBulkUpload}
        />
      )}
    </div>
  );
}