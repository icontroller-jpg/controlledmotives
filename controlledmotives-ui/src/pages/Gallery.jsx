import { useState, useEffect, useRef, useCallback } from 'react';
import ArtworkCard from '../components/ArtworkCard';
import {
  SchemaMarkup,
  buildItemListSchema,
  buildBreadcrumbSchema
} from "../components/SEO/StructuredData";
import { getCached, setCached } from '../lib/offlineCache';
import { api } from '../api';
import { snapshotUrl } from '../lib/backupFetch';
import {
  isSignedIn, trackView, trackSearch, trackCategory, flush as flushEvents,
} from '../lib/galleryEvents';
import {
  loadPrefs, hasSignals, topCategoryKeys, rankItems,
  recordSignal, recordCategory, recordSearch, resetPreferences,
} from '../lib/preferences'; // on-device profile — used for logged-out visitors only
import './Gallery.css';

const FOR_YOU    = 'For you';
const CATEGORIES = [FOR_YOU, 'All', 'Paintings', 'Photography', 'Abstract', 'Digital', 'Drawing', 'Fashion', 'Sculpture'];
const PAGE_SIZE  = 24;
const PROXY      = 'https://api.controlledmotives.com';
// Crawlers only see whatever's rendered on the loaded page(s) before any
// infinite-scroll interaction — cap the ItemList so the JSON-LD payload
// doesn't grow unbounded as the user scrolls and `items` accumulates.
const ITEMLIST_CAP = 100;

// Only the true default view (page 1, no category/search filter) gets
// cached. "For you" is that same raw page re-ranked on this device, so it
// shares the cache — the ranking is applied after reading it.
const GALLERY_CACHE_KEY = 'gallery:default';

// Visually hidden but still read by crawlers and screen readers.
// Remove this style prop from the <h1> if you'd rather show it.
const VISUALLY_HIDDEN = {
  position: 'absolute',
  width: '1px',
  height: '1px',
  padding: 0,
  margin: '-1px',
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
};

const CATEGORY_MAP = {
  [FOR_YOU]:   'All',        // personalised view is built on top of the full catalogue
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

// Which API categories does this profile lean toward? Preference keys come
// from artwork data ("paintings", "oil painting"…), so match them against
// the categories the API actually understands.
function preferredApiCategories(prefs, n = 3) {
  const apiCats = Object.values(CATEGORY_MAP).filter(c => c !== 'All');
  const out = [];
  for (const key of topCategoryKeys(prefs, 6)) {
    const hit = apiCats.find(c => key.includes(c) || c.includes(key));
    if (hit && !out.includes(hit)) out.push(hit);
    if (out.length >= n) break;
  }
  return out;
}

function dedupe(list) {
  const seen = new Set();
  return list.filter(a => (seen.has(a.id) ? false : (seen.add(a.id), true)));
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

// Signed-in "For you": the server ranks the whole catalogue from this
// account's saves and activity (see CatalogueForYouView). Returns null on
// any failure so the caller can fall back to the on-device ranking.
async function fetchForYouFromServer(q, page) {
  try {
    return await api.getCatalogueForYou({ page, per_page: PAGE_SIZE, category: 'All', q });
  } catch {
    return null;
  }
}

// Permanent CDN copy of the default catalogue page (refreshed by the
// snapshot-api workflow). Works even while the backend is cold-starting.
async function fetchSnapshot() {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), 8000);
  try {
    const res = await fetch(snapshotUrl('catalogue-default'), { signal: ctrl.signal });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  } finally {
    clearTimeout(t);
  }
}

const validPage = d => !!d && Array.isArray(d.items) && d.items.length > 0;

async function fetchIngestStatus() {
  try {
    const res = await fetch(`${PROXY}/api/ingest/status/`);
    return await res.json();
  } catch { return null; }
}

export default function Gallery() {
  // Land on "For you" once there's enough activity to personalise,
  // otherwise on the plain collection.
  // Signed-in users always start on "For you" — brand-new accounts simply
  // get the popularity-ranked version until they've done something.
  const initialCategory = useRef(isSignedIn() || hasSignals() ? FOR_YOU : 'All');

  const [items, setItems]                   = useState([]);
  const [page, setPage]                     = useState(1);
  const [totalPages, setTotalPages]         = useState(1);
  const [totalCount, setTotalCount]         = useState(0);
  const [loading, setLoading]               = useState(false);
  const [initialLoad, setInitialLoad]       = useState(true);
  const [activeCategory, setActiveCategory] = useState(initialCategory.current);
  const [search, setSearch]                 = useState('');
  const [showUpload, setShowUpload]         = useState(false);
  const [userUploads, setUserUploads]       = useState([]);
  const [ingestStatus, setIngestStatus]     = useState(null);
  const [catalogueReady, setCatalogueReady] = useState(false);
  const [stale, setStale]                   = useState(false); // showing a cached, not confirmed-live, snapshot
  const [serverPersonalised, setServerPersonalised] = useState(false); // server says this feed reflects real activity

  const loaderRef     = useRef(null);
  const searchTimeout = useRef(null);
  const currentQuery  = useRef({ category: initialCategory.current, search: '' });
  const pollingRef    = useRef(null);
  const isFirstRender = useRef(true);
  const liveLanded    = useRef(false); // a confirmed-live page has been applied: backups must not overwrite it

  const fetchPage = useCallback(async (pg, category, q, reset = false) => {
    const forYou = category === FOR_YOU;
    // "For you" reads the full catalogue and re-ranks it.
    const baseCategory = forYou ? 'All' : category;
    // Only the unfiltered first page is eligible for the cache.
    const isDefaultFirstPage = reset && pg === 1 && baseCategory === 'All' && q === '';

    setLoading(true);
    try {
      // ── Signed-in "For you": ranked on the server ──────────────────────
      if (forYou && isSignedIn()) {
        const server = await fetchForYouFromServer(q, pg);
        if (server && Array.isArray(server.items)) {
          setTotalCount(server.total);
          setTotalPages(server.total_pages);
          setCatalogueReady(server.total > 0);
          liveLanded.current = true;
          setServerPersonalised(!!server.personalised);
          setStale(false);
          setItems(prev => {
            if (reset) return server.items;
            const have = new Set(prev.map(a => a.id));
            return [...prev, ...server.items.filter(a => !have.has(a.id))];
          });
          return;
        }
        // Server unreachable / session stale → fall through to the
        // on-device path below so the page still shows something.
      }

      const prefs = forYou ? loadPrefs() : null;

      // First page of "For you": also pull a page from each category the
      // user leans toward, so their taste is represented up front instead
      // of only re-ordering whatever 24 items the default page returned.
      const extraCats = (forYou && reset && pg === 1 && !q)
        ? preferredApiCategories(prefs, 3)
        : [];

      const [data, ...extras] = await Promise.all([
        fetchCataloguePage(baseCategory, q, pg),
        ...extraCats.map(c => fetchCataloguePage(c, '', 1)),
      ]);

      if (!data) {
        // Network/backend unreachable. For the default view, fall back to
        // the last cached snapshot instead of an empty grid.
        if (isDefaultFirstPage) {
          const cached = await getCached(GALLERY_CACHE_KEY);
          if (cached) {
            setTotalCount(cached.total);
            setTotalPages(cached.total_pages);
            setCatalogueReady(cached.total > 0);
            setItems(forYou ? rankItems(cached.items, prefs) : cached.items);
            setStale(true);
          }
        }
        return;
      }

      liveLanded.current = true;
      setTotalCount(data.total);
      setTotalPages(data.total_pages);
      setCatalogueReady(data.total > 0);

      let incoming = data.items;
      if (forYou) {
        const merged = dedupe([...extras.flatMap(e => e?.items ?? []), ...data.items]);
        incoming = rankItems(merged, prefs);
      }

      setItems(prev => {
        if (reset) return incoming;
        const have = new Set(prev.map(a => a.id));
        return [...prev, ...incoming.filter(a => !have.has(a.id))];
      });

      if (isDefaultFirstPage) {
        setStale(false);
        setCached(GALLERY_CACHE_KEY, data); // raw page, so every view can use it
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
      // Never show an empty page: paint the local copy, then the CDN snapshot,
      // while the live request (which may take minutes on a cold backend) runs.
      // Backups are ignored once live data has landed or the user has already
      // switched filter/search.
      const paintBackup = (d) => {
        if (liveLanded.current) return;
        if (currentQuery.current.category !== initialCategory.current || currentQuery.current.search) return;
        setTotalCount(d.total);
        setTotalPages(d.total_pages);
        setCatalogueReady(d.total > 0);
        setItems(
          initialCategory.current === FOR_YOU ? rankItems(d.items) : d.items
        );
        setStale(true);
        setInitialLoad(false);
      };

      getCached(GALLERY_CACHE_KEY).then(c => { if (validPage(c)) paintBackup(c); }).catch(() => {});
      fetchSnapshot().then(d => {
        if (!validPage(d)) return;
        paintBackup(d);
        if (!liveLanded.current) setCached(GALLERY_CACHE_KEY, d);
      });

      // Ingest status runs in the background so it can't delay the first paint.
      fetchIngestStatus().then(status => {
        if (status?.running) {
          setIngestStatus(status);
          startPolling();
        }
      });

      await fetchPage(1, initialCategory.current, '', true);
    })();
    return () => clearInterval(pollingRef.current);
  }, []); // eslint-disable-line

  useEffect(() => {
    if (isFirstRender.current) { isFirstRender.current = false; return; }
    currentQuery.current = { category: activeCategory, search };
    // Tapping a category is itself a (small) taste signal.
    if (activeCategory !== FOR_YOU) {
      if (isSignedIn()) trackCategory(toApiCategory(activeCategory));
      else recordCategory(toApiCategory(activeCategory));
    }
    setPage(1); setItems([]); setInitialLoad(true);
    fetchPage(1, activeCategory, search, true);
  }, [activeCategory]); // eslint-disable-line

  useEffect(() => {
    clearTimeout(searchTimeout.current);
    searchTimeout.current = setTimeout(() => {
      currentQuery.current = { category: activeCategory, search };
      if (isSignedIn()) trackSearch(search);
      else if (search.trim().length >= 3) recordSearch(search);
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

  // If the connection/backend comes back mid-session, re-fetch whatever
  // the user is currently viewing (from page 1).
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

  // Send any queued activity when the user leaves the gallery.
  useEffect(() => () => { flushEvents(); }, []);

  const handleBulkUpload = newItems => {
    setUserUploads(prev => [...newItems, ...prev]);
    setShowUpload(false);
  };

  // Clear the taste profile and fall back to the plain collection.
  const handleResetPersonalisation = async () => {
    resetPreferences();
    if (isSignedIn()) {
      try { await api.resetCatalogueActivity(); } catch { /* best effort */ }
    }
    setServerPersonalised(false);
    if (activeCategory === FOR_YOU) {
      // Reload the feed (the server reshuffles it after a reset).
      setPage(1); setItems([]); setInitialLoad(true);
      fetchPage(1, FOR_YOU, search, true);
    }
  };

  const isPersonalised = isSignedIn() ? serverPersonalised : hasSignals();

  const allItems = [...userUploads, ...items];

  // Page <h1>: keyword-rich, well under Bing's ~150 character limit.
  const isDefaultView = activeCategory === 'All' || activeCategory === FOR_YOU;
  const pageHeading = isDefaultView
    ? 'Art Collection: Paintings, Photography, Sculpture & Digital Art'
    : `${activeCategory} — Art Collection`;

  const itemListSchema = buildItemListSchema({
    listName: isDefaultView ? 'Art Collection' : activeCategory,
    items: allItems.slice(0, ITEMLIST_CAP).map(aw => ({
      name: aw.title || 'Untitled',
      url: `https://controlledmotives.com/artwork/${aw.id}`,
      imageUrl: aw.image_url || undefined,
    }))
  });

  const breadcrumbSchema = buildBreadcrumbSchema(
    isDefaultView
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

      {/* Subtle banner while what's on screen is a cached copy, not a confirmed-live one. */}
      {stale && (
        <p style={{ padding: '0.5rem 1rem', margin: 0, textAlign: 'center', color: '#888', fontSize: '0.85rem' }}>
          Showing saved collection — reconnecting…
        </p>
      )}

      <div className="gallery__header">
        <div className="gallery__header-inner">
          <h1 style={VISUALLY_HIDDEN}>{pageHeading}</h1>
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

        {/* Explains the "For you" ordering and lets people turn it off. */}
        {activeCategory === FOR_YOU && !initialLoad && (
          <p style={{ margin: '0 0 12px', fontSize: '0.85rem', color: '#767672' }}>
            {isPersonalised
              ? 'Picked for you from what you save, search and view.'
              : 'Save and open works you like, and this page will start to match your taste.'}
            {isPersonalised && (
              <>
                {' '}
                <button
                  onClick={handleResetPersonalisation}
                  style={{ background: 'none', border: 'none', padding: 0, color: '#3a7fff', cursor: 'pointer', font: 'inherit' }}
                >
                  Reset
                </button>
              </>
            )}
          </p>
        )}

        {!initialLoad && (
          <div className="gallery__meta">

          </div>
        )}

        {allItems.length > 0 ? (
          <>
            <div className="gallery__grid">
              {allItems.map((aw, i) => (
                // display: contents keeps the grid layout unchanged while
                // letting us notice an artwork being opened (click bubbles
                // through the wrapper even though it has no box).
                <div
                  key={aw.id}
                  style={{ display: 'contents' }}
                  onClickCapture={() => (isSignedIn() ? trackView(aw.id) : recordSignal('view', aw))}
                >
                  <ArtworkCard
                    artwork={aw}
                    index={i}
                    siblings={allItems}
                    reason={aw.why || undefined}
                  />
                </div>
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