import { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import BuyArtwork from './BuyArtwork';
import './CollectorCard.css';
import './BuyArtwork.css';

const CHAIN_COLORS = {
  ethereum: '#7F77DD',
  polygon:  '#8247E5',
  solana:   '#14F195',
  other:    '#888780',
};

const CHAIN_LABELS = {
  ethereum: 'ETH',
  polygon:  'POL',
  solana:   'SOL',
  other:    'Other',
};

function ArtPlaceholder() {
  return (
    <div className="cc__placeholder">
      <svg viewBox="0 0 320 420" width="100%" height="100%" fill="none">
        <rect x="60" y="80" width="200" height="260" stroke="rgba(255,255,255,0.06)" strokeWidth="0.5" fill="none"/>
        <rect x="90" y="110" width="140" height="200" stroke="rgba(255,255,255,0.04)" strokeWidth="0.5" fill="rgba(255,255,255,0.01)"/>
        <line x1="60" y1="210" x2="260" y2="210" stroke="rgba(255,255,255,0.04)" strokeWidth="0.5"/>
        <circle cx="160" cy="180" r="30" fill="rgba(255,255,255,0.02)" stroke="rgba(255,255,255,0.06)" strokeWidth="0.5"/>
      </svg>
    </div>
  );
}

/* ── Modal ──────────────────────────────────────────────────────── */
function Modal({ artwork, allImages, onClose }) {
  const [activeIdx, setActiveIdx] = useState(0);
  const [imgLoaded, setImgLoaded] = useState(false);
  const [purchased, setPurchased] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    const scrollY = window.scrollY;
    document.body.style.position = 'fixed';
    document.body.style.top      = `-${scrollY}px`;
    document.body.style.left     = '0';
    document.body.style.right    = '0';
    document.body.style.overflow = 'hidden';
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.position = '';
      document.body.style.top      = '';
      document.body.style.left     = '';
      document.body.style.right    = '';
      document.body.style.overflow = '';
      window.scrollTo(0, scrollY);
      window.removeEventListener('keydown', onKey);
    };
  }, [onClose]);

  const {
    title, artist, price, is_nft, blockchain,
    nft_token_id, nft_contract_address,
    is_for_sale, art_type, category,
    description, curator_note,
    edition_total, edition_number, mint_date,
    voucher_signature, mint_status,
  } = artwork;

  const artType = art_type
    ? art_type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
    : category || null;

  const artistUsername = typeof artist === 'object'
    ? artist?.username || artist?.name
    : artist;

  const chainColor = blockchain ? CHAIN_COLORS[blockchain] || CHAIN_COLORS.other : null;
  const chainLabel = blockchain ? CHAIN_LABELS[blockchain] || 'Chain' : null;

  const tokenId    = nft_token_id || nft_contract_address;
  const shortToken = tokenId
    ? tokenId.length > 8 ? `#${tokenId.slice(0, 6)}…` : `#${tokenId}`
    : null;

  const editionLabel = edition_number && edition_total
    ? `${edition_number} of ${edition_total}`
    : is_nft ? '1 of 1' : null;

  const isSold      = purchased || (!is_for_sale && price);
  const isForSale   = !isSold && is_for_sale && price;
  const canBuyNFT   = !isSold && is_for_sale && voucher_signature && mint_status === 'voucher_ready';
  const canInquire  = !isSold && is_for_sale && !voucher_signature;

  const remainingCount = edition_total && edition_number
    ? edition_total - edition_number : null;

  const availStatus = isSold ? 'sold'
    : remainingCount !== null && remainingCount <= 2 ? 'scarce'
    : isForSale ? 'available' : 'inquiry';

  const availLabel = {
    sold: 'Sold', scarce: `${remainingCount} remaining`,
    available: 'Available', inquiry: 'By inquiry',
  }[availStatus];

  const formattedDate = mint_date
    ? new Date(mint_date).toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' })
    : null;

  const prev = () => { setActiveIdx(i => (i - 1 + allImages.length) % allImages.length); setImgLoaded(false); };
  const next = () => { setActiveIdx(i => (i + 1) % allImages.length); setImgLoaded(false); };

  return createPortal(
    <div className="cc-modal__backdrop" onClick={onClose}>
      <div className="cc-modal" onClick={e => e.stopPropagation()}>

        <button className="cc-modal__close" onClick={onClose} aria-label="Close">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" width="20" height="20">
            <path d="M18 6L6 18M6 6l12 12" strokeLinecap="round"/>
          </svg>
        </button>

        {/* Left — image */}
        <div className="cc-modal__left">
          <div className="cc-modal__img-wrap">
            {!imgLoaded && <div className="cc-modal__img-skeleton" />}
            {allImages.length > 0
              ? <img
                  key={allImages[activeIdx]}
                  src={allImages[activeIdx]}
                  alt={title || 'Artwork'}
                  className={`cc-modal__img ${imgLoaded ? 'cc-modal__img--loaded' : ''}`}
                  onLoad={() => setImgLoaded(true)}
                  onError={() => setImgLoaded(true)}
                />
              : <ArtPlaceholder />
            }
            {allImages.length > 1 && (
              <>
                <button className="cc-modal__arrow cc-modal__arrow--left"  onClick={prev}>&#8249;</button>
                <button className="cc-modal__arrow cc-modal__arrow--right" onClick={next}>&#8250;</button>
                <div className="cc-modal__counter">{activeIdx + 1} / {allImages.length}</div>
              </>
            )}
          </div>
          {allImages.length > 1 && (
            <div className="cc-modal__thumbs">
              {allImages.map((img, i) => (
                <button
                  key={i}
                  className={`cc-modal__thumb ${i === activeIdx ? 'is-active' : ''}`}
                  onClick={() => { setActiveIdx(i); setImgLoaded(false); }}
                >
                  <img src={img} alt={`View ${i + 1}`} />
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Right — details */}
        <div className="cc-modal__right">
          <div className="cc-modal__right-inner">
            {artType && <p className="cc-modal__eyebrow">{artType}</p>}
            <h2 className="cc-modal__title">{title || 'Untitled'}</h2>

            {artistUsername && (
              <p
                className="cc-modal__artist"
                onClick={() => { onClose(); navigate(`/profile/${artistUsername}`); }}
              >
                {artistUsername}
              </p>
            )}

            <div className="cc-modal__divider" />

            {curator_note && (
              <div className="cc-modal__curator">
                <p className="cc-modal__curator-label">Curator's note</p>
                <p className="cc-modal__curator-text">"{curator_note}"</p>
              </div>
            )}

            {description && <p className="cc-modal__description">{description}</p>}

            <div className="cc-modal__meta-grid">
              {artType && (
                <div className="cc-modal__meta-item">
                  <span className="cc-modal__meta-label">Medium</span>
                  <span className="cc-modal__meta-value">{artType}</span>
                </div>
              )}
              {editionLabel && (
                <div className="cc-modal__meta-item">
                  <span className="cc-modal__meta-label">Edition</span>
                  <span className="cc-modal__meta-value">{editionLabel}</span>
                </div>
              )}
              {is_nft && blockchain && (
                <div className="cc-modal__meta-item">
                  <span className="cc-modal__meta-label">Blockchain</span>
                  <span className="cc-modal__meta-value" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ width: 8, height: 8, borderRadius: '50%', background: chainColor, display: 'inline-block' }} />
                    {chainLabel}
                    {shortToken && <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>{shortToken}</span>}
                  </span>
                </div>
              )}
              {formattedDate && (
                <div className="cc-modal__meta-item">
                  <span className="cc-modal__meta-label">Posted</span>
                  <span className="cc-modal__meta-value">{formattedDate}</span>
                </div>
              )}
              <div className="cc-modal__meta-item">
                <span className="cc-modal__meta-label">Availability</span>
                <span className={`cc-modal__avail cc-modal__avail--${availStatus}`}>{availLabel}</span>
              </div>
              {price && (
                <div className="cc-modal__meta-item">
                  <span className="cc-modal__meta-label">{isSold ? 'Sold for' : 'Asking price'}</span>
                  <span className={`cc-modal__price ${isSold ? 'cc-modal__price--sold' : ''}`}>
                    ${parseFloat(price).toLocaleString()}
                  </span>
                </div>
              )}
            </div>

            {/* ── Acquire section ───────────────────────────── */}
            <div className="cc-modal__acquire">

              {/* NFT with lazy voucher — MoonPay flow */}
              {canBuyNFT && (
                <BuyArtwork
                  post={artwork}
                  onSuccess={() => setPurchased(true)}
                />
              )}

              {/* For sale but no voucher — inquiry */}
              {canInquire && (
                <button className="cc-modal__cta">
                  Inquire to Acquire
                </button>
              )}

              {/* Sold */}
              {isSold && (
                <button className="cc-modal__cta cc-modal__cta--disabled" disabled>
                  No longer available
                </button>
              )}

              {/* Not for sale */}
              {!isSold && !isForSale && !canBuyNFT && !canInquire && (
                <button className="cc-modal__cta cc-modal__cta--disabled" disabled>
                  Not for sale
                </button>
              )}
            </div>

          </div>
        </div>
      </div>
    </div>,
    document.body
  );
}

/* ── Card ────────────────────────────────────────────────────────── */
export default function CollectorCard({ artwork, index = 0, expandable = false }) {
  const [imgError,  setImgError]  = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);
  const [slideIdx,  setSlideIdx]  = useState(0);
  const [expanded,  setExpanded]  = useState(false);
  const [flipped,   setFlipped]   = useState(false);
  const [purchased, setPurchased] = useState(false);
  const navigate = useNavigate();

  if (!artwork || !artwork.id) return null;

  const {
    title, artist, image_url, price,
    is_nft, blockchain, nft_token_id, nft_contract_address,
    mint_date, is_for_sale, art_type, category,
    description, curator_note, edition_total, edition_number,
    images, voucher_signature, mint_status,
  } = artwork;

  const allImages = (() => {
    if (Array.isArray(images) && images.length > 0) {
      return images
        .slice()
        .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
        .map(img => img.image_url);
    }
    if (image_url) return [image_url];
    return [];
  })();

  const hasMultiple = allImages.length > 1;
  const currentImg  = allImages[slideIdx] ?? null;

  const prev = (e) => {
    e.stopPropagation();
    setSlideIdx(i => (i - 1 + allImages.length) % allImages.length);
    setImgLoaded(false);
  };

  const next = (e) => {
    e.stopPropagation();
    setSlideIdx(i => (i + 1) % allImages.length);
    setImgLoaded(false);
  };

  const artType = art_type
    ? art_type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
    : category || null;

  const artistUsername = typeof artist === 'object'
    ? artist?.username || artist?.name
    : artist;

  const artistName    = artistUsername || 'Artist';
  const chainColor    = blockchain ? CHAIN_COLORS[blockchain] || CHAIN_COLORS.other : null;
  const chainLabel    = blockchain ? CHAIN_LABELS[blockchain] || 'Chain' : null;
  const tokenId       = nft_token_id || nft_contract_address;
  const shortToken    = tokenId
    ? tokenId.length > 8 ? `#${tokenId.slice(0, 6)}…` : `#${tokenId}`
    : null;
  const editionLabel  = edition_number && edition_total
    ? `${edition_number} of ${edition_total}`
    : is_nft ? '1 of 1' : null;

  const isSold     = purchased || (!is_for_sale && price);
  const isForSale  = !isSold && is_for_sale && price;
  const canBuyNFT  = !isSold && is_for_sale && voucher_signature && mint_status === 'voucher_ready';
  const canInquire = !isSold && is_for_sale && !voucher_signature;

  const remainingCount = edition_total && edition_number
    ? edition_total - edition_number : null;

  const availStatus = isSold ? 'sold'
    : remainingCount !== null && remainingCount <= 2 ? 'scarce'
    : isForSale ? 'available' : 'inquiry';

  const goToArtist = (e) => {
    e.stopPropagation();
    if (artistUsername) navigate(`/profile/${artistUsername}`);
  };

  const handleCardClick = () => {
    if (expandable) {
      setExpanded(true);
    } else {
      setFlipped(f => !f);
    }
  };

  return (
    <>
      {expanded && (
        <Modal
          artwork={artwork}
          allImages={allImages}
          onClose={() => setExpanded(false)}
        />
      )}

      <div
        className={`cc ${flipped ? 'is-flipped' : ''}`}
        style={{ animationDelay: `${index * 0.06}s`, cursor: 'pointer' }}
        onClick={handleCardClick}
      >
        <div className="cc__img-wrap">

          {!imgLoaded && !imgError && <div className="cc__skeleton" />}

          {imgError || !currentImg
            ? <ArtPlaceholder />
            : (
              <img
                key={currentImg}
                className={`cc__img ${imgLoaded ? 'cc__img--loaded' : ''}`}
                src={currentImg}
                alt={title || 'Artwork'}
                loading="lazy"
                onLoad={() => setImgLoaded(true)}
                onError={() => setImgError(true)}
              />
            )
          }

          <div className="cc__vignette" />

          {hasMultiple && !expandable && (
            <>
              <button className="cc__arrow cc__arrow--left"  onClick={prev}>&#8249;</button>
              <button className="cc__arrow cc__arrow--right" onClick={next}>&#8250;</button>
              <div className="cc__dots">
                {allImages.map((_, i) => (
                  <span
                    key={i}
                    className={`cc__dot ${i === slideIdx ? 'is-active' : ''}`}
                    onClick={(e) => { e.stopPropagation(); setSlideIdx(i); setImgLoaded(false); }}
                  />
                ))}
              </div>
              <div className="cc__counter">{slideIdx + 1} / {allImages.length}</div>
            </>
          )}

          {hasMultiple && expandable && (
            <div className="cc__counter">{allImages.length} images</div>
          )}

          {editionLabel && <div className="cc__edition-chip">{editionLabel}</div>}

          {is_nft && blockchain && (
            <div className="cc__chain-pill">
              <span className="cc__chain-dot" style={{ background: chainColor }} />
              <span className="cc__chain-name">{chainLabel}</span>
              {shortToken && <span className="cc__chain-token">{shortToken}</span>}
            </div>
          )}

          {/* ── Resting state ── */}
          <div className="cc__resting">
            {artType && (
              <div className="cc__eyebrow">
                {artType}{is_nft && blockchain ? ` · ${chainLabel}` : ''}
              </div>
            )}
            <h2 className="cc__title">{title || 'Untitled'}</h2>
            <p className="cc__artist" onClick={goToArtist}>
              {artistName}
            </p>
          </div>

          {/* ── Flipped / reveal state ── */}
          {!expandable && (
            <div className="cc__reveal">
              <div className="cc__reveal-top">
                {curator_note && (
                  <>
                    <div className="cc__curator-label">Curator's note</div>
                    <p className="cc__curator-note">"{curator_note}"</p>
                  </>
                )}
                {description && <p className="cc__story">{description}</p>}
              </div>

              <div className="cc__reveal-bottom">
                <div className="cc__divider" />
                <div className="cc__meta-row">
                  <div>
                    <div className="cc__meta-label">Availability</div>
                    <div className={`cc__avail cc__avail--${availStatus}`}>
                      {{ sold: 'Sold', scarce: `${remainingCount} remaining`, available: 'Available', inquiry: 'By inquiry' }[availStatus]}
                    </div>
                  </div>
                  {price && (
                    <div className="cc__price-wrap">
                      <div className="cc__meta-label">{isSold ? 'Sold for' : 'Asking price'}</div>
                      <div className={`cc__price ${isSold ? 'cc__price--sold' : ''}`}>
                        ${parseFloat(price).toLocaleString()}
                      </div>
                      {editionLabel && <div className="cc__price-sub">{editionLabel}</div>}
                    </div>
                  )}
                </div>

                {/* ── Acquire button (card flipped state) ── */}
                <div onClick={e => e.stopPropagation()}>
                  {canBuyNFT && (
                    <BuyArtwork
                      post={artwork}
                      onSuccess={() => setPurchased(true)}
                    />
                  )}
                  {canInquire && (
                    <button className="cc__cta">
                      Inquire to Acquire
                    </button>
                  )}
                  {isSold && (
                    <button className="cc__cta cc__cta--disabled" disabled>
                      No longer available
                    </button>
                  )}
                  {!isSold && !isForSale && !canBuyNFT && !canInquire && (
                    <button className="cc__cta cc__cta--disabled" disabled>
                      Not for sale
                    </button>
                  )}
                </div>

              </div>
            </div>
          )}

        </div>
      </div>
    </>
  );
}