import { useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';

import { desk } from './api';
import { CopyButton, ErrorNote, Field, day, duration, roomUrl, useAction, useLoad, when } from './ui';

const DEFAULT_TERMS = `This room and everything in it are confidential and prepared for you alone.

By entering, you agree not to share the link, passphrase, images, prices, ownership details or the availability of any work with anyone other than your professional advisers, without your advisor's written consent.

Nothing here is an offer capable of acceptance. All works are subject to availability and to your own due diligence.`;

export function RoomList() {
  const { data, error, loading } = useLoad(() => desk('rooms/'), []);
  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow">Private presentations</p><h1>Viewing rooms</h1></div>
        <Link className="btn" to="/desk/rooms/new">New viewing room</Link>
      </header>
      <ErrorNote>{error}</ErrorNote>
      {loading && <p className="muted">Loading…</p>}
      {data?.length === 0 && <div className="empty"><p>No rooms yet. Each recipient gets a personal link and passphrase, so you can see who looked at what.</p></div>}
      <ul className="rows">
        {data?.map((r) => (
          <li key={r.id}><Link to={`/desk/rooms/${r.id}`}>
            <span className={`tag state-${r.state}`}>{r.state}</span>
            <span className="grow"><strong>{r.title}</strong><small>{r.work_count} work{r.work_count === 1 ? '' : 's'} · {r.recipient_count} recipient{r.recipient_count === 1 ? '' : 's'}</small></span>
            <time>{r.state === 'live' ? `Until ${day(r.expires_at)}` : ''}</time>
          </Link></li>
        ))}
      </ul>
    </section>
  );
}

export function NewRoom({ member }) {
  const works = useLoad(() => desk('works/'), []);
  const navigate = useNavigate();
  const [form, setForm] = useState({ title: '', note: '', nda_text: DEFAULT_TERMS, days: 14, allow_dossier: false, recipients: '' });
  const [picked, setPicked] = useState([]); // order of selection is order of presentation
  const { busy, error, run } = useAction();
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const names = form.recipients.split('\n').map((s) => s.trim()).filter(Boolean);

  const toggle = (w) => setPicked(picked.some((p) => p.work === w.id)
    ? picked.filter((p) => p.work !== w.id)
    : [...picked, { work: w.id, price_mode: 'on_request', price_amount: w.price_amount || '', price_currency: w.price_currency }]);
  const update = (id, patch) => setPicked(picked.map((p) => (p.work === id ? { ...p, ...patch } : p)));

  const submit = (e) => {
    e.preventDefault();
    run(async () => {
      if (!picked.length) throw new Error('Choose at least one work.');
      if (!names.length) throw new Error('Name at least one recipient.');
      const res = await desk('rooms/', { method: 'POST', body: {
        ...form, days: Number(form.days), recipients: names,
        items: picked.map((p) => ({ ...p, price_amount: p.price_mode === 'shown' && p.price_amount !== '' ? p.price_amount : null })),
      } });
      navigate(`/desk/rooms/${res.id}`, { state: { invites: res.invites } });
    });
  };

  return (
    <section className="narrow">
      <header className="page-head"><div><p className="eyebrow"><Link to="/desk/rooms">Viewing rooms</Link></p><h1>New viewing room</h1></div></header>
      <form onSubmit={submit}>
        <fieldset><legend>1 · Choose works</legend>
          <ErrorNote>{works.error}</ErrorNote>
          {works.data?.length === 0 && <p>You have no works yet. <Link to="/desk/works/new">Record one first.</Link></p>}
          <ul className="picker">
            {works.data?.map((w) => {
              const p = picked.find((x) => x.work === w.id);
              return (
                <li key={w.id} className={p ? 'on' : ''}>
                  <label><input type="checkbox" checked={!!p} onChange={() => toggle(w)} />
                    <span><strong>{w.artist_name}</strong> <em>{w.title}</em>
                      {w.readiness.missing.length > 0 && <small className="warn">Missing: {w.readiness.missing.join(', ').toLowerCase()}</small>}</span></label>
                  {p && <div className="price-line">
                    <select aria-label={`Price display for ${w.title}`} value={p.price_mode} onChange={(e) => update(w.id, { price_mode: e.target.value })}>
                      <option value="on_request">Price on request</option>
                      <option value="hidden">No price line</option>
                      <option value="shown">Show a price to this room</option>
                    </select>
                    {p.price_mode === 'shown' && <>
                      <input className="cur" aria-label="Currency" maxLength={3} value={p.price_currency} onChange={(e) => update(w.id, { price_currency: e.target.value })} />
                      <input type="number" min="0" required aria-label="Price" placeholder="Amount" value={p.price_amount} onChange={(e) => update(w.id, { price_amount: e.target.value })} />
                    </>}
                  </div>}
                </li>
              );
            })}
          </ul>
        </fieldset>
        <fieldset className="grid"><legend>2 · Frame it</legend>
          <Field label="Room title" hint="The client sees this." wide><input required maxLength={160} value={form.title} onChange={set('title')} /></Field>
          <Field label="A note from you" wide><textarea rows={3} maxLength={2000} value={form.note} onChange={set('note')} /></Field>
          <Field label="Confidentiality terms" hint="Accepted by typed name on every visit. This is a starting draft: have your counsel approve your wording." wide>
            <textarea rows={9} required minLength={40} value={form.nda_text} onChange={set('nda_text')} />
          </Field>
        </fieldset>
        <fieldset className="grid"><legend>3 · Control access</legend>
          <Field label="Recipients, one per line" hint="Only you and that person see this label. It watermarks their images." wide>
            <textarea rows={3} required value={form.recipients} onChange={set('recipients')} placeholder={'R. Family Office\nM. Laurent'} />
          </Field>
          <Field label="Closes after">
            <select value={form.days} onChange={set('days')}>{[3, 7, 14, 30, 60, 90].map((d) => <option key={d} value={d}>{d} days</option>)}</select>
          </Field>
          <label className="check"><input type="checkbox" checked={form.allow_dossier} onChange={(e) => setForm({ ...form, allow_dossier: e.target.checked })} />
            <span>Let recipients download dossiers (watermarked, but a file can travel)</span></label>
        </fieldset>
        <p className="muted">Presented as {member.brand_name || member.firm}. <Link to="/desk/account">Change house style</Link></p>
        <ErrorNote>{error}</ErrorNote>
        <button className="btn" disabled={busy}>{busy ? 'Preparing room…' : `Create room${names.length ? ` and ${names.length} invitation${names.length > 1 ? 's' : ''}` : ''}`}</button>
      </form>
    </section>
  );
}

function Invitations({ invites, title, onDone }) {
  return (
    <div className="invites" role="region" aria-label="New invitations">
      <h2>Send these now</h2>
      <p><strong>Passphrases are shown only once.</strong> Send the link and the passphrase by different channels, such as email for one and a message or call for the other.</p>
      {invites.map((i) => (
        <div className="invite" key={i.id}>
          <strong>{i.label}</strong>
          <code>{i.passphrase}</code>
          <div className="actions">
            <CopyButton text={`A private viewing has been prepared for you: “${title}”.\n${roomUrl(i.link_token)}\nI will send your passphrase separately.`}>Copy link message</CopyButton>
            <CopyButton text={i.passphrase}>Copy passphrase</CopyButton>
          </div>
        </div>
      ))}
      <button className="btn quiet" onClick={onDone}>I have sent or saved them</button>
    </div>
  );
}

function RecipientCard({ r, items, live, onAction, busy }) {
  const top = Math.max(1, ...Object.values(r.seconds_by_item));
  const open = r.enquiries.filter((e) => !e.handled);
  const name = (id) => items.find((i) => i.id === id)?.title || 'a work';
  return (
    <article className="recipient">
      <header>
        <div><h3>{r.label}</h3>
          <small>{r.revoked ? 'Access revoked' : r.opens ? `Last seen ${when(r.last_seen)}` : 'Not opened yet'}
            {r.accepted_by.length > 0 && ` · Terms accepted as “${r.accepted_by.join('”, “')}”`}</small></div>
        <div className="actions">
          {!r.revoked && live && <>
            <CopyButton text={roomUrl(r.link_token)}>Copy link</CopyButton>
            <button className="linkish" disabled={busy} onClick={() => window.confirm(`Issue a new link and passphrase for ${r.label}? The old ones stop working at once.`) && onAction(`recipients/${r.id}/reset/`, true)}>New passphrase</button>
          </>}
          {!r.revoked && <button className="linkish danger" disabled={busy} onClick={() => window.confirm(`Revoke ${r.label}’s access now?`) && onAction(`recipients/${r.id}/revoke/`)}>Revoke</button>}
        </div>
      </header>
      <dl className="figures small">
        <div><dt>Visits</dt><dd>{r.opens}</dd></div>
        <div><dt>Time on works</dt><dd>{duration(r.total_seconds)}</dd></div>
        <div><dt>Browsers</dt><dd>{r.browsers}</dd></div>
        <div><dt>Downloads</dt><dd>{r.downloads}</dd></div>
      </dl>
      {r.browsers > 1 && <p className="notice">Opened in more than one browser. This may be a second device, a private window, or a shared link.</p>}
      {r.failed_passphrases > 0 && <p className="muted">{r.failed_passphrases} incorrect passphrase attempt{r.failed_passphrases > 1 ? 's' : ''}.</p>}
      {open.map((e) => (
        <div className="enquiry" key={e.id}>
          <div><strong>Asked about {name(e.item)}</strong><p>{e.message || 'No message left.'}</p><small>{when(e.at)}</small></div>
          <button className="btn quiet" disabled={busy} onClick={() => onAction(`enquiries/${e.id}/handled/`)}>Mark answered</button>
        </div>
      ))}
      <table>
        <caption className="sr">Viewing time by work for {r.label}</caption>
        <tbody>
          {items.map((i) => {
            const s = r.seconds_by_item[i.id] || 0;
            return (
              <tr key={i.id}>
                <th scope="row">{i.artist_name}, <em>{i.title}</em></th>
                <td className="bar"><span style={{ width: `${s ? Math.max(2, (s / top) * 100) : 0}%` }} /></td>
                <td className="num">{s ? duration(s) : '—'}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </article>
  );
}

function RoomWorks({ room, act, busy }) {
  const works = useLoad(() => desk('works/'), []);
  const [adding, setAdding] = useState(false);
  const [work, setWork] = useState('');
  const [mode, setMode] = useState('on_request');
  const [cur, setCur] = useState('USD');
  const [amount, setAmount] = useState('');
  const inRoom = new Set(room.items.map((i) => i.work_id));
  const available = (works.data || []).filter((w) => !inRoom.has(String(w.id)));
  const editable = room.state !== 'revoked';
  return (
    <div className="room-works">
      <h2>Works in this room</h2>
      <ul className="rows">
        {room.items.map((i) => (
          <li key={i.id}>
            <span className="grow"><strong>{i.artist_name}</strong> <em>{i.title}</em>
              <small>{i.price_mode === 'shown' ? `Price shown: ${i.price_currency} ${Number(i.price_amount).toLocaleString()}` : i.price_mode === 'hidden' ? 'No price line' : 'Price on request'}</small></span>
            {editable && room.items.length > 1 && <button type="button" className="linkish danger" disabled={busy}
              onClick={() => window.confirm(`Remove “${i.title}” from this room? Recipients stop seeing it at once.`) && act(`rooms/${room.id}/remove-work/`, false, { item: i.id })}>Remove</button>}
          </li>
        ))}
      </ul>
      {editable && !adding && <button type="button" className="btn quiet" onClick={() => setAdding(true)}>Add a work</button>}
      {editable && adding && (
        <form className="add-work" onSubmit={async (e) => {
          e.preventDefault();
          const ok = await act(`rooms/${room.id}/add-work/`, false, {
            work, price_mode: mode, price_currency: cur, price_amount: mode === 'shown' ? amount : null });
          if (ok) { setWork(''); setAmount(''); setMode('on_request'); setAdding(false); }
        }}>
          {available.length === 0
            ? <p>Every work in your inventory is already here. <Link to="/desk/works/new">Record another work.</Link></p>
            : <>
              <select required aria-label="Work to add" value={work} onChange={(e) => { const w = available.find((x) => String(x.id) === e.target.value); setWork(e.target.value); if (w) setCur(w.price_currency || 'USD'); }}>
                <option value="">Choose a work…</option>
                {available.map((w) => <option key={w.id} value={w.id}>{w.artist_name}, {w.title}</option>)}
              </select>
              <select aria-label="Price display" value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="on_request">Price on request</option>
                <option value="hidden">No price line</option>
                <option value="shown">Show a price to this room</option>
              </select>
              {mode === 'shown' && <>
                <input className="cur" aria-label="Currency" maxLength={3} value={cur} onChange={(e) => setCur(e.target.value)} />
                <input type="number" min="0" required aria-label="Price" placeholder="Amount" value={amount} onChange={(e) => setAmount(e.target.value)} />
              </>}
              <button className="btn" disabled={busy || !work}>Add to room</button>
            </>}
          <button type="button" className="btn quiet" onClick={() => setAdding(false)}>Cancel</button>
        </form>
      )}
    </div>
  );
}

export function RoomDetail() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { data: room, error, loading, reload } = useLoad(() => desk(`rooms/${id}/`), [id]);
  const [invites, setInvites] = useState(location.state?.invites || null);
  const [label, setLabel] = useState('');
  const action = useAction();

  const dismiss = () => { setInvites(null); navigate(location.pathname, { replace: true, state: null }); };
  const act = (path, showsInvite, body) => action.run(async () => {
    const res = await desk(path, { method: 'POST', body });
    if (showsInvite) setInvites((current) => [...(current || []).filter((i) => i.id !== res.id), res]);
    await reload();
    return true;
  });

  if (loading) return <p className="muted">Loading room…</p>;
  if (!room) return <ErrorNote>{error}</ErrorNote>;
  const live = room.state === 'live';

  return (
    <section>
      <header className="page-head">
        <div>
          <p className="eyebrow"><Link to="/desk/rooms">Viewing rooms</Link></p>
          <h1>{room.title}</h1>
          <p className="muted"><span className={`tag state-${room.state}`}>{room.state}</span> {live ? `Closes ${when(room.expires_at)}` : ''} · Downloads {room.allow_dossier ? 'allowed' : 'off'}</p>
        </div>
        <div className="actions">
          <button className="btn quiet" onClick={reload}>Refresh</button>
          {room.state !== 'revoked' && <>
            <button className="btn quiet" disabled={action.busy} onClick={() => act(`rooms/${id}/extend/`)}>{live ? 'Extend 7 days' : 'Reopen for 7 days'}</button>
            <button className="btn danger-btn" disabled={action.busy} onClick={() => window.confirm('Revoke this room? Every link stops working now. This cannot be undone.') && act(`rooms/${id}/revoke/`)}>Revoke room</button>
          </>}
        </div>
      </header>
      <ErrorNote>{action.error || error}</ErrorNote>
      {invites && <Invitations invites={invites} title={room.title} onDone={dismiss} />}
      <RoomWorks room={room} act={act} busy={action.busy} />
      {room.recipients.map((r) => <RecipientCard key={r.id} r={r} items={room.items} live={live} busy={action.busy} onAction={act} />)}
      {live && (
        <form className="add-recipient" onSubmit={async (e) => {
          e.preventDefault();
          if (await act(`rooms/${id}/recipients/`, true, { label })) setLabel('');
        }}>
          <input required maxLength={120} aria-label="New recipient" placeholder="Add another recipient" value={label} onChange={(e) => setLabel(e.target.value)} />
          <button className="btn quiet" disabled={action.busy}>Create invitation</button>
        </form>
      )}
      <p className="muted">Viewing time counts only while a work is on screen in an active, visible tab. Treat it as a signal of interest, not an exact measure. No IP addresses are recorded in room analytics.</p>
    </section>
  );
}