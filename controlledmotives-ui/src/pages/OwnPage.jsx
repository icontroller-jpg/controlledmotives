import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { Helmet } from 'react-helmet-async';

import { api } from '../api';
import BuyArtwork from '../components/Buyartwork';
import { useCurrency } from '../hooks/useCurrency';

import './OwnPage.css';


// ─────────────────────────────────────────────────────────────────────────────
// Lookups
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

const CHAIN_NAMES = {
  ethereum: 'Ethereum',
  polygon: 'Polygon',
  solana: 'Solana',
};

const EXPLORER_BASE = {
  ethereum: 'https://etherscan.io/token/',
  polygon: 'https://polygonscan.com/token/',
  solana: 'https://solscan.io/token/',
};


// ─────────────────────────────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────────────────────────────

function resolveArtist(artist) {
  if (!artist) return { username: null, displayName: 'Unknown Artist' };

  if (typeof artist === 'object') {
    const username = artist.username || null;
    const seen = new Set();
    const parts = [artist.first_name, artist.last_name]
      .filter(Boolean)
      .filter((part) => {
        const key = part.trim().toLowerCase();
        if (!key || seen.has(key)) return false;
        seen.add(key);
        return true;
      });
    return {
      username,
      displayName: parts.join(' ') || username || 'Unknown Artist',
    };
  }

  return { username: artist, displayName: artist };
}

function imagesOf(artwork) {
  if (!artwork) return [];

  if (Array.isArray(artwork.images) && artwork.images.length > 0) {
    return artwork.images
      .slice()
      .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
      .map((img) => img.image_url)
      .filter(Boolean);
  }

  return artwork.image_url ? [artwork.image_url] : [];
}

function longDate(value) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleDateString('en-GB', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
}

function shorten(value, head = 8, tail = 6) {
  if (!value) return null;
  const text = String(value);
  return text.length > head + tail + 1
    ? `${text.slice(0, head)}…${text.slice(-tail)}`
    : text;
}

function explorerUrl(chain, contract, token) {
  const base = EXPLORER_BASE[chain];
  if (!base || !contract) return null;
  if (chain === 'solana') return `${base}${contract}`;
  return `${base}${contract}${token ? `?a=${encodeURIComponent(token)}` : ''}`;
}

function isLoggedIn() {
  try {
    return !!localStorage.getItem('access_token');
  } catch {
    return false;
  }
}


// ─────────────────────────────────────────────────────────────────────────────
// Call to action — one component so the hero and the closing band behave the
// same way. Payment itself is BuyArtwork's job, untouched.
// ─────────────────────────────────────────────────────────────────────────────

function OwnCta({
  artwork,
  contentType,
  canBuy,
  isSold,
  loggedIn,
  purchased,
  onSuccess,
}) {
  if (purchased) {
    return (
      <div className="own-owned">
        <span className="own-owned__mark">✦</span>
        <p className="own-owned__title">You own this piece.</p>
        <p className="own-owned__sub">A receipt has been sent to your email.</p>
        <Link to="/profile" className="own-owned__link">View your profile</Link>
      </div>
    );
  }

  if (!canBuy) {
    return (
      <button type="button" className="own-cta own-cta--disabled" disabled>
        {isSold ? 'No longer available' : 'Not for sale'}
      </button>
    );
  }

  if (!loggedIn) {
    return (
      <Link to="/login" className="own-cta">
        Sign in to own
      </Link>
    );
  }

  return (
    <BuyArtwork
      post={artwork}
      contentType={contentType}
      skipProvenance
      label="Proceed to own"
      onSuccess={onSuccess}
    />
  );
}


// ─────────────────────────────────────────────────────────────────────────────
// Page
// ─────────────────────────────────────────────────────────────────────────────

function OwnPageInner({ type, id }) {
  const location = useLocation();
  const navigate = useNavigate();
  const { format } = useCurrency();

  const contentType = type === 'post' ? 'post' : 'artwork';

  const [artwork, setArtwork] = useState(location.state?.artwork || null);
  const [loading, setLoading] = useState(!location.state?.artwork);
  const [purchased, setPurchased] = useState(false);
  const [activeIdx, setActiveIdx] = useState(0);

  // Opened directly (shared link, new tab): the router state is empty, so
  // fetch the artwork. Posts have no public detail endpoint to fall back on.
  useEffect(() => {
    if (artwork) return undefined;

    if (contentType !== 'artwork') {
      setLoading(false);
      return undefined;
    }

    let cancelled = false;

    api.getUrl(`/api/artworks/${id}/`)
      .then((data) => {
        if (!cancelled) {
          setArtwork(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [artwork, contentType, id]);

  if (loading) {
    return (
      <div className="own-page own-page--state">
        <p className="own-state__text">Loading…</p>
      </div>
    );
  }

  if (!artwork) {
    return (
      <div className="own-page own-page--state">
        <p className="own-state__eyebrow">Not found</p>
        <h1 className="own-state__title">We couldn’t open this piece.</h1>
        <Link to="/gallery" className="own-state__link">Browse the gallery</Link>
      </div>
    );
  }


  // ───────────────────────────────────────────────────────────────────────────
  // Derived data — same rules the artwork modal uses
  // ───────────────────────────────────────────────────────────────────────────

  const {
    title,
    artist,
    price,
    is_nft: isNft,
    blockchain,
    nft_token_id: tokenId,
    nft_contract_address: contract,
    is_sold,
    is_for_sale,
    edition_total,
    edition_sold,
    edition_number,
    remaining_editions,
    is_edition_sold_out,
    art_type,
    category,
    mint_date,
    created_at,
    mint_status,
    artwork_id,
  } = artwork;

  const images = imagesOf(artwork);
  const safeIdx = Math.min(activeIdx, Math.max(images.length - 1, 0));

  const artType = art_type
    ? art_type.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
    : category || null;

  const { username: artistUsername, displayName: artistName } = resolveArtist(artist);

  const chainLabel = blockchain ? CHAIN_LABELS[blockchain] || 'Chain' : null;
  const chainName = blockchain ? CHAIN_NAMES[blockchain] || chainLabel : null;
  const chainColor = blockchain ? CHAIN_COLORS[blockchain] || CHAIN_COLORS.other : null;
  const onChain = !!(isNft && blockchain);

  const remainingCount =
    remaining_editions != null
      ? remaining_editions
      : edition_total != null
        ? Math.max(edition_total - (edition_sold || 0), 0)
        : null;

  const isEditionSold =
    is_edition_sold_out === true ||
    (edition_total != null && remainingCount === 0);

  const isSold = purchased || is_sold === true || isEditionSold;
  const canBuy = !isSold && is_for_sale === true && price != null;

  const editionLabel =
    edition_number && edition_total
      ? `${edition_number} of ${edition_total}`
      : edition_total
        ? `Edition of ${edition_total}`
        : isNft
          ? '1 of 1'
          : null;

  const isSingleEdition = editionLabel === '1 of 1' || edition_total === 1;

  const availStatus = isSold
    ? 'sold'
    : remainingCount !== null && remainingCount <= 2
      ? 'scarce'
      : canBuy
        ? 'available'
        : 'inquiry';

  const availLabel = {
    sold: 'Sold',
    scarce: `${remainingCount} remaining`,
    available: 'Available',
    inquiry: 'By inquiry',
  }[availStatus];

  const postedOn = longDate(mint_date || created_at);
  const statusLabel = mint_status
    ? String(mint_status).replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
    : null;

  const hasPipeline = !!(artwork_id || mint_status);
  const explorer = explorerUrl(blockchain, contract, tokenId);
  const loggedIn = isLoggedIn();
  const displayTitle = title || 'Untitled';
  const priceText = price != null ? format(price) : null;

  const handleSuccess = () => setPurchased(true);

  const ctaProps = {
    artwork,
    contentType,
    canBuy,
    isSold,
    loggedIn,
    purchased,
    onSuccess: handleSuccess,
  };


  // ───────────────────────────────────────────────────────────────────────────
  // Provenance record rows (only what the artwork actually has)
  // ───────────────────────────────────────────────────────────────────────────

  const recordRows = [
    { label: 'Artwork', value: displayTitle, display: true },
    { label: 'Artist', value: artistName },
    editionLabel && { label: 'Edition', value: editionLabel },
    onChain && { label: 'Network', value: `${chainName} (${chainLabel})`, dot: chainColor },
    tokenId && { label: 'Token ID', value: shorten(tokenId, 10, 6), mono: true, full: String(tokenId) },
    contract && { label: 'Contract', value: shorten(contract), mono: true, full: String(contract) },
    postedOn && { label: onChain ? 'Minted' : 'Posted', value: postedOn },
    statusLabel && { label: 'Status', value: statusLabel },
  ].filter(Boolean);


  // ───────────────────────────────────────────────────────────────────────────
  // Chain of custody — only events the data supports
  // ───────────────────────────────────────────────────────────────────────────

  const timeline = [
    {
      key: 'created',
      when: postedOn,
      title: 'Created and posted',
      text: `${artistName} uploaded ${displayTitle}${editionLabel ? ` as ${isSingleEdition ? 'a 1 of 1 edition' : `edition ${editionLabel}`}` : ''}${artType ? ` in ${artType}` : ''}.`,
      dot: '#111111',
    },
    onChain && {
      key: 'minted',
      when: postedOn,
      title: `Minted on ${chainName}`,
      text: tokenId
        ? `Token ${shorten(tokenId, 10, 6)} was created on the ${chainLabel} network.`
        : `Recorded on the ${chainLabel} network.`,
      dot: chainColor,
    },
    canBuy && {
      key: 'listed',
      when: null,
      title: 'Listed for sale',
      text: `Offered at ${priceText} and available now.`,
      dot: '#2d7a4f',
    },
  ].filter(Boolean);


  // ───────────────────────────────────────────────────────────────────────────
  // Benefits
  // ───────────────────────────────────────────────────────────────────────────

  const benefits = [
    {
      key: 'receipt',
      title: 'A receipt for your purchase',
      text: 'Sent to your email as soon as payment is confirmed.',
      icon: (
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="4" y="3" width="16" height="18" rx="1" />
          <path d="M8 8h8M8 12h8M8 16h4" />
        </svg>
      ),
    },
    {
      key: 'name',
      title: 'Your name on the record',
      text: 'You become the next entry in this piece’s chain of custody.',
      icon: (
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21v-2a5 5 0 015-5h6a5 5 0 015 5v2" />
        </svg>
      ),
    },
    editionLabel && {
      key: 'edition',
      title: isSingleEdition ? 'The only edition' : 'A numbered edition',
      text: isSingleEdition
        ? `${displayTitle} is 1 of 1. There is no second copy to dilute it.`
        : `You would hold ${editionLabel}, recorded against this work.`,
      icon: (
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M12 2l10 10-10 10L2 12z" />
        </svg>
      ),
    },
    onChain && {
      key: 'travels',
      title: 'A record that travels with it',
      text: 'The history stays attached to the work wherever it goes next.',
      icon: (
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1" />
          <path d="M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1" />
        </svg>
      ),
    },
  ].filter(Boolean);


  return (
    <div className="own-page">
      <Helmet>
        <title>{`Own ${displayTitle} | Controlled Motives`}</title>
        <meta name="robots" content="noindex, nofollow" />
      </Helmet>

      {/* ── Sub-bar ── */}
      <div className="own-bar">
        <button type="button" className="own-bar__back" onClick={() => navigate(-1)}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M19 12H5M11 6l-6 6 6 6" />
          </svg>
          Back to artwork
        </button>

        <nav className="own-bar__steps" aria-label="Progress">
          <span className="own-bar__step own-bar__step--active">
            <span className="own-bar__dot" />
            01 Provenance
          </span>
          <span className="own-bar__step">02 Payment</span>
        </nav>
      </div>


      {/* ── Hero ── */}
      <section className="own-hero">
        <div className="own-hero__media">
          <div className="own-hero__frame">
            {images.length > 0 ? (
              <img
                key={images[safeIdx]}
                src={images[safeIdx]}
                alt={displayTitle}
                className="own-hero__img"
              />
            ) : (
              <div className="own-hero__empty" />
            )}

            {editionLabel && <span className="own-hero__chip">{editionLabel}</span>}
          </div>

          {images.length > 1 && (
            <div className="own-hero__thumbs">
              {images.map((img, index) => (
                <button
                  key={img}
                  type="button"
                  className={`own-hero__thumb ${index === safeIdx ? 'is-active' : ''}`}
                  onClick={() => setActiveIdx(index)}
                  aria-label={`View image ${index + 1}`}
                >
                  <img src={img} alt="" />
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="own-hero__body">
          {artType && <p className="own-eyebrow">{artType}</p>}
          <h1 className="own-hero__title">{displayTitle}</h1>

          {artistUsername ? (
            <Link to={`/profile/${artistUsername}`} className="own-hero__artist">
              {artistName}
            </Link>
          ) : (
            <p className="own-hero__artist">{artistName}</p>
          )}

          <p className="own-hero__lead">
            Before you own it, see everything that stands behind it.
          </p>
          <p className="own-hero__copy">
            Every piece here carries a record of who made it, when it was made and
            where it lives. This is that record for {displayTitle}. Read it, then decide.
          </p>

          <div className="own-meta">
            {artType && (
              <div className="own-meta__row">
                <span className="own-meta__label">Medium</span>
                <span className="own-meta__value">{artType}</span>
              </div>
            )}
            {editionLabel && (
              <div className="own-meta__row">
                <span className="own-meta__label">Edition</span>
                <span className="own-meta__value">{editionLabel}</span>
              </div>
            )}
            {onChain && (
              <div className="own-meta__row">
                <span className="own-meta__label">Blockchain</span>
                <span className="own-meta__value own-meta__value--chain">
                  <span className="own-dot" style={{ background: chainColor }} />
                  {chainLabel}
                </span>
              </div>
            )}
            {postedOn && (
              <div className="own-meta__row">
                <span className="own-meta__label">Posted</span>
                <span className="own-meta__value">{postedOn}</span>
              </div>
            )}
            <div className="own-meta__row">
              <span className="own-meta__label">Availability</span>
              <span className={`own-meta__avail own-meta__avail--${availStatus}`}>
                {availLabel}
              </span>
            </div>
          </div>

          {priceText && (
            <div className="own-price">
              <span className="own-meta__label">{isSold ? 'Sold for' : 'Asking price'}</span>
              <span className={`own-price__value ${isSold ? 'is-sold' : ''}`}>{priceText}</span>
            </div>
          )}

          <div className="own-hero__cta">
            <OwnCta {...ctaProps} />
          </div>

          {canBuy && !purchased && (
            <p className="own-hero__note">
              Next: secure payment with UPI, card, netbanking or wallet.
            </p>
          )}

          <button type="button" className="own-hero__later" onClick={() => navigate(-1)}>
            Not now, back to the artwork
          </button>
        </div>
      </section>


      {/* ── Why you can trust it ── */}
      <section className="own-section">
        <div className="own-section__inner">
          <p className="own-eyebrow">Why you can trust it</p>
          <h2 className="own-section__title">
            Things that make this piece yours to own, not just to look at.
          </h2>

          <div className="own-trust">
            <div className="own-trust__card">
              <div className="own-trust__num">01</div>
              <h3 className="own-trust__title">Made by a named artist</h3>
              <p className="own-trust__text">
                {displayTitle} was posted by {artistName}
                {postedOn ? ` on ${postedOn}` : ''}. The artist’s account is attached
                to the work from the day it went up.
              </p>
            </div>

            <div className="own-trust__card">
              <div className="own-trust__num">02</div>
              {onChain ? (
                <>
                  <h3 className="own-trust__title">Recorded on {chainName}</h3>
                  <p className="own-trust__text">
                    Ownership of this edition is recorded on the {chainLabel} blockchain,
                    so anyone can check who holds it without taking our word for it.
                  </p>
                </>
              ) : (
                <>
                  <h3 className="own-trust__title">Recorded on Controlled Motives</h3>
                  <p className="own-trust__text">
                    Your purchase is recorded against your account, so the sale is on
                    file and tied to you.
                  </p>
                </>
              )}
            </div>

            {hasPipeline && (
              <div className="own-trust__card">
                <div className="own-trust__num">03</div>
                <h3 className="own-trust__title">Checked before it was listed</h3>
                <p className="own-trust__text">
                  The image passes through our processing pipeline before it appears
                  for sale.
                </p>
              </div>
            )}
          </div>
        </div>
      </section>


      {/* ── Provenance record ── */}
      <section className="own-record">
        <div className="own-section__inner own-record__inner">
          <div className="own-record__intro">
            <p className="own-eyebrow own-eyebrow--gold">The record</p>
            <h2 className="own-record__title">Provenance record</h2>
            <p className="own-record__copy">
              The facts about this piece, in one place.
              {onChain ? ' Anything you read here can be matched against the chain itself.' : ''}
            </p>

            {explorer && (
              <a
                href={explorer}
                target="_blank"
                rel="noopener noreferrer"
                className="own-btn-outline"
              >
                View on explorer
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M7 17L17 7M8 7h9v9" />
                </svg>
              </a>
            )}
          </div>

          <div className="own-record__table">
            {recordRows.map((row) => (
              <div key={row.label} className="own-record__row">
                <span className="own-record__label">{row.label}</span>
                <span
                  className={[
                    'own-record__value',
                    row.display ? 'own-record__value--display' : '',
                    row.mono ? 'own-record__value--mono' : '',
                  ].join(' ')}
                  title={row.full || undefined}
                >
                  {row.dot && <span className="own-dot" style={{ background: row.dot }} />}
                  {row.value}
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>


      {/* ── Chain of custody ── */}
      <section className="own-custody">
        <div className="own-section__inner own-custody__inner">
          <div className="own-custody__intro">
            <p className="own-eyebrow">Chain of custody</p>
            <h2 className="own-section__title own-section__title--tight">
              The life of this piece, so far.
            </h2>
          </div>

          <ol className="own-timeline">
            {timeline.map((item) => (
              <li key={item.key} className="own-timeline__item">
                <span className="own-timeline__dot" style={{ background: item.dot }} />
                {item.when && <div className="own-timeline__when">{item.when}</div>}
                <div className="own-timeline__title">{item.title}</div>
                <p className="own-timeline__text">{item.text}</p>
              </li>
            ))}

            <li className="own-timeline__item own-timeline__item--next">
              <span className="own-timeline__dot own-timeline__dot--next" />
              <div className="own-timeline__when own-timeline__when--next">Next</div>
              <div className="own-timeline__title own-timeline__title--you">You</div>
              <p className="own-timeline__text">
                Your name goes on the record next to the date you took ownership.
              </p>
            </li>
          </ol>
        </div>
      </section>


      {/* ── What owning it gives you ── */}
      <section className="own-section">
        <div className="own-section__inner">
          <p className="own-eyebrow">What owning it gives you</p>
          <h2 className="own-section__title">More than an image. A place in its story.</h2>

          <div className="own-benefits">
            {benefits.map((item) => (
              <div key={item.key} className="own-benefits__item">
                <span className="own-benefits__icon">{item.icon}</span>
                <h3 className="own-benefits__title">{item.title}</h3>
                <p className="own-benefits__text">{item.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>


      {/* ── Closing call to action ── */}
      <section className="own-final">
        <div className="own-section__inner own-final__inner">
          <div className="own-final__copy">
            <h2 className="own-final__title">Ready to own {displayTitle}?</h2>
            <p className="own-final__sub">
              {canBuy
                ? 'Next: secure payment with UPI, card, netbanking or wallet.'
                : 'Browse the gallery for more pieces like this one.'}
            </p>
          </div>

          <div className="own-final__action">
            {priceText && (
              <div className="own-price own-price--dark">
                <span className="own-meta__label own-meta__label--dark">
                  {isSold ? 'Sold for' : 'Asking price'}
                </span>
                <span className="own-price__value">{priceText}</span>
              </div>
            )}
            <OwnCta {...ctaProps} />
          </div>
        </div>
      </section>
    </div>
  );
}


// Remount when the route changes so one piece's state never leaks into the next.
export default function OwnPage() {
  const { type, id } = useParams();
  return <OwnPageInner key={`${type}-${id}`} type={type} id={id} />;
}