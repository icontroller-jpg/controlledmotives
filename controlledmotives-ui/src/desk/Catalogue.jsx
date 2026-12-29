import { useEffect, useRef, useState } from 'react';

import { desk } from './api';
import { ErrorNote, SecureImage, useAction, useLoad } from './ui';
import './Catalogue.css';

const money = (n, c) => {
  try { return new Intl.NumberFormat(undefined, { style: 'currency', currency: c, maximumFractionDigits: 0 }).format(Number(n)); }
  catch { return `${c} ${Number(n).toLocaleString()}`; }
};
const range = (a) => (a.price_low ? `${money(a.price_low, a.currency)} – ${money(a.price_high, a.currency)}` : 'Price on request');
const AUTH = {
  independently_verified: ['Independently verified', 'ok'], artist_claimed: ['Artist claimed', ''], under_review: ['Authenticity under review', 'warn'],
  disputed: ['Disputed', 'error'], revoked: ['Verification revoked', 'error'], unverified: ['Unverified', ''],
};
const CONF = { low: 'low confidence', medium: 'medium confidence', high: 'high confidence' };
const plural = (n, word) => `${n} ${word}${n > 1 ? 's' : ''}`;

const thumb = (id) => () => desk(`catalogue/${id}/image/`, { blob: true });

/** One authenticity line, followed by any warnings a dealer must not miss. */
function Status({ i }) {
  if (!i) return null;
  const [label, tone] = i.registered ? (AUTH[i.authenticity] || [i.authenticity_label, '']) : ['Not yet registered', ''];
  return (
    <p className="pc-status">
      <span className={tone || 'muted'}>{label}</span>
      {i.open_disputes > 0 && <span className="error">{plural(i.open_disputes, 'open dispute')}</span>}
      {i.possible_duplicate && <span className="warn">Possible duplicate</span>}
      {i.under_review && <span className="warn">Under integrity review</span>}
    </p>
  );
}

function AddButton({ a, added, onAdded }) {
  const { busy, error, run } = useAction();
  const add = () => run(async () => {
    await desk(`catalogue/${a.id}/add/`, { method: 'POST', body: {} });
    onAdded(a.id);
  });
  return (
    <div>
      <button type="button" className="btn quiet" disabled={busy || added} onClick={add}>
        {added ? 'In your works' : busy ? 'Adding…' : 'Add to your works'}
      </button>
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}

function Detail({ a, added, onAdded, onClose }) {
  const ref = useRef(null);
  useEffect(() => { if (!ref.current.open) ref.current.showModal(); }, []);

  const i = a.intelligence;
  const v = i?.valuation;
  const s = i?.last_sale;
  const rows = [
    ['Type', a.art_type],
    ['Edition', a.edition],
    ['Price range', range(a)],
    ['Attestations', i?.independent_attestations > 0 && `${i.independent_attestations} independent`],
    ['Certificate', i?.certificate && `Version ${i.certificate.version}`],
    ['Provenance', i?.provenance_events > 0 && plural(i.provenance_events, 'record')],
    ['Last sale', s && `${s.amount ? money(s.amount, s.currency) : 'Amount not converted'}, ${s.date}`],
    ['Sales', i?.completed_sales > 1 && i.completed_sales],
    [v?.kind, v && `${money(v.low, v.currency)} – ${money(v.high, v.currency)}, ${CONF[v.confidence] || v.confidence}, ${v.as_of}`],
  ].filter(([, value]) => value);

  return (
    <dialog ref={ref} className="pc-dialog" aria-labelledby="pc-title" onClose={onClose}
      onClick={(e) => e.target === ref.current && ref.current.close()}>
      <div className="pc-detail">
        <div className="pc-frame"><SecureImage id={a.id} load={thumb(a.id)} alt={`${a.title} by ${a.artist_name}`} /></div>
        <div className="pc-info">
          <button type="button" className="linkish pc-close" onClick={() => ref.current.close()}>Close</button>
          <h2 id="pc-title">{a.title}</h2>
          <p>{a.artist_name}</p>
          <Status i={i} />
          {a.description && <p className="prose">{a.description}</p>}
          <dl className="pc-facts">
            {rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
          </dl>
          {i && !i.registered && <p className="muted">No identity or sales history on record yet.</p>}
          {i?.alert && (
            <details>
              <summary>Operator note</summary>
              <p>Risk {i.alert.score} ({i.alert.classification}), {i.alert.status.replace('_', ' ')}. {i.alert.reasons.join(', ')}</p>
            </details>
          )}
          <AddButton a={a} added={added} onAdded={onAdded} />
        </div>
      </div>
    </dialog>
  );
}

export default function Catalogue() {
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState(null);
  const [justAdded, setJustAdded] = useState([]);
  const { data, error, loading, reload } = useLoad(() => desk(`catalogue/?q=${encodeURIComponent(q)}`), [q]);

  const isAdded = (a) => a.added || justAdded.includes(a.id);
  const onAdded = (id) => { setJustAdded((ids) => [...ids, id]); reload(); };
  const open = data?.find((a) => a.id === openId);

  return (
    <section>
      <header className="page-head"><h1>Platform collection</h1></header>
      <p className="lede">Artworks from our artists that you can show your clients. Add one to your works, then place it in a viewing room. Your edits never change the original.</p>
      <input className="search" aria-label="Search the platform collection" placeholder="Search title, artist or type" value={q} onChange={(e) => setQ(e.target.value)} />
      <ErrorNote>{error}</ErrorNote>
      {loading && !data && <p className="muted">Loading…</p>}
      {data && data.length === 0 && <div className="empty"><p>{q ? `Nothing matches “${q}”.` : 'Nothing is offered yet. The operator chooses which artworks appear here.'}</p></div>}

      <div className="pc-wall">
        {(data || []).map((a) => (
          <article key={a.id} className="pc-work">
            <button type="button" className="pc-frame" onClick={() => setOpenId(a.id)} aria-label={`View ${a.title} by ${a.artist_name}`}>
              <SecureImage id={a.id} load={thumb(a.id)} alt="" />
            </button>
            <h3>{a.title}</h3>
            <p>{a.artist_name}</p>
            <p className="muted">{a.art_type}, {a.edition}</p>
            <p className="pc-price">{range(a)}</p>
            <Status i={a.intelligence} />
            <AddButton a={a} added={isAdded(a)} onAdded={onAdded} />
          </article>
        ))}
      </div>

      {open && <Detail key={open.id} a={open} added={isAdded(open)} onAdded={onAdded} onClose={() => setOpenId(null)} />}
    </section>
  );
}