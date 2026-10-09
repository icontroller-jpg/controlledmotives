import { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';

import { api } from '../api';
import BuyArtwork from './Buyartwork';
import { useCurrency } from '../hooks/useCurrency';

import './CollectorCard.css';
import './Buyartwork.css';
import ProcessingStatusBadge from './ProcessingStatusBadge';


// ─────────────────────────────────────────────────────────────────────────────
// Blockchain
// ─────────────────────────────────────────────────────────────────────────────

const CHAIN_COLORS = {
  ethereum: '#7F77DD',
  polygon: '#8247E5',
  solana: '#14F195',
  other: '#888780',
};

const CHAIN_LABELS = {
  ethereum: 'ETH',
  polygon: 'POL',
  solana: 'SOL',
  other: 'Other',
};


// ─────────────────────────────────────────────────────────────────────────────
// Exhibitions
// ─────────────────────────────────────────────────────────────────────────────

const EXHIBITION_TYPE_LABELS = {
  solo: 'Solo exhibition',
  group: 'Group exhibition',
  curated: 'Curated show',
  art_fair: 'Art fair',
  pop_up: 'Pop-up',
  virtual: 'Virtual / online',
  permanent: 'Permanent collection',
  auction: 'Auction / sale',
};


// ─────────────────────────────────────────────────────────────────────────────
// Admission
// ─────────────────────────────────────────────────────────────────────────────

const ADMISSION_LABELS = {
  free: 'Free entry',
  ticketed: 'Ticketed',
  invitation: 'By invitation',
  members: 'Members only',
};


// ─────────────────────────────────────────────────────────────────────────────
// Artist helper
// ─────────────────────────────────────────────────────────────────────────────

function resolveArtist(artist) {
  if (!artist) {
    return {
      username: null,
      displayName: 'Unknown Artist',
    };
  }

  if (typeof artist === 'object') {
    const username = artist.username || null;

    const nameParts = [artist.first_name, artist.last_name].filter(Boolean);

    // Dedupe case-insensitively — some accounts have first_name/last_name
    // both defaulted to the username itself, producing something like
    // "controlledmotives controlledmotives" instead of a real display name.
    const seen = new Set();
    const dedupedParts = nameParts.filter((part) => {
      const key = part.trim().toLowerCase();
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });

    const displayName = dedupedParts.join(' ') || username || 'Unknown Artist';

    return {
      username,
      displayName,
    };
  }

  return {
    username: artist,
    displayName: artist,
  };
}


// ─────────────────────────────────────────────────────────────────────────────
// Current user helper
// ─────────────────────────────────────────────────────────────────────────────

function getCurrentUsername() {
  return typeof window !== 'undefined' ? localStorage.getItem('username') : null;
}


// ─────────────────────────────────────────────────────────────────────────────
// Date formatter
// ─────────────────────────────────────────────────────────────────────────────

function formatDateRange(start, end) {
  if (!start && !end) return null;

  const fmt = (date) =>
    new Date(date).toLocaleDateString('en-GB', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });

  if (start && end) {
    return `${fmt(start)} — ${fmt(end)}`;
  }

  if (start) {
    return `From ${fmt(start)}`;
  }

  return `Until ${fmt(end)}`;
}


// ─────────────────────────────────────────────────────────────────────────────
// Placeholder
// ─────────────────────────────────────────────────────────────────────────────

function ArtPlaceholder() {
  return (
    <div className="cc__placeholder">
      <svg
        viewBox="0 0 320 420"
        width="100%"
        height="100%"
        fill="none"
      >
        <rect
          x="60"
          y="80"
          width="200"
          height="260"
          stroke="rgba(255,255,255,0.06)"
          strokeWidth="0.5"
          fill="none"
        />

        <rect
          x="90"
          y="110"
          width="140"
          height="200"
          stroke="rgba(255,255,255,0.04)"
          strokeWidth="0.5"
          fill="rgba(255,255,255,0.01)"
        />

        <line
          x1="60"
          y1="210"
          x2="260"
          y2="210"
          stroke="rgba(255,255,255,0.04)"
          strokeWidth="0.5"
        />

        <circle
          cx="160"
          cy="180"
          r="30"
          fill="rgba(255,255,255,0.02)"
          stroke="rgba(255,255,255,0.06)"
          strokeWidth="0.5"
        />
      </svg>
    </div>
  );
}


// ─────────────────────────────────────────────────────────────────────────────
// Exhibition badge
// ─────────────────────────────────────────────────────────────────────────────

function ExhibitionBadge({ type }) {
  if (!type) return null;

  return (
    <div className="cc__exhibition-badge">
      {EXHIBITION_TYPE_LABELS[type] || type}
    </div>
  );
}


// ─────────────────────────────────────────────────────────────────────────────
// Owner menu (three-dot trigger + dropdown)
// ─────────────────────────────────────────────────────────────────────────────

function OwnerMenu({ onEdit, onDelete, deleting, variant = 'card' }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;

    const handleOutside = (event) => {
      if (ref.current && !ref.current.contains(event.target)) {
        setOpen(false);
      }
    };

    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('touchstart', handleOutside);

    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('touchstart', handleOutside);
    };
  }, [open]);

  return (
    <div
      className={`cc__owner-menu cc__owner-menu--${variant}`}
      ref={ref}
      onClick={(event) => event.stopPropagation()}
    >
      <button
        className="cc__owner-trigger"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="true"
        aria-expanded={open}
        aria-label="Post options"
      >
        <svg viewBox="0 0 20 20" width="15" height="15" fill="currentColor">
          <circle cx="10" cy="4" r="1.7" />
          <circle cx="10" cy="10" r="1.7" />
          <circle cx="10" cy="16" r="1.7" />
        </svg>
      </button>

      {open && (
        <div className="cc__owner-dropdown" role="menu">
          <button
            className="cc__owner-item"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onEdit();
            }}
          >
            Edit
          </button>

          <button
            className="cc__owner-item cc__owner-item--danger"
            role="menuitem"
            disabled={deleting}
            onClick={() => {
              setOpen(false);
              onDelete();
            }}
          >
            {deleting ? 'Deleting…' : 'Delete'}
          </button>
        </div>
      )}
    </div>
  );
}


// ─────────────────────────────────────────────────────────────────────────────
// Modal
// ─────────────────────────────────────────────────────────────────────────────

function Modal({
  artwork,
  allImages,
  contentType,
  onClose,
  onDeleted,
}) {
  const [activeIdx, setActiveIdx] = useState(0);
  const [imgLoaded, setImgLoaded] = useState(false);
  const [purchased, setPurchased] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const navigate = useNavigate();
  const { format } = useCurrency();

  const isExhibition = !!artwork.exhibition_title;

  useEffect(() => {
    const scrollY = window.scrollY;

    document.body.style.position = 'fixed';
    document.body.style.top = `-${scrollY}px`;
    document.body.style.left = '0';
    document.body.style.right = '0';
    document.body.style.overflow = 'hidden';

    const onKey = (event) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };

    window.addEventListener('keydown', onKey);

    return () => {
      document.body.style.position = '';
      document.body.style.top = '';
      document.body.style.left = '';
      document.body.style.right = '';
      document.body.style.overflow = '';

      window.scrollTo(0, scrollY);

      window.removeEventListener('keydown', onKey);
    };
  }, [onClose]);


  const {
    title,
    artist,
    price,

    is_nft,
    blockchain,

    nft_token_id,
    nft_contract_address,

    is_sold,
    is_for_sale,

    edition_total,
    edition_sold,
    edition_number,
    remaining_editions,
    is_edition_sold_out,

    art_type,
    category,

    description,
    curator_note,

    mint_date,

    exhibition_title,
    exhibition_type,
    curator,

    venue,
    city,

    exhibition_start,
    exhibition_end,

    press_note,
    admission,
    artist_count,
  } = artwork;


  // ───────────────────────────────────────────────────────────────────────────
  // Artwork type
  // ───────────────────────────────────────────────────────────────────────────

  const artType = art_type
    ? art_type
        .replace(/_/g, ' ')
        .replace(/\b\w/g, (char) => char.toUpperCase())
    : category || null;


  // ───────────────────────────────────────────────────────────────────────────
  // Artist
  // ───────────────────────────────────────────────────────────────────────────

  const {
    username: artistUsername,
    displayName: artistName,
  } = resolveArtist(artist);

  const isOwner = artistUsername && artistUsername === getCurrentUsername();

  // CHANGED — was unconditionally api.deletePost(artwork.id), which hits
  // the legacy /api/delete-post/<id>/ view and does Post.objects.get(id=
  // post_id). When contentType==='artwork' (catalogue context — Home,
  // Gallery), artwork.id is an Artwork's id, not a Post's id, so this
  // was looking up an unrelated (or nonexistent) row in the wrong table:
  // 404 "Post not found" if no Post happens to share that id, or
  // silently deleting an unrelated Post if one did. Either way the
  // Artwork actually being viewed was never touched, which is why it
  // kept reappearing after "successful" deletes. Branch on contentType
  // and use api.deleteArtwork for the artwork-id case instead.
  const handleDelete = async () => {
    if (!window.confirm('Delete this post? This cannot be undone.')) return;
    setDeleting(true);
    try {
      if (contentType === 'artwork') {
        await api.deleteArtwork(artwork.id);
      } else {
        await api.deletePost(artwork.id);
      }
      onDeleted?.(artwork.id);
      onClose();
    } catch (err) {
      alert(err.message || 'Could not delete this post.');
    } finally {
      setDeleting(false);
    }
  };


  // ───────────────────────────────────────────────────────────────────────────
  // Blockchain
  // ───────────────────────────────────────────────────────────────────────────

  const chainColor = blockchain
    ? CHAIN_COLORS[blockchain] || CHAIN_COLORS.other
    : null;

  const chainLabel = blockchain
    ? CHAIN_LABELS[blockchain] || 'Chain'
    : null;

  const tokenId =
    nft_token_id ||
    nft_contract_address;

  const shortToken = tokenId
    ? tokenId.length > 8
      ? `#${tokenId.slice(0, 6)}…`
      : `#${tokenId}`
    : null;


  // ───────────────────────────────────────────────────────────────────────────
  // EDITION SYSTEM
  // ───────────────────────────────────────────────────────────────────────────

  const remainingCount =
    remaining_editions != null
      ? remaining_editions
      : edition_total != null
        ? Math.max(
            edition_total - (edition_sold || 0),
            0
          )
        : null;

  const isEditionSold =
    is_edition_sold_out === true ||
    (
      edition_total != null &&
      remainingCount === 0
    );


  // ───────────────────────────────────────────────────────────────────────────
  // SALE STATE
  // ───────────────────────────────────────────────────────────────────────────

  const isSold =
    purchased ||
    is_sold === true ||
    isEditionSold;

  const isForSale =
    !isSold &&
    is_for_sale === true &&
    price != null;

  const canBuy =
    !isSold &&
    is_for_sale === true &&
    price != null;


  // ───────────────────────────────────────────────────────────────────────────
  // Edition label
  // ───────────────────────────────────────────────────────────────────────────

  const editionLabel =
    edition_number && edition_total
      ? `${edition_number} of ${edition_total}`
      : edition_total
        ? `Edition of ${edition_total}`
        : is_nft
          ? '1 of 1'
          : null;


  // ───────────────────────────────────────────────────────────────────────────
  // Availability
  // ───────────────────────────────────────────────────────────────────────────

  const availStatus =
    isSold
      ? 'sold'
      : remainingCount !== null &&
        remainingCount <= 2
        ? 'scarce'
        : isForSale
          ? 'available'
          : 'inquiry';

  const availLabel = {
    sold: 'Sold',
    scarce: `${remainingCount} remaining`,
    available: 'Available',
    inquiry: 'By inquiry',
  }[availStatus];


  // ───────────────────────────────────────────────────────────────────────────
  // Dates
  // ───────────────────────────────────────────────────────────────────────────

  const formattedDate = mint_date
    ? new Date(mint_date).toLocaleDateString(
        'en-GB',
        {
          year: 'numeric',
          month: 'long',
          day: 'numeric',
        }
      )
    : null;

  const dateRange = formatDateRange(
    exhibition_start,
    exhibition_end
  );

  const venueDisplay = [
    venue,
    city,
  ]
    .filter(Boolean)
    .join(', ');


  // ───────────────────────────────────────────────────────────────────────────
  // Image navigation
  // ───────────────────────────────────────────────────────────────────────────

  const prev = () => {
    setActiveIdx(
      (index) =>
        (index - 1 + allImages.length) %
        allImages.length
    );

    setImgLoaded(false);
  };

  const next = () => {
    setActiveIdx(
      (index) =>
        (index + 1) %
        allImages.length
    );

    setImgLoaded(false);
  };


  return createPortal(
    <div
      className="cc-modal__backdrop"
      onClick={onClose}
    >

      <div
        className="cc-modal"
        onClick={(event) =>
          event.stopPropagation()
        }
      >

        {/* Topbar — desktop: an invisible positioning wrapper, so close/
            owner-menu float over the image exactly as before. Mobile:
            becomes a real in-flow header bar above the photo (see
            @media (max-width: 768px) in CollectorCard.css). */}

        <div className="cc-modal__topbar">

          <div className="cc-modal__topbar-actions">

            {isOwner && (
              <OwnerMenu
                variant="modal"
                deleting={deleting}
                onEdit={() => {
                  onClose();
                  navigate(`/edit-post/${artwork.id}?type=${contentType}`);
                }}
                onDelete={handleDelete}
              />
            )}

            <button
              className="cc-modal__close"
              onClick={onClose}
              aria-label="Close"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                width="20"
                height="20"
              >
                <path
                  d="M18 6L6 18M6 6l12 12"
                  strokeLinecap="round"
                />
              </svg>
            </button>

          </div>

        </div>


        {/* ──────────────────────────────────────────────────────────────── */}
        {/* LEFT — IMAGE                                                     */}
        {/* ──────────────────────────────────────────────────────────────── */}

        <div className="cc-modal__left">

          <div className="cc-modal__img-wrap">

            {!imgLoaded && (
              <div className="cc-modal__img-skeleton" />
            )}

            {allImages.length > 0 ? (

              <img
                key={allImages[activeIdx]}
                src={allImages[activeIdx]}
                alt={title || 'Artwork'}
                className={`cc-modal__img ${
                  imgLoaded
                    ? 'cc-modal__img--loaded'
                    : ''
                }`}
                onLoad={() =>
                  setImgLoaded(true)
                }
                onError={() =>
                  setImgLoaded(true)
                }
              />

            ) : (

              <ArtPlaceholder />

            )}


            {allImages.length > 1 && (
              <>

                <button
                  className="cc-modal__arrow cc-modal__arrow--left"
                  onClick={prev}
                >
                  &#8249;
                </button>

                <button
                  className="cc-modal__arrow cc-modal__arrow--right"
                  onClick={next}
                >
                  &#8250;
                </button>

                <div className="cc-modal__counter">
                  {activeIdx + 1} / {allImages.length}
                </div>

              </>
            )}

          </div>


          {allImages.length > 1 && (

            <div className="cc-modal__thumbs">

              {allImages.map((img, index) => (

                <button
                  key={index}
                  className={`cc-modal__thumb ${
                    index === activeIdx
                      ? 'is-active'
                      : ''
                  }`}
                  onClick={() => {
                    setActiveIdx(index);
                    setImgLoaded(false);
                  }}
                >
                  <img
                    src={img}
                    alt={`View ${index + 1}`}
                  />
                </button>

              ))}

            </div>

          )}

        </div>


        {/* ──────────────────────────────────────────────────────────────── */}
        {/* RIGHT — DETAILS                                                  */}
        {/* ──────────────────────────────────────────────────────────────── */}

        <div className="cc-modal__right">

          <div className="cc-modal__right-inner">


            {/* Eyebrow */}

            {isExhibition ? (

              <div className="cc-modal__eyebrow-row">

                {exhibition_type && (
                  <span className="cc-modal__eyebrow cc-modal__eyebrow--exhibition">
                    {EXHIBITION_TYPE_LABELS[exhibition_type] ||
                      exhibition_type}
                  </span>
                )}

                {venueDisplay && (
                  <span className="cc-modal__eyebrow cc-modal__eyebrow--venue">
                    {venueDisplay}
                  </span>
                )}

              </div>

            ) : (

              artType && (
                <p className="cc-modal__eyebrow">
                  {artType}
                </p>
              )

            )}


            {/* Title */}

            <h2 className="cc-modal__title">

              {isExhibition
                ? exhibition_title || title
                : title || 'Untitled'}

            </h2>


            {/* Work title */}

            {isExhibition &&
              title &&
              title !== exhibition_title && (

                <p className="cc-modal__subtitle">
                  {title}
                </p>

              )}


            {/* Byline */}

            {isExhibition ? (

              curator && (
                <p className="cc-modal__artist">
                  Curated by {curator}
                </p>
              )

            ) : (

              artistName && (

                <p
                  className="cc-modal__artist"
                  onClick={() => {

                    onClose();

                    if (artistUsername) {
                      navigate(
                        `/profile/${artistUsername}`
                      );
                    }

                  }}
                  style={{
                    cursor: artistUsername
                      ? 'pointer'
                      : 'default',
                  }}
                >
                  {artistName}
                </p>

              )

            )}


            <div className="cc-modal__divider" />


            {/* Exhibition date */}

            {isExhibition &&
              dateRange && (

                <div className="cc-modal__date-range">

                  <svg
                    width="13"
                    height="13"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    style={{
                      opacity: 0.5,
                    }}
                  >

                    <rect
                      x="3"
                      y="4"
                      width="18"
                      height="18"
                      rx="2"
                    />

                    <line
                      x1="3"
                      y1="9"
                      x2="21"
                      y2="9"
                    />

                    <line
                      x1="8"
                      y1="2"
                      x2="8"
                      y2="6"
                    />

                    <line
                      x1="16"
                      y1="2"
                      x2="16"
                      y2="6"
                    />

                  </svg>

                  {dateRange}

                </div>

              )}


            {/* Press note */}

            {isExhibition &&
              press_note && (

                <div className="cc-modal__curator">

                  <p className="cc-modal__curator-label">
                    Press note
                  </p>

                  <p className="cc-modal__curator-text">
                    {press_note}
                  </p>

                </div>

              )}


            {/* Curator note */}

            {!isExhibition &&
              curator_note && (

                <div className="cc-modal__curator">

                  <p className="cc-modal__curator-label">
                    Curator's note
                  </p>

                  <p className="cc-modal__curator-text">
                    "{curator_note}"
                  </p>

                </div>

              )}


            {/* Description */}

            {description && (

              <p className="cc-modal__description">
                {description}
              </p>

            )}


            {/* ──────────────────────────────────────────────────────────── */}
            {/* META GRID                                                     */}
            {/* ──────────────────────────────────────────────────────────── */}

            <div className="cc-modal__meta-grid">

              {isExhibition ? (

                <>

                  {venueDisplay && (

                    <div className="cc-modal__meta-item">

                      <span className="cc-modal__meta-label">
                        Venue
                      </span>

                      <span className="cc-modal__meta-value">
                        {venueDisplay}
                      </span>

                    </div>

                  )}


                  {artist_count && (

                    <div className="cc-modal__meta-item">

                      <span className="cc-modal__meta-label">
                        Artists
                      </span>

                      <span className="cc-modal__meta-value">
                        {artist_count}
                      </span>

                    </div>

                  )}


                  {admission && (

                    <div className="cc-modal__meta-item">

                      <span className="cc-modal__meta-label">
                        Admission
                      </span>

                      <span className="cc-modal__meta-value">
                        {ADMISSION_LABELS[admission] ||
                          admission}
                      </span>

                    </div>

                  )}


                  {price &&
                    admission !== 'free' && (

                      <div className="cc-modal__meta-item">

                        <span className="cc-modal__meta-label">
                          Ticket price
                        </span>

                        <span className="cc-modal__price">
                          {format(price)}
                        </span>

                      </div>

                    )}

                </>

              ) : (

                <>

                  {/* Medium */}

                  {artType && (

                    <div className="cc-modal__meta-item">

                      <span className="cc-modal__meta-label">
                        Medium
                      </span>

                      <span className="cc-modal__meta-value">
                        {artType}
                      </span>

                    </div>

                  )}


                  {/* Edition */}

                  {editionLabel && (

                    <div className="cc-modal__meta-item">

                      <span className="cc-modal__meta-label">
                        Edition
                      </span>

                      <span className="cc-modal__meta-value">
                        {editionLabel}
                      </span>

                    </div>

                  )}


                  {/* Blockchain */}

                  {is_nft &&
                    blockchain && (

                      <div className="cc-modal__meta-item">

                        <span className="cc-modal__meta-label">
                          Blockchain
                        </span>

                        <span
                          className="cc-modal__meta-value"
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: 6,
                          }}
                        >

                          <span
                            style={{
                              width: 8,
                              height: 8,
                              borderRadius: '50%',
                              background: chainColor,
                              display: 'inline-block',
                            }}
                          />

                          {chainLabel}

                          {shortToken && (

                            <span
                              style={{
                                color: 'var(--text-muted)',
                                fontSize: 11,
                              }}
                            >
                              {shortToken}
                            </span>

                          )}

                        </span>

                      </div>

                    )}


                  {/* Posted */}

                  {formattedDate && (

                    <div className="cc-modal__meta-item">

                      <span className="cc-modal__meta-label">
                        Posted
                      </span>

                      <span className="cc-modal__meta-value">
                        {formattedDate}
                      </span>

                    </div>

                  )}


                  {/* Availability */}

                  <div className="cc-modal__meta-item">

                    <span className="cc-modal__meta-label">
                      Availability
                    </span>

                    <span
                      className={`cc-modal__avail cc-modal__avail--${availStatus}`}
                    >
                      {availLabel}
                    </span>

                  </div>


                  {/* Price */}

                  {price && (

                    <div className="cc-modal__meta-item">

                      <span className="cc-modal__meta-label">
                        {isSold
                          ? 'Sold for'
                          : 'Asking price'}
                      </span>

                      <span
                        className={`cc-modal__price ${
                          isSold
                            ? 'cc-modal__price--sold'
                            : ''
                        }`}
                      >
                        {format(price)}
                      </span>

                    </div>

                  )}

                </>

              )}

            </div>


            {isOwner && !isExhibition && artwork.artwork_id && (
              <div className="cc-modal__pipeline">
                <ProcessingStatusBadge artworkId={artwork.artwork_id} api={api} />
              </div>
            )}

            {/* ──────────────────────────────────────────────────────────── */}
            {/* ACQUIRE SECTION                                               */}
            {/* ──────────────────────────────────────────────────────────── */}

            <div className="cc-modal__acquire">

              <div
                onClick={(event) =>
                  event.stopPropagation()
                }
              >

                {isExhibition ? (

                  admission !== 'free' &&
                  price &&
                  is_for_sale ? (

                    <button
                      className="cc__cta cc__cta--ticket"
                      onClick={() => {
                        // TODO: ticket flow
                      }}
                    >
                      Tickets · {format(price)}
                    </button>

                  ) : admission === 'free' ? (

                    <button
                      className="cc__cta cc__cta--disabled"
                      disabled
                    >
                      Free entry
                    </button>

                  ) : (

                    <button
                      className="cc__cta cc__cta--disabled"
                      disabled
                    >
                      {ADMISSION_LABELS[admission] ||
                        'See details'}
                    </button>

                  )

                ) : (

                  <>

                    {canBuy && (

                      <BuyArtwork
                        post={artwork}
                        contentType={contentType}
                        onSuccess={() =>
                          setPurchased(true)
                        }
                      />

                    )}


                    {isSold && (

                      <button
                        className="cc__cta cc__cta--disabled"
                        disabled
                      >
                        No longer available
                      </button>

                    )}


                    {!isSold &&
                      !is_for_sale && (

                        <button
                          className="cc__cta cc__cta--disabled"
                          disabled
                        >
                          Not for sale
                        </button>

                      )}

                  </>

                )}

              </div>

            </div>

          </div>

        </div>

      </div>
    </div>,

    document.body
  );
}


// ─────────────────────────────────────────────────────────────────────────────
// CARD
// ─────────────────────────────────────────────────────────────────────────────

export default function CollectorCard({
  artwork,
  index = 0,
  expandable = false,
  onDeleted,
  // 'artwork' = curated platform catalogue (Home, Gallery). 'post' = a
  // user's own upload (Profile). This is what tells BuyArtwork which
  // Django model/id-field to check out against — CollectorCard can't
  // infer it reliably from the object's shape alone, so callers must
  // say which one they're rendering.
  contentType = 'artwork',
  // true = don't print the artist/username line under the title on the
  // resting card. Used by the profile grids, where it's redundant.
  hideArtist = false,
}) {
  const [imgError, setImgError] = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);
  const [slideIdx, setSlideIdx] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const [flipped, setFlipped] = useState(false);
  const [purchased, setPurchased] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const [deletingCard, setDeletingCard] = useState(false);

  const navigate = useNavigate();
  const { format } = useCurrency();


  if (!artwork || !artwork.id || deleted) {
    return null;
  }


  const {
    title,
    artist,
    image_url,
    price,

    is_nft,
    blockchain,

    nft_token_id,
    nft_contract_address,

    is_sold,
    is_for_sale,

    edition_total,
    edition_sold,
    edition_number,
    remaining_editions,
    is_edition_sold_out,

    mint_date,

    art_type,
    category,

    description,
    curator_note,

    images,

    exhibition_title,
    exhibition_type,
    curator,

    venue,
    city,

    exhibition_start,
    exhibition_end,

    press_note,
    admission,
    artist_count,
  } = artwork;


  const isExhibition =
    !!exhibition_title;


  // ───────────────────────────────────────────────────────────────────────────
  // Images
  // ───────────────────────────────────────────────────────────────────────────

  const allImages = (() => {
    if (
      Array.isArray(images) &&
      images.length > 0
    ) {
      return images
        .slice()
        .sort(
          (a, b) =>
            (a.order ?? 0) -
            (b.order ?? 0)
        )
        .map(
          (img) =>
            img.image_url
        )
        .filter(Boolean);
    }

    if (image_url) {
      return [image_url];
    }

    return [];
  })();


  const hasMultiple =
    allImages.length > 1;

  const currentImg =
    allImages[slideIdx] ||
    null;


  // ───────────────────────────────────────────────────────────────────────────
  // Image controls
  // ───────────────────────────────────────────────────────────────────────────

  const prev = (event) => {
    event.stopPropagation();

    setSlideIdx(
      (index) =>
        (index - 1 + allImages.length) %
        allImages.length
    );

    setImgLoaded(false);
  };

  const next = (event) => {
    event.stopPropagation();

    setSlideIdx(
      (index) =>
        (index + 1) %
        allImages.length
    );

    setImgLoaded(false);
  };


  // ───────────────────────────────────────────────────────────────────────────
  // Artwork type
  // ───────────────────────────────────────────────────────────────────────────

  const artType = art_type
    ? art_type
        .replace(/_/g, ' ')
        .replace(/\b\w/g, (char) =>
          char.toUpperCase()
        )
    : category || null;


  // ───────────────────────────────────────────────────────────────────────────
  // Artist
  // ───────────────────────────────────────────────────────────────────────────

  const {
    username: artistUsername,
    displayName: artistName,
  } = resolveArtist(artist);

  const isOwner = artistUsername && artistUsername === getCurrentUsername();

  // CHANGED — same fix as Modal's handleDelete above: branch on
  // contentType instead of always calling api.deletePost. When this card
  // is rendered from the Artwork catalogue (contentType==='artwork'),
  // artwork.id is an Artwork id, not a Post id — sending it to
  // /api/delete-post/<id>/ (Post.objects.get(id=post_id)) either 404s
  // ("Post not found") or deletes an unrelated Post, and never touches
  // the Artwork actually being shown, which is why deletes here weren't
  // sticking.
  const handleDelete = async () => {
    if (!window.confirm('Delete this post? This cannot be undone.')) return;
    setDeletingCard(true);
    try {
      if (contentType === 'artwork') {
        await api.deleteArtwork(artwork.id);
      } else {
        await api.deletePost(artwork.id);
      }
      setDeleted(true);
      onDeleted?.(artwork.id);
    } catch (err) {
      alert(err.message || 'Could not delete this post.');
    } finally {
      setDeletingCard(false);
    }
  };


  // ───────────────────────────────────────────────────────────────────────────
  // Blockchain
  // ───────────────────────────────────────────────────────────────────────────

  const chainLabel = blockchain
    ? CHAIN_LABELS[blockchain] ||
      'Chain'
    : null;


  // ───────────────────────────────────────────────────────────────────────────
  // EDITION SYSTEM
  // ───────────────────────────────────────────────────────────────────────────

  const remainingCount =
    remaining_editions != null
      ? remaining_editions
      : edition_total != null
        ? Math.max(
            edition_total -
              (edition_sold || 0),
            0
          )
        : null;

  const isEditionSold =
    is_edition_sold_out === true ||
    (
      edition_total != null &&
      remainingCount === 0
    );


  // ───────────────────────────────────────────────────────────────────────────
  // SALE STATE
  // ───────────────────────────────────────────────────────────────────────────

  const isSold =
    purchased ||
    is_sold === true ||
    isEditionSold;

  const isForSale =
    !isSold &&
    is_for_sale === true &&
    price != null;

  const canBuy =
    !isSold &&
    is_for_sale === true &&
    price != null;


  // ───────────────────────────────────────────────────────────────────────────
  // Edition label
  // ───────────────────────────────────────────────────────────────────────────

  const editionLabel =
    edition_number &&
    edition_total
      ? `${edition_number} of ${edition_total}`
      : edition_total
        ? `Edition of ${edition_total}`
        : is_nft
          ? '1 of 1'
          : null;


  // ───────────────────────────────────────────────────────────────────────────
  // Availability
  // ───────────────────────────────────────────────────────────────────────────

  const availStatus =
    isSold
      ? 'sold'
      : remainingCount !== null &&
        remainingCount <= 2
        ? 'scarce'
        : isForSale
          ? 'available'
          : 'inquiry';

  const availLabel = {
    sold: 'Sold',
    scarce: `${remainingCount} remaining`,
    available: 'Available',
    inquiry: 'By inquiry',
  }[availStatus];


  // ───────────────────────────────────────────────────────────────────────────
  // Date range
  // ───────────────────────────────────────────────────────────────────────────

  const dateRange = formatDateRange(
    exhibition_start,
    exhibition_end
  );


  // ───────────────────────────────────────────────────────────────────────────
  // Artist navigation
  // ───────────────────────────────────────────────────────────────────────────

  const goToArtist = (event) => {
    event.stopPropagation();

    if (artistUsername) {
      navigate(
        `/profile/${artistUsername}`
      );
    }
  };


  // ───────────────────────────────────────────────────────────────────────────
  // Card click
  // ───────────────────────────────────────────────────────────────────────────

  const handleCardClick = () => {
    if (expandable) {
      setExpanded(true);
    } else {
      setFlipped(
        (value) => !value
      );
    }
  };


  return (
    <>

      {expanded && (

        <Modal
          artwork={{
            ...artwork,

            // Keep the modal synchronized
            // with a purchase made in this session.
            is_sold: isSold,
          }}
          allImages={allImages}
          contentType={contentType}
          onClose={() =>
            setExpanded(false)
          }
          onDeleted={(id) => {
            setDeleted(true);
            onDeleted?.(id);
          }}
        />

      )}


      <div
        className={`cc ${
          flipped
            ? 'is-flipped'
            : ''
        } ${
          isExhibition
            ? 'cc--exhibition'
            : ''
        }`}
        style={{
          animationDelay: `${
            index * 0.06
          }s`,
          cursor: 'pointer',
        }}
        onClick={handleCardClick}
      >

        <div className="cc__img-wrap">


          {/* Image */}

          {!imgLoaded &&
            !imgError && (

              <div className="cc__skeleton" />

            )}


          {imgError ||
          !currentImg ? (

            <ArtPlaceholder />

          ) : (

            <img
              key={currentImg}
              className={`cc__img ${
                imgLoaded
                  ? 'cc__img--loaded'
                  : ''
              }`}
              src={currentImg}
              alt={
                title ||
                'Artwork'
              }
              loading="lazy"
              onLoad={() =>
                setImgLoaded(true)
              }
              onError={() =>
                setImgError(true)
              }
            />

          )}


          <div className="cc__vignette" />


          {/* Owner actions — only on the full-size (non-grid) card.
              Expandable grid thumbnails (e.g. the profile grid) open the
              modal on tap, which has its own owner menu; showing a second
              one on the small tile itself was cluttering the thumbnail. */}

          {isOwner && !expandable && (
            <OwnerMenu
              variant="card"
              deleting={deletingCard}
              onEdit={() => navigate(`/edit-post/${artwork.id}?type=${contentType}`)}
              onDelete={handleDelete}
            />
          )}


          {/* Image navigation */}

          {hasMultiple &&
            !expandable && (

              <>

                <button
                  className="cc__arrow cc__arrow--left"
                  onClick={prev}
                >
                  &#8249;
                </button>

                <button
                  className="cc__arrow cc__arrow--right"
                  onClick={next}
                >
                  &#8250;
                </button>


                <div className="cc__dots">

                  {allImages.map(
                    (_, imageIndex) => (

                      <span
                        key={imageIndex}
                        className={`cc__dot ${
                          imageIndex === slideIdx
                            ? 'is-active'
                            : ''
                        }`}
                        onClick={(event) => {

                          event.stopPropagation();

                          setSlideIdx(
                            imageIndex
                          );

                          setImgLoaded(
                            false
                          );

                        }}
                      />

                    )
                  )}

                </div>


                <div className="cc__counter">
                  {slideIdx + 1} / {allImages.length}
                </div>

              </>

            )}


          {hasMultiple &&
            expandable && (

              <div className="cc__counter">
                {allImages.length} images
              </div>

            )}


          {/* Edition / exhibition badge */}

          {isExhibition ? (

            <ExhibitionBadge
              type={exhibition_type}
            />

          ) : (

            editionLabel && (

              <div className="cc__edition-chip">
                {editionLabel}
              </div>

            )

          )}


          {/* ──────────────────────────────────────────────────────────────── */}
          {/* RESTING STATE                                                   */}
          {/* ──────────────────────────────────────────────────────────────── */}

          <div className="cc__resting">

            {isExhibition ? (

              <>

                <div className="cc__eyebrow">
                  {EXHIBITION_TYPE_LABELS[
                    exhibition_type
                  ] ||
                    'Exhibition'}
                </div>

                <h2 className="cc__title">
                  {exhibition_title ||
                    title ||
                    'Untitled'}
                </h2>

                {curator && !hideArtist && (

                  <p className="cc__artist">

                    {curator.length > 22
                      ? `${curator.slice(
                          0,
                          20
                        )}…`
                      : `Curated by ${curator}`}

                  </p>

                )}

              </>

            ) : (

              <>

                {artType && (

                  <div className="cc__eyebrow">

                    {artType}

                    {is_nft &&
                      blockchain &&
                      ` · ${chainLabel}`}

                  </div>

                )}


                <h2 className="cc__title">
                  {title ||
                    'Untitled'}
                </h2>


                {!hideArtist && (

                  <p
                    className="cc__artist"
                    onClick={goToArtist}
                    style={{
                      cursor:
                        artistUsername
                          ? 'pointer'
                          : 'default',
                    }}
                  >
                    {artistName}
                  </p>

                )}

              </>

            )}

          </div>


          {/* ──────────────────────────────────────────────────────────────── */}
          {/* REVEAL STATE                                                    */}
          {/* ──────────────────────────────────────────────────────────────── */}

          {!expandable && (

            <div className="cc__reveal">


              <div className="cc__reveal-top">

                {isExhibition ? (

                  <>

                    {press_note && (

                      <p className="cc__story">
                        {press_note}
                      </p>

                    )}

                    {dateRange && (

                      <p className="cc__story cc__story--muted">
                        {dateRange}
                      </p>

                    )}

                  </>

                ) : (

                  <>

                    {curator_note && (

                      <>

                        <div className="cc__curator-label">
                          Curator's note
                        </div>

                        <p className="cc__curator-note">
                          "{curator_note}"
                        </p>

                      </>

                    )}


                    {description && (

                      <p className="cc__story">
                        {description}
                      </p>

                    )}

                  </>

                )}

              </div>


              <div className="cc__reveal-bottom">

                <div className="cc__divider" />


                {isExhibition ? (

                  <div className="cc__meta-row">

                    <div>

                      <div className="cc__meta-label">
                        Admission
                      </div>

                      <div className="cc__avail cc__avail--available">
                        {ADMISSION_LABELS[
                          admission
                        ] ||
                          'See details'}
                      </div>

                    </div>


                    {price &&
                      admission !== 'free' && (

                        <div className="cc__price-wrap">

                          <div className="cc__meta-label">
                            Tickets
                          </div>

                          <div className="cc__price">
                            {format(price)}
                          </div>


                          {artist_count && (

                            <div className="cc__price-sub">
                              {artist_count}{' '}
                              artists
                            </div>

                          )}

                        </div>

                      )}

                  </div>

                ) : (

                  <div className="cc__meta-row">

                    <div>

                      <div className="cc__meta-label">
                        Availability
                      </div>

                      <div
                        className={`cc__avail cc__avail--${availStatus}`}
                      >
                        {availLabel}
                      </div>

                    </div>


                    {price && (

                      <div className="cc__price-wrap">

                        <div className="cc__meta-label">
                          {isSold
                            ? 'Sold for'
                            : 'Asking price'}
                        </div>


                        <div
                          className={`cc__price ${
                            isSold
                              ? 'cc__price--sold'
                              : ''
                          }`}
                        >
                          {format(price)}
                        </div>


                        {editionLabel && (

                          <div className="cc__price-sub">
                            {editionLabel}
                          </div>

                        )}

                      </div>

                    )}

                  </div>

                )}


                {/* CTA */}

                <div
                  onClick={(event) =>
                    event.stopPropagation()
                  }
                >

                  {isExhibition ? (

                    admission !== 'free' &&
                    price &&
                    is_for_sale ? (

                      <button
                        className="cc__cta cc__cta--ticket"
                        onClick={() => {
                          // TODO: ticket flow
                        }}
                      >
                        Tickets
                      </button>

                    ) : (

                      <button
                        className="cc__cta cc__cta--disabled"
                        disabled
                      >
                        {admission === 'free'
                          ? 'Free entry'
                          : ADMISSION_LABELS[
                              admission
                            ] ||
                            'See details'}
                      </button>

                    )

                  ) : (

                    <>

                      {canBuy && (

                        <BuyArtwork
                          post={artwork}
                          contentType={contentType}
                          onSuccess={() =>
                            setPurchased(
                              true
                            )
                          }
                        />

                      )}


                      {isSold && (

                        <button
                          className="cc__cta cc__cta--disabled"
                          disabled
                        >
                          No longer available
                        </button>

                      )}


                      {!isSold &&
                        !is_for_sale && (

                          <button
                            className="cc__cta cc__cta--disabled"
                            disabled
                          >
                            Not for sale
                          </button>

                        )}

                    </>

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