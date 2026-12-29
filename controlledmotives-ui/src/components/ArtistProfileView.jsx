import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import './ArtistProfileView.css';

/* The collector's view of an artist. Sections appear only when the artist has the data for them,
   so a half-filled profile never shows placeholder text. */

const MAX_WORKS = 6;
const MAX_FILM_MB = 80;

const money = (v) => `$${parseFloat(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
const year = (iso) => (iso ? new Date(iso).getFullYear() : '');

/** The first sentence of the bio, when it is short enough to stand as the opening line. */
function openingLine(bio) {
  if (!bio) return '';
  const first = bio.trim().split(/(?<=[.!?])\s/)[0];
  return first.length <= 120 ? first.replace(/^["“]|["”]$/g, '') : '';
}

function priceLine(p) {
  if (p.sale_type === 'sold' || p.is_sold) return 'In a private collection';
  if (p.is_for_sale && p.price) return money(p.price);
  if (p.is_for_sale) return 'Price on request';
  return 'Not currently available';
}

function Work({ post }) {
  const img = (Array.isArray(post.images) && post.images[0]?.image_url) || post.image_url || post.image;
  const facts = [
    year(post.created_at),
    post.medium || post.art_type?.replace(/_/g, ' '),
    post.dimensions,
    post.edition_total > 1 ? `Edition of ${post.edition_total}` : 'Unique',
  ].filter(Boolean).join('. ');
  return (
    <article className="ap-work">
      <Link to={`/artwork/${post.id}`} className="ap-art" aria-label={post.title}>
        {img ? <img src={img} alt={post.title} loading="lazy" /> : <span className="ap-art empty" />}
      </Link>
      <div>
        <Link to={`/artwork/${post.id}`} className="ap-link"><h3>{post.title}</h3></Link>
        {facts && <p className="ap-muted">{facts}.</p>}
        {(post.caption || post.description) && <p>{post.caption || post.description}</p>}
        <p className="ap-muted">{priceLine(post)}</p>
      </div>
    </article>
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
    <section className="ap-story" id="studio">
      <div>
        <h2>In the studio</h2>
        {film ? (
          <video className="ap-film" controls playsInline preload="metadata" src={film.video_url}
            aria-label={film.caption || 'A film from the artist’s studio'} />
        ) : (
          <div className="ap-film ap-film--empty">No film yet</div>
        )}
      </div>
      <div style={{ alignSelf: 'end' }}>
        {film?.caption && <p>{film.caption}</p>}
        {isOwner && (
          <div className="ap-film-tools">
            {!film && <p className="ap-muted">A short film of hands, materials and surface works best, about 30 seconds. MP4, MOV or WebM, under {MAX_FILM_MB} MB. Only you see this box.</p>}
            {!film && (
              <label className="ap-field">Caption (optional)
                <input value={caption} maxLength={200} onChange={(e) => setCaption(e.target.value)} placeholder="One line about what we are watching" />
              </label>
            )}
            <input ref={input} type="file" accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.m4v,.webm" hidden onChange={pick} />
            <div className="ap-actions">
              <button type="button" className="ap-btn quiet" disabled={busy} onClick={() => input.current?.click()}>
                {busy ? 'Uploading…' : film ? 'Replace film' : 'Add a studio film'}
              </button>
              {film && <button type="button" className="ap-btn quiet" disabled={busy} onClick={remove}>Remove</button>}
            </div>
            {error && <p role="alert" className="ap-error">{error}</p>}
          </div>
        )}
      </div>
    </section>
  );
}

export default function ArtistProfileView({
  name, avatar, bio, medium, location, isVerified, joined, followersCount,
  works, following, followLoading, onFollow, isOwner, principles, record,
  film, onFilmSave, onFilmRemove,
}) {
  const quote = openingLine(bio);
  const story = (quote && bio.trim().startsWith(quote) ? bio.trim().slice(quote.length) : bio || '').trim();
  const paragraphs = story.split(/\n{2,}/).map((t) => t.trim()).filter(Boolean);
  const shown = works.slice(0, MAX_WORKS);
  const minted = works.filter((w) => w.mint_status === 'minted').length;
  const facts = [
    joined && { k: String(year(joined)), v: 'Joined the platform' },
    isVerified && { k: 'Identity', v: 'Verified by the platform' },
    works.length > 0 && { k: 'Works', v: `${works.length} recorded${minted ? `, ${minted} minted on-chain` : ''}` },
    ...(record || []),
  ].filter(Boolean);

  return (
    <div className="ap page-enter">
      {isOwner && (
        <div className="ap-owner" role="region" aria-label="Your profile controls">
          <span>This is how collectors see your page.</span>
          <nav>
            <Link className="ap-btn quiet" to="/profile">Your studio</Link>
            <Link className="ap-btn quiet" to="/profile/edit">Edit profile</Link>
            <Link className="ap-btn quiet" to="/wallet">Wallet &amp; payouts</Link>
          </nav>
        </div>
      )}
      <main className="ap-main">
        <header className="ap-hero">
          <div className="ap-portrait">
            {avatar ? <img src={avatar} alt={`Portrait of ${name}`} /> : <span aria-hidden="true">{name.charAt(0).toUpperCase()}</span>}
          </div>
          <div>
            <h1>{name}</h1>
            <p className="ap-muted">
              {[medium && medium.charAt(0).toUpperCase() + medium.slice(1), location && `working in ${location}`].filter(Boolean).join(', ')}
              {isVerified && <>{(medium || location) ? '. ' : ''}<span className="ap-verified">Identity verified by the platform</span></>}
            </p>
            {quote && <p className="ap-big">“{quote}”</p>}
            <div className="ap-actions">
              {shown.length > 0 && <a className="ap-btn" href="#works">View selected works</a>}
              {!isOwner && (
                <button type="button" className="ap-btn quiet" onClick={onFollow} disabled={followLoading}>
                  {followLoading ? '…' : following ? 'Following' : 'Follow'}
                </button>
              )}
              <button type="button" className="ap-btn quiet" onClick={() => navigator.clipboard?.writeText(window.location.href)}>Share</button>
            </div>
          </div>
        </header>

        {principles?.length > 0 && (
          <section>
            <h2>What I stand for</h2>
            <div className="ap-three">
              {principles.slice(0, 3).map((p) => <div key={p.title}><h3>{p.title}</h3><p>{p.text}</p></div>)}
            </div>
          </section>
        )}

        {paragraphs.length > 0 && (
          <section className="ap-story">
            <div>
              <h2>The story</h2>
              {paragraphs.map((t, i) => <p key={i}>{t}</p>)}
            </div>
          </section>
        )}

        <section id="works">
          <h2>Selected works</h2>
          {shown.length > 0
            ? shown.map((p) => <Work key={p.id} post={p} />)
            : <p className="ap-muted">No works have been shared yet.</p>}
          {works.length > MAX_WORKS && <p className="ap-muted ap-more">Showing {MAX_WORKS} of {works.length} works.</p>}
        </section>

        <StudioFilm key={film?.uploaded_at || 'none'} film={film} isOwner={isOwner} onSave={onFilmSave} onRemove={onFilmRemove} />

        {facts.length > 0 && (
          <section>
            <h2>The record</h2>
            <dl>{facts.map((f) => <div key={f.k + f.v}><dt>{f.k}</dt><dd>{f.v}</dd></div>)}</dl>
            {followersCount > 0 && <p className="ap-muted" style={{ marginTop: 18 }}>{followersCount} collectors follow this artist.</p>}
          </section>
        )}
      </main>
    </div>
  );
}