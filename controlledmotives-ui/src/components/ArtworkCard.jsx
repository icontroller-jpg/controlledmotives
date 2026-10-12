import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useSavedIds, toggleSaved, seedSaved } from '../lib/savedStore';

const RATIOS = [0.75, 1.0, 1.33, 0.85, 1.15, 0.65, 1.25, 0.9, 1.05, 0.7];
const BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';

const SOURCE_LABEL = { aic: 'AIC', met: 'MET', cma: 'CMA', upload: 'Upload' };

export function proxyImage(url) {
  if (!url) return null;
  return `${BASE}/api/image-proxy/?url=${encodeURIComponent(url)}`;
}

// 0 = load directly, 1 = via our proxy, 2 = give up (placeholder)
const DIRECT = 0, PROXY = 1, FAILED = 2;

export default function ArtworkCard({ artwork, index, siblings = [] }) {
  const savedIds = useSavedIds();
  const [saveFailed, setSaveFailed] = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);

  const { id, title, artist, date, image_url, price, source } = artwork;
  const saved = savedIds.has(String(id));

  // list payloads may carry is_saved for the logged-in user
  useEffect(() => { seedSaved(id, artwork.is_saved); }, [id, artwork.is_saved]);

  const [attempt, setAttempt] = useState(image_url ? DIRECT : FAILED);

  // The same card instance can receive a different artwork (reorder, filter
  // change). Reset so a previous failure doesn't stick.
  useEffect(() => {
    setAttempt(image_url ? DIRECT : FAILED);
    setImgLoaded(false);
  }, [image_url]);

  const direct = image_url ? image_url.replace(/^http:\/\//i, 'https://') : null;
  const src =
    attempt === DIRECT ? direct :
    attempt === PROXY  ? proxyImage(image_url) :
    null;

  const ratio      = RATIOS[(index || 0) % RATIOS.length];
  const paddingTop = `${(ratio * 100).toFixed(1)}%`;
  const failed     = attempt === FAILED;

  return (
    <Link
      to={`/artwork/${id}`}
      state={{ artwork, siblings }}
      className="artwork-card"
    >
      <div className="artwork-card__img-wrap" style={{ paddingTop }}>
        {!imgLoaded && !failed && <div className="artwork-card__img-skeleton" />}

        {failed && (
          <div className="artwork-card__img-error">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" width="24" height="24">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <path d="M21 15l-5-5L5 21" />
            </svg>
          </div>
        )}

        {!failed && (
          <img
            key={src}   /* fresh <img> per attempt so the retry actually reloads */
            className={`artwork-card__img ${imgLoaded ? 'artwork-card__img--loaded' : ''}`}
            src={src}
            alt={title}
            loading="lazy"
            decoding="async"
            referrerPolicy="no-referrer"
            onLoad={() => setImgLoaded(true)}
            onError={() => setAttempt(a => a + 1)}
          />
        )}

        <div className="artwork-card__overlay" />

        {/* The "--saved" class is always applied so the button looks the same
            before and after it's selected; only the label changes. */}
        <button
          type="button"
          className="artwork-card__save-btn artwork-card__save-btn--saved"
          aria-pressed={saved}
          onClick={e => {
            e.preventDefault();
            e.stopPropagation();
            toggleSaved(id).catch(() => {
              // rolled back by the store; flash a short hint
              setSaveFailed(true);
              setTimeout(() => setSaveFailed(false), 2000);
            });
          }}
        >
          {saveFailed ? "Couldn't save" : saved ? '✓ Saved' : 'Save'}
        </button>

        {source && (
          <div className={`artwork-card__source-badge ${source === 'upload' ? 'artwork-card__source-badge--upload' : ''}`}>
            {SOURCE_LABEL[source] || String(source).toUpperCase()}
          </div>
        )}

        {price && (
          <div className="artwork-card__price-badge">
            ${parseFloat(price).toLocaleString()}
          </div>
        )}
      </div>

      <div className="artwork-card__info">
        <div className="artwork-card__title">{title}</div>
        <div className="artwork-card__artist">{artist}</div>
        {date && <div className="artwork-card__date">{date}</div>}
      </div>
    </Link>
  );
}