import { useState, useEffect, useRef } from 'react';
import { useNavigate, useParams, Link } from 'react-router-dom';
import { api } from '../api';
import { proxyImage } from '../components/ArtworkCard';
// NOTE: path assumes StructuredData.jsx sits at src/StructuredData.jsx,
// a sibling of pages/ and components/ — adjust the path if it lives
// somewhere else in the real tree.
import {
  SchemaMarkup,
  buildCatalogueArtworkSchema,
  buildBreadcrumbSchema
} from "../components/SEO/StructuredData";

import './ArtworkDetail.css';

const RATIOS = [0.75, 1.0, 1.33, 0.85, 1.15, 0.65, 1.25, 0.9, 1.05, 0.7];
const PROXY = import.meta.env.REACT_APP_API_URL || 'https://api.controlledmotives.com';

function RecCard({ artwork, siblings, index }) {
  const [imgLoaded, setImgLoaded] = useState(false);
  const [imgError,  setImgError]  = useState(false);

  const ratio      = RATIOS[index % RATIOS.length];
  const paddingTop = `${(ratio * 100).toFixed(1)}%`;

  return (
    <Link
      to={`/artwork/${artwork.id}`}
      state={{ artwork, siblings }}
      className="rec-card"
    >
      <div className="rec-card__img-wrap" style={{ paddingTop }}>
        {!imgLoaded && !imgError && <div className="rec-card__skeleton" />}
        {imgError && <div className="rec-card__skeleton rec-card__skeleton--error" />}
        {!imgError && (
          <img
            className={`rec-card__img ${imgLoaded ? 'rec-card__img--loaded' : ''}`}
            src={proxyImage(artwork.image_url)}
            alt={artwork.title}
            loading="lazy"
            onLoad={() => setImgLoaded(true)}
            onError={() => setImgError(true)}
          />
        )}
        {artwork.price && (
          <span className="rec-card__price">${parseFloat(artwork.price).toLocaleString()}</span>
        )}
      </div>
      <div className="rec-card__info">
        <p className="rec-card__title">{artwork.title}</p>
        <p className="rec-card__artist">{artwork.artist}</p>
      </div>
    </Link>
  );
}

export default function ArtworkDetail() {
  const navigate = useNavigate();
  const { id }   = useParams();

  const [artwork,   setArtwork]  = useState(null);
  const [siblings,  setSiblings] = useState([]);
  const [loading,   setLoading]  = useState(true);
  const [notFound,  setNotFound] = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);
  const [saved,     setSaved]     = useState(false);
  const [saving,    setSaving]    = useState(false);

  // Real aspect ratio of the current image, read from its natural
  // dimensions once it loads. Falls back to the CSS default (4/5)
  // until then, and resets on every artwork change so a tall portrait
  // never briefly inherits the previous wide landscape's box.
  const [imgRatio, setImgRatio] = useState(null);
  const imgWrapRef = useRef(null);

  useEffect(() => {
    const controller = new AbortController();

    setArtwork(null);
    setSiblings([]);
    setNotFound(false);
    setImgLoaded(false);
    setImgRatio(null);
    setSaved(false);
    setLoading(true);
    window.scrollTo({ top: 0, behavior: 'smooth' });

    // This fetch is what a crawler actually gets — it never depends on
    // React Router's location.state, so a direct hit on /artwork/:id
    // still renders real content and schema.
    fetch(`${PROXY}/api/catalogue/${id}/`, { signal: controller.signal })
      .then(r => {
        if (!r.ok) throw new Error('not found');
        return r.json();
      })
      .then(data => {
        setArtwork(data);
        setSiblings(data.recommendations || []);
        // If the catalogue payload tells us this is already saved for
        // the logged-in user, reflect that immediately instead of
        // always starting from an unsaved state.
        setSaved(Boolean(data.is_saved));
      })
      .catch(err => {
        if (err.name !== 'AbortError') setNotFound(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();

  }, [id]);

  const handleImgLoad = e => {
    const { naturalWidth, naturalHeight } = e.target;
    if (naturalWidth && naturalHeight) {
      const ratio = naturalWidth / naturalHeight;
      setImgRatio(ratio);
      if (imgWrapRef.current) {
        imgWrapRef.current.style.setProperty('--img-ratio', ratio);
      }
    }
    setImgLoaded(true);
  };

  const handleSave = async () => {
    if (saving) return;
    // Optimistic toggle — most saves succeed, and this is what makes
    // the button feel instant. Reverted in the catch below if the
    // request actually fails.
    const next = !saved;
    setSaved(next);
    setSaving(true);
    try {
      await api.toggleSavePost(id);
      // toggleSavePost hits the real backend Artwork model's save
      // endpoint. It's currently unauthenticated-safe here only in
      // the sense that api.post()'s default redirectOnExpiry=true
      // will send a logged-out user to /login — it does not silently
      // no-op, which is what we want for an explicit user action.
    } catch (err) {
      setSaved(!next); // revert on failure
      console.error('Failed to toggle save:', err);
    } finally {
      setSaving(false);
    }
  };

  // ── Loading ──
  if (loading) return (
    <div className="artwork-detail">
      <div className="artwork-detail__loading">
        <div className="artwork-detail__skeleton-img" />
        <div className="artwork-detail__skeleton-text">
          <div className="artwork-detail__skeleton-line" />
          <div className="artwork-detail__skeleton-line" />
          <div className="artwork-detail__skeleton-line" />
          <div className="artwork-detail__skeleton-line" />
        </div>
      </div>
    </div>
  );

  // ── Not found ──
  // IMPORTANT: this should also return a real 404 HTTP status from
  // wherever this app is served (e.g. a catch-all rewrite that still
  // serves index.html with a 404 status, or SSR). As pure client-side
  // React, this renders "Artwork not found" but the server still
  // returns 200 OK for the route, which search engines can treat as a
  // soft-404 — worth checking in Search Console's URL Inspection tool
  // once this is live.
  if (notFound || !artwork) return (
    <div className="artwork-detail artwork-detail--empty">
      <p>Artwork not found.</p>
      <Link to="/gallery" className="artwork-detail__back-link">← Back to Gallery</Link>
    </div>
  );

  const { title, artist, date, medium, category, image_url, price, source } = artwork;

  const sourceLabel =
    source === 'aic' ? 'Art Institute of Chicago'
    : source === 'met' ? 'The Metropolitan Museum of Art'
    : source === 'cma' ? 'Controlled Motives Culture'
    : 'Controlled Motives';

  const recs       = siblings.slice(0, 20);
  const sideRecs   = recs.slice(0, 6);
  const bottomRecs = recs.slice(6);

  const pageUrl = `https://controlledmotives.com/artwork/${id}`;
  const artworkSchema = buildCatalogueArtworkSchema(artwork, pageUrl);
  const breadcrumbSchema = buildBreadcrumbSchema([
    { name: "Home", url: "https://controlledmotives.com/" },
    { name: "Art", url: "https://controlledmotives.com/gallery" },
    { name: title || "Artwork", url: pageUrl }
  ]);

  return (
    <div className="artwork-detail">

      <SchemaMarkup data={artworkSchema} />
      <SchemaMarkup data={breadcrumbSchema} />

      <button className="artwork-detail__back" onClick={() => navigate(-1)} aria-label="Go back">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
             width="18" height="18" strokeLinecap="round" strokeLinejoin="round">
          <path d="M19 12H5M12 5l-7 7 7 7"/>
        </svg>
        Gallery
      </button>

      <div className="artwork-detail__top">

        <div className="artwork-detail__img-col">
          <div className="artwork-detail__img-wrap" ref={imgWrapRef}>
            {!imgLoaded && <div className="artwork-detail__img-skeleton" />}
            <img
              className={`artwork-detail__img ${imgLoaded ? 'artwork-detail__img--loaded' : ''}`}
              src={proxyImage(image_url)}
              alt={title}
              onLoad={handleImgLoad}
            />
          </div>
        </div>

        <div className="artwork-detail__info-col">
          <p className="artwork-detail__source">{sourceLabel}</p>
          <h1 className="artwork-detail__title">{title}</h1>
          <p className="artwork-detail__artist">{artist}</p>

          <div className="artwork-detail__meta">
            {date     && <div className="artwork-detail__meta-row"><span className="artwork-detail__meta-label">Date</span><span>{date}</span></div>}
            {medium   && <div className="artwork-detail__meta-row"><span className="artwork-detail__meta-label">Medium</span><span>{medium}</span></div>}
            {category && <div className="artwork-detail__meta-row"><span className="artwork-detail__meta-label">Category</span><span>{category}</span></div>}
          </div>

          {/* NOTE: this still renders a price/Purchase button for ANY
              source, including 'aic'/'met', because it reads `price`
              directly rather than checking `source`. Per the confirmed
              data bug, museum-sourced items shouldn't have a price at
              all — but until that's fixed upstream, this UI will show
              a "Purchase" button on a work Controlled Motives doesn't
              own the rights to sell. Worth gating this the same way
              buildCatalogueArtworkSchema now gates the Offer, e.g.
              `{price && source === 'cma' && (...)}`. */}
          {price && (
            <p className="artwork-detail__price">${parseFloat(price).toLocaleString()}</p>
          )}

          <div className="artwork-detail__actions">
            <button
              className={`artwork-detail__save ${saved ? 'artwork-detail__save--saved' : ''}`}
              onClick={handleSave}
              disabled={saving}
              aria-pressed={saved}
            >
              {saved ? '✓ Saved' : 'Save'}
            </button>
            {price && <button className="artwork-detail__buy">Purchase</button>}
          </div>

          {sideRecs.length > 0 && (
            <div className="artwork-detail__side-recs">
              <p className="artwork-detail__side-recs-title">More like this</p>
              <div className="artwork-detail__side-recs-grid">
                {sideRecs.map((rec, i) => (
                  <RecCard key={rec.id} artwork={rec} siblings={siblings} index={i} />
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {bottomRecs.length > 0 && (
        <div className="artwork-detail__bottom">
          <h2 className="artwork-detail__bottom-title">More to explore</h2>
          <div className="artwork-detail__bottom-grid">
            {bottomRecs.map((rec, i) => (
              <RecCard key={rec.id} artwork={rec} siblings={siblings} index={i} />
            ))}
          </div>
        </div>
      )}

    </div>
  );
}