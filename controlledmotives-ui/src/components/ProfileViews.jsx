import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Modal } from './CollectorCard';
import { GalleryArtistsTab } from './GalleryArtists';
import './GalleryArtists.css';
import './ProfileViews.css';

/* One visual language for all three account types, on the public page and on the owner's own page.
   It follows the home page: dark rooms, ivory and stone bands, one warm light, very little text.
   Sections appear only when there is data for them, so a half-filled profile never shows placeholders.
   `isOwner` adds the owner's controls; visitors never see them. */

const MAX_WORKS = 6;
const MAX_FILM_MB = 80;

const money = (v) => `$${parseFloat(v || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
const year = (iso) => (iso ? new Date(iso).getFullYear() : '');
const cap = (t) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : '');

/** The first sentence of the bio, when it is short enough to stand as the opening line. */
function openingLine(bio) {
  if (!bio) return '';
  const first = bio.trim().split(/(?<=[.!?])\s/)[0];
  return first.length <= 120 ? first.replace(/^["“]|["”]$/g, '') : '';
}

function splitBio(bio) {
  const quote = openingLine(bio);
  const rest = (quote && bio.trim().startsWith(quote) ? bio.trim().slice(quote.length) : bio || '').trim();
  return { quote, paragraphs: rest.split(/\n{2,}/).map((t) => t.trim()).filter(Boolean) };
}

function priceLine(p) {
  if (p.sale_type === 'sold' || p.is_sold) return 'In a private collection';
  if (p.is_for_sale && p.price) return money(p.price);
  if (p.is_for_sale) return 'Price on request';
  return 'Not currently available';
}

const imagesOf = (p) => {
  if (Array.isArray(p.images) && p.images.length) {
    return p.images.slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0)).map((i) => i.image_url).filter(Boolean);
  }
  const one = p.image_url || p.image;
  return one ? [one] : [];
};

/** Opens the existing artwork viewer (purchase, share, owner delete) over the page. */
function useViewer() {
  const [open, setOpen] = useState(null);
  const viewer = open && (
    <Modal artwork={open.art} allImages={imagesOf(open.art)} contentType={open.type} onClose={() => setOpen(null)} onDeleted={() => setOpen(null)} />
  );
  const asArtwork = (p) => ({
    ...p,
    artist: p.user?.username || p.artist,
    description: p.caption || p.description,
    mint_date: p.created_at,
  });
  // Your own uploads are 'post' records; saved items come from the catalogue, so they are 'artwork'.
  return { show: (p, type = 'post') => setOpen({ art: asArtwork(p), type }), viewer };
}

/** Quietly brings each section in as it is reached. Does nothing for people who ask for less motion. */
function usePage() {
  const root = useRef(null);
  useEffect(() => {
    const el = root.current;
    if (!el || typeof IntersectionObserver === 'undefined' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    el.classList.add('ap-js');
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
    }), { threshold: 0.12 });
    el.querySelectorAll('.ap-rise').forEach((n) => io.observe(n));
    return () => io.disconnect();
  });
  return root;
}

function Band({ tone, id, children, rise = true }) {
  return (
    <section className={`ap-band ap-${tone}`} id={id}>
      <div className={`ap-wrap${rise ? ' ap-rise' : ''}`}>{children}</div>
    </section>
  );
}

/** The owner's controls. A slim bar on wide screens; on phones a menu button opens a drawer from the left. */
/** The owner's controls. On a wide screen they sit in a slim bar; on a phone the bar holds a menu button
 *  and the links open in a side drawer from the left. */
function OwnerBar({ items }) {
  const [open, setOpen] = useState(false);
  const closeBtn = useRef(null);
  const menuBtn = useRef(null);
  const close = () => { setOpen(false); menuBtn.current?.focus(); };

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeBtn.current?.focus();
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = prev; };
  }, [open]);

  return (
    <div className="ap-owner" role="region" aria-label="Your profile controls">
      <button ref={menuBtn} type="button" className="ap-burger" aria-label="Open menu" aria-expanded={open} aria-controls="ap-drawer" onClick={() => setOpen(true)}>
        <span /><span /><span />
      </button>
      <span className="ap-owner-title">Your page</span>
      <span className="ap-owner-hint">Your page, as others see it. Only you see this bar.</span>
      <nav className="ap-owner-nav" aria-label="Your page">
        {items.map((i) => <Link key={i.to} className="ap-link" to={i.to}>{i.label}</Link>)}
      </nav>
      {open && (
        <>
          <div className="ap-scrim" onClick={close} />
          <aside id="ap-drawer" className="ap-drawer" role="dialog" aria-modal="true" aria-label="Your page menu">
            <div className="ap-drawer-head">
              <p className="ap-label" style={{ margin: 0 }}>Your page</p>
              <button ref={closeBtn} type="button" className="ap-x" aria-label="Close menu" onClick={close}>×</button>
            </div>
            <nav className="ap-drawer-nav">
              {items.map((i) => <Link key={i.to} to={i.to} onClick={() => setOpen(false)}>{i.label}</Link>)}
            </nav>
            <p className="ap-drawer-foot">This is how others see your page. Only you see this menu.</p>
          </aside>
        </>
      )}
    </div>
  );
}

/* The drawn room used when there is no photograph yet: a dark wall and one shaft of light. */
function Fallback() {
  return (
    <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <defs>
        <linearGradient id="pfW" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1b1815" /><stop offset=".75" stopColor="#3a332b" /><stop offset="1" stopColor="#262019" /></linearGradient>
        <linearGradient id="pfS" x1="0" y1="0" x2=".5" y2="1"><stop offset="0" stopColor="#f6e2b4" stopOpacity=".5" /><stop offset="1" stopColor="#f6e2b4" stopOpacity=".05" /></linearGradient>
        <filter id="pfB"><feGaussianBlur stdDeviation="16" /></filter>
      </defs>
      <rect width="1600" height="900" fill="url(#pfW)" />
      <polygon points="900,-10 1100,-10 1300,900 760,900" fill="url(#pfS)" filter="url(#pfB)" />
    </svg>
  );
}

function Hero({ photo, name, eyebrow, quote, children }) {
  // Like the home page's viewing room: the light follows the visitor across the dark.
  const [lamp, setLamp] = useState(null);
  const lx = lamp ? `${lamp.x}px` : '68%';
  const ly = lamp ? `${lamp.y}px` : '42%';
  const track = (x, y, el) => { const r = el.getBoundingClientRect(); setLamp({ x: Math.round(x - r.left), y: Math.round(y - r.top) }); };
  return (
    <header
      className="ap-hero"
      onMouseMove={(e) => track(e.clientX, e.clientY, e.currentTarget)}
      onTouchMove={(e) => { const t = e.touches[0]; if (t) track(t.clientX, t.clientY, e.currentTarget); }}
      onMouseLeave={() => setLamp(null)}
      onTouchEnd={() => setLamp(null)}
    >
      <div className="ap-hero-scene">{photo ? <img src={photo} alt={`Portrait of ${name}`} /> : <Fallback />}</div>
      <div className="ap-hero-shade" />
      <div className="ap-lantern" style={{ background: `radial-gradient(circle 320px at ${lx} ${ly}, rgba(7,6,5,0) 0%, rgba(7,6,5,.3) 45%, rgba(7,6,5,.72) 100%)` }} />
      <div className="ap-hero-copy">
        {eyebrow && <p className="ap-eyebrow">{eyebrow}</p>}
        <h1>{name}</h1>
        {quote && <p className="ap-quote">“{quote}”</p>}
        <div className="ap-actions">{children}</div>
      </div>
    </header>
  );
}

function Actions({ isOwner, following, followLoading, onFollow }) {
  return (
    <>
      {!isOwner && (
        <button type="button" className="ap-btn" onClick={onFollow} disabled={followLoading}>
          {followLoading ? '…' : following ? 'Following' : 'Follow'}
        </button>
      )}
      <button type="button" className="ap-link" onClick={() => navigator.clipboard?.writeText(window.location.href)}>Share</button>
    </>
  );
}

function Record({ facts, note }) {
  if (!facts.length) return null;
  return (
    <Band tone="stone">
      <p className="ap-label">The record</p>
      <dl>{facts.map((f) => <div key={f.k + f.v}><dt>{f.k}</dt><dd>{f.v}</dd></div>)}</dl>
      {note && <p className="ap-note">{note}</p>}
    </Band>
  );
}

function Story({ paragraphs }) {
  if (!paragraphs.length) return null;
  return (
    <Band tone="ivory">
      <p className="ap-label">The story</p>
      <div className="ap-prose">{paragraphs.map((t, i) => <p key={i}>{t}</p>)}</div>
    </Band>
  );
}

/** A wall of works (exhibitions, a collection, saved items). Each opens the artwork viewer. */
function Grid({ items, onOpen, sub }) {
  return (
    <div className="ap-grid">
      {items.map((p, i) => {
        const img = imagesOf(p)[0];
        return (
          <button type="button" className="ap-fig" key={p.id ?? p.artwork_id ?? i} onClick={() => onOpen(p)} aria-label={`Open ${p.title}`}>
            <span className="ap-fig-img">{img ? <img src={img} alt="" loading="lazy" /> : null}</span>
            <span className="ap-fig-title">{p.title}</span>
            <span className="ap-fig-sub">{sub(p)}</span>
          </button>
        );
      })}
    </div>
  );
}

function Saved({ items, onOpen }) {
  if (!items?.length) return null;
  return (
    <Band tone="charcoal">
      <p className="ap-label">Saved</p>
      <p className="ap-note" style={{ marginBottom: 40 }}>Works you bookmarked. Only you see this.</p>
      <Grid items={items.map((i) => i.artwork_data || i)} onOpen={(p) => onOpen(p, 'artwork')} sub={(p) => p.artist?.username || p.artist || p.user?.username || ''} />
    </Band>
  );
}

function More({ all, setAll, total, noun }) {
  return (
    <p className="ap-more">
      <button type="button" className="ap-link" onClick={() => setAll((v) => !v)}>{all ? 'Show fewer' : `Show all ${total} ${noun}`}</button>
    </p>
  );
}

/** "In the studio": the artist's own short film. Visitors see it only when it exists;
 *  the artist also gets add, replace and remove here. */
function StudioFilm({ film, isOwner, onSave, onRemove }) {
  const input = useRef(null);
  const [caption, setCaption] = useState(film?.caption || '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (!film && !isOwner) return null;

  const pick = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > MAX_FILM_MB * 1024 * 1024) { setError(`That file is over ${MAX_FILM_MB} MB. Export a shorter or lighter version.`); return; }
    setBusy(true); setError('');
    try { await onSave(file, caption); } catch (err) { setError(err.message); } finally { setBusy(false); }
  };
  const remove = async () => {
    if (!window.confirm('Remove your studio film?')) return;
    setBusy(true); setError('');
    try { await onRemove(); setCaption(''); } catch (err) { setError(err.message); } finally { setBusy(false); }
  };

  return (
    <Band tone="black" id="studio">
      <p className="ap-label">In the studio</p>
      {film ? (
        <video className="ap-film" controls playsInline preload="metadata" src={film.video_url}
          aria-label={film.caption || 'A film from the artist’s studio'} />
      ) : (
        <div className="ap-film ap-film--empty">No film yet</div>
      )}
      {film?.caption && <p className="ap-caption">{film.caption}</p>}
      {isOwner && (
        <div className="ap-film-tools">
          {!film && <p className="ap-note">A short film of hands, materials and surface works best, about 30 seconds. MP4, MOV or WebM, under {MAX_FILM_MB} MB. Only you see this box.</p>}
          {!film && (
            <label className="ap-field">Caption (optional)
              <input value={caption} maxLength={200} onChange={(e) => setCaption(e.target.value)} placeholder="One line about what we are watching" />
            </label>
          )}
          <input ref={input} type="file" accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.m4v,.webm" hidden onChange={pick} />
          <div className="ap-actions">
            <button type="button" className="ap-btn" disabled={busy} onClick={() => input.current?.click()}>
              {busy ? 'Uploading…' : film ? 'Replace film' : 'Add a studio film'}
            </button>
            {film && <button type="button" className="ap-link" disabled={busy} onClick={remove}>Remove</button>}
          </div>
          {error && <p role="alert" className="ap-error">{error}</p>}
        </div>
      )}
    </Band>
  );
}

/* ═════════════ Artist ═════════════ */
export function ArtistProfileView({
  name, avatar, bio, medium, location, isVerified, joined, followersCount,
  works, following, followLoading, onFollow, isOwner, principles, record,
  film, onFilmSave, onFilmRemove, saved, invitations,
}) {
  const [all, setAll] = useState(false);
  const { show, viewer } = useViewer();
  const root = usePage();
  const { quote, paragraphs } = splitBio(bio);
  const shown = all ? works : works.slice(0, MAX_WORKS);
  const minted = works.filter((w) => w.mint_status === 'minted').length;
  const facts = [
    joined && { k: String(year(joined)), v: 'Joined the platform' },
    isVerified && { k: 'Identity', v: 'Verified by the platform' },
    works.length > 0 && { k: 'Works', v: `${works.length} recorded${minted ? `, ${minted} minted on-chain` : ''}` },
    ...(record || []),
  ].filter(Boolean);
  const eyebrow = [cap(medium), location].filter(Boolean).join('  ·  ');

  return (
    <div className="ap" ref={root}>
      {isOwner && (
        <OwnerBar items={[{ to: '/upload', label: 'Add a work' }, { to: '/profile/edit', label: 'Edit profile' }, { to: '/wallet', label: 'Wallet & payouts' }]} />
      )}
      <Hero photo={avatar} name={name} quote={quote} eyebrow={eyebrow ? `${eyebrow}${isVerified ? '  ·  Verified' : ''}` : (isVerified ? 'Verified' : '')}>
        {works.length > 0 && <a className="ap-btn" href="#works">View the work</a>}
        <Actions isOwner={isOwner} following={following} followLoading={followLoading} onFollow={onFollow} />
      </Hero>

      {principles?.length > 0 && (
        <Band tone="ivory">
          <p className="ap-label">What I stand for</p>
          <div className="ap-three">{principles.slice(0, 3).map((p) => <div key={p.title}><h3>{p.title}</h3><p>{p.text}</p></div>)}</div>
        </Band>
      )}

      <Story paragraphs={paragraphs} />

      <Band tone="charcoal" id="works" rise={false}>
        <p className="ap-label ap-rise">Selected work</p>
        {shown.length > 0
          ? shown.map((p) => <Work key={p.id} post={p} onOpen={show} />)
          : <p className="ap-note">{isOwner ? 'Nothing shared yet. Use “Add a work” above.' : 'No works have been shared yet.'}</p>}
        {works.length > MAX_WORKS && <More all={all} setAll={setAll} total={works.length} noun="works" />}
      </Band>

      <StudioFilm key={film?.uploaded_at || 'none'} film={film} isOwner={isOwner} onSave={onFilmSave} onRemove={onFilmRemove} />

      {isOwner && invitations && (
        <Band tone="ivory" rise={false}><p className="ap-label">Invitations</p><div className="ap-ga">{invitations}</div></Band>
      )}
      {isOwner && <Saved items={saved} onOpen={show} />}

      <Record facts={facts} note={followersCount > 0 ? `${followersCount} collectors follow this artist.` : ''} />
      {viewer}
    </div>
  );
}

function Work({ post, onOpen }) {
  const img = imagesOf(post)[0];
  const facts = [
    year(post.created_at),
    post.medium || post.art_type?.replace(/_/g, ' '),
    post.dimensions,
    post.edition_total > 1 ? `Edition of ${post.edition_total}` : 'Unique',
  ].filter(Boolean).join('  ·  ');
  return (
    <article className="ap-work ap-rise">
      <button type="button" className="ap-art" onClick={() => onOpen(post)} aria-label={`Open ${post.title}`}>
        {img ? <img src={img} alt={post.title} loading="lazy" /> : <span className="ap-art-empty" />}
      </button>
      <div className="ap-plaque">
        <h3>{post.title}</h3>
        {facts && <p className="ap-facts">{facts}</p>}
        {(post.caption || post.description) && <p className="ap-desc">{post.caption || post.description}</p>}
        <p className="ap-price">{priceLine(post)}</p>
      </div>
    </article>
  );
}

/* ═════════════ Gallery ═════════════ */
export function GalleryProfileView({
  name, avatar, bio, city, category, isVerified, joined, followersCount, artistsCount,
  exhibitions, currentExhibition, galleryId, following, followLoading, onFollow, isOwner, saved,
}) {
  const [all, setAll] = useState(false);
  const { show, viewer } = useViewer();
  const root = usePage();
  const { quote, paragraphs } = splitBio(bio);
  const shown = all ? exhibitions : exhibitions.slice(0, 9);
  const facts = [
    joined && { k: String(year(joined)), v: 'Joined the platform' },
    isVerified && { k: 'Gallery', v: 'Verified by the platform' },
    { k: 'Exhibitions', v: String(exhibitions.length) },
    artistsCount > 0 && { k: 'Artists', v: `${artistsCount} represented` },
  ].filter(Boolean);
  const eyebrow = [category, city].filter(Boolean).join('  ·  ');

  return (
    <div className="ap" ref={root}>
      {isOwner && (
        <OwnerBar items={[{ to: '/upload', label: 'Add exhibition' }, { to: '/profile/edit', label: 'Edit profile' }, { to: '/wallet', label: 'Wallet & payouts' }]} />
      )}
      <Hero photo={avatar} name={name} quote={quote} eyebrow={eyebrow ? `${eyebrow}${isVerified ? '  ·  Verified gallery' : ''}` : (isVerified ? 'Verified gallery' : '')}>
        <a className="ap-btn" href="#exhibitions">View exhibitions</a>
        <Actions isOwner={isOwner} following={following} followLoading={followLoading} onFollow={onFollow} />
      </Hero>

      {currentExhibition?.title && (
        <Band tone="ivory">
          <p className="ap-label">Now showing</p>
          <h2 className="ap-big">{currentExhibition.title}</h2>
          {currentExhibition.dates && <p className="ap-note">{currentExhibition.dates}</p>}
        </Band>
      )}

      <Story paragraphs={paragraphs} />

      <Band tone="charcoal" id="exhibitions">
        <p className="ap-label">Exhibitions</p>
        {shown.length > 0
          ? <Grid items={shown} onOpen={show} sub={(p) => [year(p.created_at), priceLine(p)].filter(Boolean).join('  ·  ')} />
          : <p className="ap-note">{isOwner ? 'No exhibitions yet. Use “Add exhibition” above.' : 'This gallery has not opened an exhibition yet.'}</p>}
        {exhibitions.length > 9 && <More all={all} setAll={setAll} total={exhibitions.length} noun="exhibitions" />}
      </Band>

      {galleryId && (
        <Band tone="ivory" rise={false}>
          <p className="ap-label">Artists</p>
          <div className="ap-ga"><GalleryArtistsTab isOwner={!!isOwner} galleryId={galleryId} /></div>
        </Band>
      )}

      {isOwner && <Saved items={saved} onOpen={show} />}

      <Record facts={facts} note={followersCount > 0 ? `${followersCount} collectors follow this gallery.` : ''} />
      {viewer}
    </div>
  );
}

/* ═════════════ Collector ═════════════ */
export function CollectorProfileView({
  name, avatar, bio, isVerified, joined, followersCount, followingCount,
  collection, followingArtists, totalInvested, following, followLoading, onFollow, isOwner, saved, onOpenArtist,
}) {
  const [all, setAll] = useState(false);
  const { show, viewer } = useViewer();
  const root = usePage();
  const { quote, paragraphs } = splitBio(bio);
  const shown = all ? collection : collection.slice(0, 9);
  const facts = [
    joined && { k: String(year(joined)), v: 'Joined the platform' },
    isVerified && { k: 'Identity', v: 'Verified by the platform' },
    { k: 'Collection', v: `${collection.length} ${collection.length === 1 ? 'work' : 'works'}` },
    collection.length > 0 && { k: 'Invested', v: money(totalInvested) },
  ].filter(Boolean);

  return (
    <div className="ap" ref={root}>
      {isOwner && (
        <OwnerBar items={[{ to: '/gallery', label: 'Browse the gallery' }, { to: '/profile/edit', label: 'Edit profile' }, { to: '/wallet', label: 'Wallet' }]} />
      )}
      <Hero photo={avatar} name={name} quote={quote} eyebrow={`Collector${isVerified ? '  ·  Verified' : ''}`}>
        {collection.length > 0 && <a className="ap-btn" href="#collection">View the collection</a>}
        <Actions isOwner={isOwner} following={following} followLoading={followLoading} onFollow={onFollow} />
      </Hero>

      <Story paragraphs={paragraphs} />

      <Band tone="charcoal" id="collection">
        <p className="ap-label">The collection</p>
        {shown.length > 0
          ? <Grid items={shown} onOpen={show} sub={(p) => p.artist?.username || p.artist || p.user?.username || ''} />
          : <p className="ap-note">{isOwner ? 'Works you buy will appear here.' : 'No works acquired yet.'}</p>}
        {collection.length > 9 && <More all={all} setAll={setAll} total={collection.length} noun="works" />}
      </Band>

      {followingArtists.length > 0 && (
        <Band tone="ivory">
          <p className="ap-label">Following</p>
          <dl>
            {followingArtists.map((a, i) => {
              const un = a.user?.username ?? a.username;
              const label = a.user?.first_name || un || 'Artist';
              return (
                <div key={a.id ?? i}>
                  <dt>{a.category || 'Artist'}</dt>
                  <dd>{un ? <button type="button" className="ap-textlink" onClick={() => onOpenArtist?.(un)}>{label}</button> : label}</dd>
                </div>
              );
            })}
          </dl>
        </Band>
      )}

      {isOwner && <Saved items={saved} onOpen={show} />}

      <Record facts={facts} note={[followersCount > 0 && `${followersCount} followers`, followingCount > 0 && `following ${followingCount}`].filter(Boolean).join('. ')} />
      {viewer}
    </div>
  );
}

export default ArtistProfileView;