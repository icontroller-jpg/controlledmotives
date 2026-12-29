import { useEffect, useRef, useState } from 'react';

import { request, saveBlob } from './api';
import Corridor, { webglOK } from './Corridor.jsx';
import { ErrorNote, Field, SecureImage, day, useAction, yearsLabel } from './ui';

const BEAT_MS = 5000;
const IDLE_MS = 60000;

/** Random per-browser id, used only to tell the advisor that a second browser was used. */
function deviceId() {
  try {
    let id = localStorage.getItem('room_device');
    if (!id) { id = crypto.randomUUID(); localStorage.setItem('room_device', id); }
    return id;
  } catch {
    return `ephemeral-${Math.random().toString(36).slice(2)}`;
  }
}

function useViewingSignal(call, ready, getFocus) {
  const focusRef = useRef(getFocus);
  focusRef.current = getFocus;
  useEffect(() => {
    if (!ready) return undefined;
    const visible = new Map();
    let lastActive = Date.now();
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((e) => visible.set(e.target, e.intersectionRect.height));
    }, { threshold: [0, 0.1, 0.25, 0.5, 0.75, 1] });
    document.querySelectorAll('[data-item]').forEach((n) => observer.observe(n));

    const current = () => {
      const forced = focusRef.current?.();
      if (forced !== undefined) return forced;   // the walk-through gallery reports the work that is open
      let best = null;
      let height = window.innerHeight * 0.3; // a work must hold a good part of the screen
      visible.forEach((h, node) => { if (h > height) { best = node; height = h; } });
      return best ? Number(best.dataset.item) : null;
    };
    const send = (item) => call('room/beat/', { method: 'POST', body: { item } }).catch(() => {});
    const beat = () => send(document.visibilityState === 'visible' && Date.now() - lastActive < IDLE_MS ? current() : null);
    const touch = () => { lastActive = Date.now(); };
    const events = ['pointermove', 'pointerdown', 'keydown', 'scroll', 'touchstart'];
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    document.addEventListener('visibilitychange', beat);
    const first = setTimeout(beat, 800);
    const timer = setInterval(beat, BEAT_MS);
    return () => {
      clearTimeout(first); clearInterval(timer); observer.disconnect();
      events.forEach((e) => window.removeEventListener(e, touch));
      document.removeEventListener('visibilitychange', beat);
    };
  }, [ready]);
}

function Piece({ w, index, call, allowDossier }) {
  const [asking, setAsking] = useState(false);
  const [sent, setSent] = useState(false);
  const [message, setMessage] = useState('');
  const [active, setActive] = useState(0);
  const enquiry = useAction();
  const download = useAction();
  const image = w.images[active];
  const load = (id) => () => call(`room/images/${id}/`, { blob: true });
  const facts = [w.medium, w.dimensions, w.edition, w.signature].filter(Boolean);

  return (
    <article className="piece" data-item={w.item}>
      <div className="piece-view">
        {image && <SecureImage key={image.id} id={image.id} load={load(image.id)} className="hero"
          ratio={`${image.width}/${image.height}`} alt={`${w.artist_name}, ${w.title}`} />}
        {w.images.length > 1 && <div className="dots">
          {w.images.map((i, n) => <button key={i.id} className={n === active ? 'on' : ''} aria-pressed={n === active} onClick={() => setActive(n)}>View {n + 1}</button>)}
        </div>}
      </div>
      <div className="piece-text">
        <p className="eyebrow">{String(index + 1).padStart(2, '0')}</p>
        <h2>{w.artist_name}</h2>
        <p className="work-title"><em>{w.title}</em>{w.year ? `, ${w.year}` : ''}</p>
        {facts.map((f) => <p key={f} className="fact">{f}</p>)}
        {w.price && <p className="price">{w.price}</p>}
        {w.description && <p className="prose">{w.description}</p>}
        {w.provenance.length > 0 && <details><summary>Provenance</summary><ul>{w.provenance.map((p, i) => <li key={i}><b>{yearsLabel(p)}</b> {p.holder}{p.note ? ` — ${p.note}` : ''}</li>)}</ul></details>}
        {w.exhibitions.length > 0 && <details><summary>Exhibition history</summary><ul>{w.exhibitions.map((x, i) => <li key={i}><b>{x.year || '—'}</b> {[x.title, x.venue].filter(Boolean).join(', ')}</li>)}</ul></details>}
        {w.literature && <details><summary>Literature</summary><p className="prose">{w.literature}</p></details>}
        {w.condition_summary && <details><summary>Condition</summary><p className="prose">{w.condition_summary}</p><small>{[w.condition_by, w.condition_date && day(w.condition_date)].filter(Boolean).join(' · ')}</small></details>}

        <div className="actions">
          {!asking && !sent && <button className="btn accent" onClick={() => setAsking(true)}>Ask about this work</button>}
          {allowDossier && <button className="btn quiet" disabled={download.busy} onClick={() => download.run(async () => {
            saveBlob(await call('room/dossier/', { method: 'POST', body: { item: w.item }, blob: true }), `${w.artist_name} - ${w.title}.pdf`);
          })}>{download.busy ? 'Preparing…' : 'Download dossier'}</button>}
        </div>
        <ErrorNote>{download.error}</ErrorNote>
        {sent && <p className="notice" role="status">Your message has reached your advisor.</p>}
        {asking && !sent && (
          <form onSubmit={(e) => {
            e.preventDefault();
            enquiry.run(async () => { await call('room/enquire/', { method: 'POST', body: { item: w.item, message } }); setSent(true); });
          }}>
            <Field label="Your question (optional)"><textarea rows={3} maxLength={500} autoFocus value={message} onChange={(e) => setMessage(e.target.value)} /></Field>
            <div className="actions"><button className="btn accent" disabled={enquiry.busy}>Send to advisor</button>
              <button type="button" className="linkish" onClick={() => setAsking(false)}>Cancel</button></div>
            <ErrorNote>{enquiry.error}</ErrorNote>
          </form>
        )}
      </div>
    </article>
  );
}

const readToken = () => window.location.hash.slice(1);

export default function ClientRoom() {
  const [token, setToken] = useState(readToken);
  const [passphrase, setPassphrase] = useState('');
  const [gate, setGate] = useState(null);
  const [name, setName] = useState('');
  const [agree, setAgree] = useState(false);
  const [room, setRoom] = useState(null);
  const [closed, setClosed] = useState('');
  const [view, setView] = useState(() => (webglOK() && !window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'corridor' : 'list'));
  const focus = useRef(null);
  const viewRef = useRef(view);
  viewRef.current = view;
  const secret = useRef(''); // memory only: closing or reloading the tab locks the room
  const { busy, error, run } = useAction();

  const call = async (path, options = {}) => {
    try {
      return await request(path, { ...options, headers: { 'X-Room-Session': secret.current } });
    } catch (e) {
      if (e.status === 401) { secret.current = ''; setRoom(null); setGate(null); setPassphrase(''); setClosed(e.message); }
      throw e;
    }
  };

  useViewingSignal(call, !!room, () => (viewRef.current === 'corridor' ? focus.current : undefined));

  useEffect(() => { document.title = 'Private viewing'; }, []);
  useEffect(() => {
    const onHash = () => { secret.current = ''; setRoom(null); setGate(null); setClosed(''); setPassphrase(''); setToken(readToken()); };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const brand = room?.brand || gate?.brand;
  const style = brand ? { '--accent': brand.accent } : undefined;

  if (!token) {
    return <div className="gate"><div className="gate-card"><h1>Private viewing</h1><p>Open the complete personal link your advisor sent you.</p></div></div>;
  }

  if (room && view === 'corridor') {
    return (
      <Corridor room={room} call={call} onFocus={(item) => { focus.current = item; }}
        onList={() => setView('list')} onUnsupported={() => setView('list')}
        renderPiece={(w, i) => <Piece key={w.item} w={w} index={i} call={call} allowDossier={room.allow_dossier} />} />
    );
  }

  if (room) {
    return (
      <div className="client" style={style}>
        <header className="client-head">
          <p className="brand">{room.brand.name}</p>
          <h1>{room.title}</h1>
          <p className="muted">Prepared for {room.prepared_for} · Available until {day(room.expires_at)}</p>
          {room.note && <p className="note">{room.note}</p>}
          {webglOK() && <button type="button" className="linkish" onClick={() => setView('corridor')}>Walk through the gallery</button>}
        </header>
        {room.works.map((w, i) => <Piece key={w.item} w={w} index={i} call={call} allowDossier={room.allow_dossier} />)}
        <footer className="client-foot">
          {room.brand.contact && <p>{room.brand.contact}</p>}
          <small>Confidential. {room.brand.name} can see when you visit, how long each work is on your screen, downloads and messages. Images are marked with your name or reference.</small>
        </footer>
      </div>
    );
  }

  if (gate) {
    return (
      <div className="gate" style={style}>
        <form className="gate-card wide-card" onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            await call('room/accept/', { method: 'POST', body: { full_name: name, agree } });
            setRoom(await call('room/content/'));
            window.scrollTo(0, 0);
          });
        }}>
          <p className="brand">{gate.brand.name}</p>
          <h1>Before you enter</h1>
          <div className="terms" tabIndex={0}>{gate.nda_text}</div>
          <p className="notice">So that your advisor can serve you, they will see your visits, the time each work is on screen, downloads, messages, and whether this link is used in another browser. This browser keeps a random identifier for that purpose.</p>
          <Field label="Your full name"><input required minLength={3} maxLength={120} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <label className="check"><input type="checkbox" required checked={agree} onChange={(e) => setAgree(e.target.checked)} /><span>I agree to these terms.</span></label>
          <ErrorNote>{error}</ErrorNote>
          <button className="btn accent" disabled={busy}>{busy ? 'Opening…' : 'Agree and enter'}</button>
        </form>
      </div>
    );
  }

  return (
    <div className="gate">
      <form className="gate-card" onSubmit={(e) => {
        e.preventDefault();
        setClosed('');
        run(async () => {
          const res = await request('room/unlock/', { method: 'POST', body: { token, passphrase, device: deviceId() } });
          secret.current = res.session;
          setGate(res);
        });
      }}>
        <p className="eyebrow">By private invitation</p>
        <h1>Private viewing</h1>
        {closed && <p className="notice">{closed}</p>}
        <Field label="Passphrase" hint="Your advisor sent this separately from your link.">
          <input required type="password" autoFocus autoComplete="off" autoCapitalize="none" value={passphrase} onChange={(e) => setPassphrase(e.target.value)} />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <button className="btn" disabled={busy}>{busy ? 'Checking…' : 'Continue'}</button>
      </form>
    </div>
  );
}