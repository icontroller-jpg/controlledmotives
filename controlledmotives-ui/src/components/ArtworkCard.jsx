import { useState } from 'react';
import { Link } from 'react-router-dom';

const RATIOS = [0.75, 1.0, 1.33, 0.85, 1.15, 0.65, 1.25, 0.9, 1.05, 0.7];
const BASE = import.meta.env.REACT_APP_API_URL || 'https://controlledmotives-jpg.onrender.com';

export function proxyImage(url) {
  if (!url) return null;
  return `${BASE}/api/image-proxy/?url=${encodeURIComponent(url)}`;
}

export default function ArtworkCard({ artwork, index, siblings = [] }) {
  const [saved,     setSaved]     = useState(false);
  const [imgError,  setImgError]  = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);

  const { id, title, artist, date, image_url, price, source } = artwork;

  const ratio      = RATIOS[index % RATIOS.length];
  const paddingTop = `${(ratio * 100).toFixed(1)}%`;

  return (
    <Link
      to={`/artwork/${id}`}
      state={{ artwork, siblings }}
      className="artwork-card"
    >
      <div className="artwork-card__img-wrap" style={{ paddingTop }}>
        {!imgLoaded && !imgError && <div className="artwork-card__img-skeleton" />}

        {imgError && (
          <div className="artwork-card__img-error">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" width="24" height="24">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <path d="M21 15l-5-5L5 21" />
            </svg>
          </div>
        )}

        {!imgError && (
          <img
            className={`artwork-card__img ${imgLoaded ? 'artwork-card__img--loaded' : ''}`}
            src={proxyImage(image_url)}
            alt={title}
            loading="lazy"
            onLoad={() => setImgLoaded(true)}
            onError={() => setImgError(true)}
          />
        )}

        <div className="artwork-card__overlay" />

        <button
          className={`artwork-card__save-btn ${saved ? 'artwork-card__save-btn--saved' : ''}`}
          onClick={e => { e.preventDefault(); e.stopPropagation(); setSaved(s => !s); }}
        >
          {saved ? '✓ Saved' : 'Save'}
        </button>

        {source && (
          <div className={`artwork-card__source-badge ${source === 'upload' ? 'artwork-card__source-badge--upload' : ''}`}>
            {source === 'aic' ? 'AIC' : source === 'met' ? 'MET' : 'Upload'}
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