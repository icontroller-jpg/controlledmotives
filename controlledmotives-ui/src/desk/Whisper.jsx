import { useState } from 'react';

import { desk } from './api';
import { ErrorNote, Field, day, useAction, useLoad } from './ui';

const KIND = { wtb: 'Want to buy', ats: 'Available to sell' };
const years = (p) => (p.year_from || p.year_to ? `${p.year_from || '…'}–${p.year_to || '…'}` : 'Any year');
const facts = (p) => [p.category, years(p), `${p.band} (USD)`, p.region === 'Undisclosed' ? null : p.region].filter(Boolean).join(' · ');

const Person = ({ who }) => (
  <p className="person"><strong>{who.full_name}</strong>, {who.firm} ({who.role.toLowerCase()}) · <a href={`mailto:${who.email}`}>{who.email}</a></p>
);

function Compose({ choices, onDone, onCancel }) {
  const [form, setForm] = useState({ kind: 'wtb', artist_name: '', category: 'painting', year_from: '', year_to: '', band: 'b2', region: 'undisclosed', note: '' });
  const { busy, error, run } = useAction();
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  const options = (list) => list.map(([v, l]) => <option key={v} value={v}>{l}</option>);
  return (
    <form className="panel grid" onSubmit={(e) => {
      e.preventDefault();
      run(async () => {
        await desk('whispers/', { method: 'POST', body: { ...form, year_from: form.year_from || null, year_to: form.year_to || null } });
        await onDone();
      });
    }}>
      <Field label="Request"><select {...bind('kind')}>{options(Object.entries(KIND))}</select></Field>
      <Field label="Artist"><input required maxLength={160} {...bind('artist_name')} /></Field>
      <Field label="Category"><select {...bind('category')}>{options(choices.categories)}</select></Field>
      <Field label="Value band (USD)"><select {...bind('band')}>{options(choices.bands)}</select></Field>
      <Field label="Year from"><input type="number" min="1000" max="2100" {...bind('year_from')} /></Field>
      <Field label="Year to"><input type="number" min="1000" max="2100" {...bind('year_to')} /></Field>
      <Field label="Region"><select {...bind('region')}>{options(choices.regions)}</select></Field>
      <Field label="Note" wide hint="Leave out titles, sizes, owners, places and names. A filter catches obvious contact details, but it cannot catch everything; anything you write may identify you.">
        <input maxLength={280} {...bind('note')} />
      </Field>
      <div className="wide actions">
        <button className="btn" disabled={busy}>Post anonymously for 30 days</button>
        <button type="button" className="linkish" onClick={onCancel}>Cancel</button>
        <ErrorNote>{error}</ErrorNote>
      </div>
    </form>
  );
}

function BoardRow({ post, matched, onChanged }) {
  const [asking, setAsking] = useState(false);
  const [message, setMessage] = useState('');
  const { busy, error, run } = useAction();
  return (
    <li className="whisper">
      <div className="whisper-head">
        <span className="tag">{KIND[post.kind]}</span>
        <span className="grow"><strong>{post.artist_name}</strong>{matched && <b className="match">Matches your post</b>}
          <small>{facts(post)}</small>{post.note && <small>{post.note}</small>}</span>
        {post.requested
          ? <span className="muted">Introduction {post.requested === 'pending' ? 'requested' : post.requested}</span>
          : !asking && <button className="btn quiet" onClick={() => setAsking(true)}>Request introduction</button>}
      </div>
      {asking && !post.requested && (
        <form className="ask" onSubmit={(e) => {
          e.preventDefault();
          run(async () => { await desk(`whispers/${post.id}/intro/`, { method: 'POST', body: { message } }); await onChanged(); });
        }}>
          <input required autoFocus maxLength={500} aria-label="Why this is relevant" placeholder="Why this is relevant, without identifying anyone" value={message} onChange={(e) => setMessage(e.target.value)} />
          <button className="btn" disabled={busy}>Send anonymously</button>
          <button type="button" className="linkish" onClick={() => setAsking(false)}>Cancel</button>
          <ErrorNote>{error}</ErrorNote>
        </form>
      )}
    </li>
  );
}

export default function Whisper() {
  const { data, error, loading, reload } = useLoad(() => desk('whispers/'), []);
  const [composing, setComposing] = useState(false);
  const [filter, setFilter] = useState('');
  const action = useAction();
  if (loading) return <p className="muted">Opening the board…</p>;
  if (!data) return <ErrorNote>{error}</ErrorNote>;
  const matched = new Set(data.mine.flatMap((p) => p.matches));
  const board = [...data.board].sort((a, b) => matched.has(b.id) - matched.has(a.id))
    .filter((p) => !filter || p.kind === filter);
  const act = (path) => action.run(async () => { await desk(path, { method: 'POST' }); await reload(); });

  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow">Verified members only</p><h1>Whisper</h1></div>
        {!composing && <button className="btn" onClick={() => setComposing(true)}>New anonymous post</button>}
      </header>
      <p className="lede">Other members cannot see who posted. Names are exchanged only when a request is accepted.
        This is not end-to-end encrypted: the platform operator can see authorship.</p>
      {composing && <Compose choices={data.choices} onCancel={() => setComposing(false)} onDone={async () => { setComposing(false); await reload(); }} />}
      <ErrorNote>{action.error || error}</ErrorNote>

      {data.mine.length > 0 && <>
        <h2>Your posts</h2>
        <ul className="rows plain">
          {data.mine.map((p) => (
            <li key={p.id} className="whisper">
              <div className="whisper-head">
                <span className="tag">{KIND[p.kind]}</span>
                <span className="grow"><strong>{p.artist_name}</strong><small>{facts(p)}</small>
                  <small>{p.matches.length} possible match{p.matches.length === 1 ? '' : 'es'} · closes {day(p.expires_at)}</small></span>
                <button className="linkish danger" onClick={() => window.confirm('Close this post? Pending requests will lapse.') && act(`whispers/${p.id}/close/`)}>Close</button>
              </div>
              {p.intros.map((i) => (
                <div className="enquiry" key={i.id}>
                  <div><strong>{i.status === 'pending' ? 'A verified member asks to be introduced' : `Introduction ${i.status}`}</strong>
                    <p>{i.message}</p>{i.counterparty && <Person who={i.counterparty} />}</div>
                  {i.status === 'pending' && <div className="actions">
                    <button className="btn" disabled={action.busy} onClick={() => window.confirm('Accept? Each of you will see the other’s name, firm and email.') && act(`intros/${i.id}/accept/`)}>Accept and reveal</button>
                    <button className="btn quiet" disabled={action.busy} onClick={() => act(`intros/${i.id}/decline/`)}>Decline</button>
                  </div>}
                </div>
              ))}
            </li>
          ))}
        </ul>
      </>}

      {data.connections.length > 0 && <>
        <h2>Introductions you received</h2>
        <ul className="rows plain">{data.connections.map((c) => (
          <li key={c.post.id} className="whisper"><strong>{c.post.artist_name}</strong> <span className="muted">{facts(c.post)}</span><Person who={c.counterparty} /></li>
        ))}</ul>
      </>}

      <div className="section-head"><h2>The board</h2>
        <select aria-label="Filter the board" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">All requests</option><option value="wtb">Want to buy</option><option value="ats">Available to sell</option>
        </select></div>
      {board.length === 0 && <div className="empty"><p>Nothing here yet. Post what you are looking for and matches will surface on Today.</p></div>}
      <ul className="rows plain">{board.map((p) => <BoardRow key={p.id} post={p} matched={matched.has(p.id)} onChanged={reload} />)}</ul>
    </section>
  );
}