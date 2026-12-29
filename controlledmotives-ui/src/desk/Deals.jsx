import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { desk } from './api';
import { ErrorNote, Field, day, useAction, useLoad, when } from './ui';

const money = (amount, cur) => `${cur} ${Number(amount).toLocaleString('en-GB', { maximumFractionDigits: 2 })}`;
const pct = (bps) => `${(bps / 100).toFixed(2)}%`;
const today = () => new Date().toISOString().slice(0, 10);
const TONE = { draft: 'muted', agreed: 'ok', funding: 'warn', funded: 'ok', in_transit: 'ok', delivered: 'ok', settled: 'ok', cancelled: 'muted', disputed: 'danger' };

export function DealList() {
  const { data, error, loading } = useLoad(() => desk('deals/'), []);
  const [form, setForm] = useState({ title: '', work_label: '', price: '', currency: 'USD', side: 'seller' });
  const [adding, setAdding] = useState(false);
  const { busy, error: formError, run } = useAction();
  const navigate = useNavigate();
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow">Only parties to a deal see it</p><h1>Deals</h1></div>
        {!adding && <button className="btn" onClick={() => setAdding(true)}>New deal</button>}
      </header>
      <p className="lede">Agree terms and blind commission splits with other intermediaries, then hand the money to a licensed escrow partner. This platform never holds funds.</p>
      {adding && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); run(async () => { const d = await desk('deals/', { method: 'POST', body: form }); navigate(`/desk/deals/${d.id}`); }); }}>
          <Field label="Deal name"><input required maxLength={200} {...bind('title')} /></Field>
          <Field label="Your side"><select {...bind('side')}><option value="seller">Seller side</option><option value="buyer">Buyer side</option></select></Field>
          <Field label="Work as it appears on the contract" wide><input required maxLength={300} placeholder="Artist, title, year" {...bind('work_label')} /></Field>
          <Field label="Price"><input required type="number" min="1" step="0.01" {...bind('price')} /></Field>
          <Field label="Currency"><input required maxLength={3} {...bind('currency')} /></Field>
          <div className="wide actions"><button className="btn" disabled={busy}>Create</button><button type="button" className="linkish" onClick={() => setAdding(false)}>Cancel</button><ErrorNote>{formError}</ErrorNote></div>
        </form>
      )}
      <ErrorNote>{error}</ErrorNote>
      {loading && <p className="muted">Loading…</p>}
      {data?.length === 0 && !adding && <div className="empty"><p>No deals yet.</p></div>}
      <ul className="rows">
        {data?.map((d) => (
          <li key={d.id}><Link to={`/desk/deals/${d.id}`}>
            <span className="grow"><strong>{d.title}</strong><small>{d.work_label}{d.is_lead ? '' : ' · you are a participant'}</small></span>
            <span className="right">{money(d.price, d.currency)}<small className={TONE[d.status]}>{d.status_label}</small></span>
          </Link></li>
        ))}
      </ul>
    </section>
  );
}

function AddParty({ id, onDone }) {
  const [f, setF] = useState({ email: '', display_name: '', side: 'buyer', share_bps: '0', principal_name: '' });
  const { busy, error, run } = useAction();
  const bind = (k) => ({ value: f[k], onChange: (e) => setF({ ...f, [k]: e.target.value }) });
  return (
    <form className="panel grid" onSubmit={(e) => { e.preventDefault(); run(async () => { await desk(`deals/${id}/parties/`, { method: 'POST', body: f }); setF({ ...f, email: '', display_name: '', principal_name: '', share_bps: '0' }); await onDone(); }); }}>
      <Field label="Their email" hint="They see the deal when they sign in with this address. You are not told whether it is a member."><input type="email" required {...bind('email')} /></Field>
      <Field label="Name shown to the others"><input required maxLength={120} {...bind('display_name')} /></Field>
      <Field label="Side"><select {...bind('side')}><option value="seller">Seller side</option><option value="buyer">Buyer side</option></select></Field>
      <Field label="Their commission (basis points)" hint="250 = 2.5% of price. Only you and they can see it."><input type="number" min="0" max="2500" {...bind('share_bps')} /></Field>
      <Field label="Who they act for" wide><input maxLength={160} {...bind('principal_name')} /></Field>
      <div className="wide actions"><button className="btn quiet" disabled={busy}>Add participant</button><ErrorNote>{error}</ErrorNote></div>
    </form>
  );
}

function Shipments({ deal, onDone }) {
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({ origin: '', destination: '', carrier: '', mode: 'road', expected_on: '' });
  const { busy, error, run } = useAction();
  const bind = (k) => ({ value: f[k], onChange: (e) => setF({ ...f, [k]: e.target.value }) });
  const event = (s, status) => run(async () => { await desk(`shipments/${s.id}/events/`, { method: 'POST', body: { status } }); await onDone(); });
  return (
    <div>
      <div className="section-head"><h2>Logistics</h2>{deal.is_lead && !adding && <button className="linkish" onClick={() => setAdding(true)}>Add shipment</button>}</div>
      {adding && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); run(async () => { await desk('shipments/', { method: 'POST', body: { ...f, deal: deal.id, holding: deal.holding || undefined, expected_on: f.expected_on || undefined } }); setAdding(false); await onDone(); }); }}>
          <Field label="From"><input required {...bind('origin')} /></Field>
          <Field label="To"><input required {...bind('destination')} /></Field>
          <Field label="Carrier"><input {...bind('carrier')} /></Field>
          <Field label="Mode"><select {...bind('mode')}><option value="road">Road</option><option value="air">Air</option><option value="sea">Sea</option><option value="hand_carry">Hand carry</option></select></Field>
          <Field label="Expected"><input type="date" min={today()} {...bind('expected_on')} /></Field>
          <div className="wide actions"><button className="btn quiet" disabled={busy}>Create shipment</button><button type="button" className="linkish" onClick={() => setAdding(false)}>Cancel</button><ErrorNote>{error}</ErrorNote></div>
        </form>
      )}
      {deal.shipments.length === 0 && !adding && <p className="muted">No shipments.</p>}
      {deal.shipments.map((s) => (
        <article className="recipient" key={s.id}>
          <header><div><h3>{s.origin} → {s.destination}</h3><small>{s.mode_label}{s.carrier ? ` · ${s.carrier}` : ''} · reference {s.reference}{s.expected_on ? ` · expected ${day(s.expected_on)}` : ''}</small></div>
            <span className={`tag ${s.status === 'exception' ? 'danger' : s.status === 'delivered' ? 'ok' : ''}`}>{s.status_label}</span></header>
          {s.events.map((e, i) => <p key={i} className="muted">{when(e.at)} · {e.status.replace('_', ' ')} ({e.source}){e.note ? `: ${e.note}` : ''}</p>)}
          {deal.is_lead && s.status !== 'delivered' && (
            <div className="actions">
              {['collected', 'in_transit', 'customs', 'delivered', 'exception'].map((st) => <button key={st} className="linkish" disabled={busy} onClick={() => event(s, st)}>Mark {st.replace('_', ' ')}</button>)}
            </div>
          )}
        </article>
      ))}
      <ErrorNote>{!adding && error}</ErrorNote>
    </div>
  );
}

export function DealView() {
  const { id } = useParams();
  const { data: d, error, loading, reload } = useLoad(() => desk(`deals/${id}/`), [id]);
  const [accept, setAccept] = useState({ principal_disclosed: false, typed_name: '' });
  const [escrow, setEscrow] = useState({ provider: '', provider_ref: '' });
  const [edit, setEdit] = useState(null);
  const [addParty, setAddParty] = useState(false);
  const act = useAction();
  if (loading) return <p className="muted">Opening the deal…</p>;
  if (!d) return <ErrorNote>{error}</ErrorNote>;
  const post = (path, body = {}, method = 'POST') => act.run(async () => { await desk(path, { method, body }); await reload(); });
  const open = ['draft', 'agreed'].includes(d.status);
  const me = d.me;

  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow"><Link to="/desk/deals">Deals</Link></p><h1>{d.title}</h1><p className="muted">{d.work_label}</p></div>
        <span className={`tag ${TONE[d.status]}`}>{d.status_label}</span>
      </header>
      <ErrorNote>{act.error}</ErrorNote>
      <dl className="figures">
        <div><dt>Price</dt><dd className="small-dd">{money(d.price, d.currency)}</dd></div>
        <div><dt>Your commission</dt><dd className="small-dd">{money(me.amount, d.currency)}<small>{pct(me.share_bps)} · private to you{d.is_lead ? ' and the others you set' : ' and the lead'}</small></dd></div>
        {d.is_lead && <div><dt>All commissions</dt><dd className="small-dd">{money(d.commission_total, d.currency)}<small>{pct(d.commission_total_bps)}</small></dd></div>}
        <div><dt>Escrow</dt><dd className="small-dd">{d.escrow.state_label}<small>{d.escrow.provider}</small></dd></div>
      </dl>
      <p className="notice"><strong>How money moves.</strong> A licensed escrow partner holds the funds, not this platform. We record what the partner reports. Each person's commission stays private from the other participants, but each must disclose their own to the person they act for.</p>

      {d.is_lead && open && (
        <div className="panel grid">
          <Field label="Price"><input type="number" min="1" step="0.01" defaultValue={d.price} onChange={(e) => setEdit({ ...edit, price: e.target.value })} /></Field>
          <Field label="Work on the contract"><input defaultValue={d.work_label} onChange={(e) => setEdit({ ...edit, work_label: e.target.value })} /></Field>
          <div className="wide actions"><button className="btn quiet" disabled={!edit || act.busy} onClick={() => { post(`deals/${id}/`, edit, 'PATCH'); setEdit(null); }}>Save terms</button><span className="muted">Changing price or anyone’s share reopens acceptance for the people affected.</span></div>
        </div>
      )}

      <div className="section-head"><h2>Participants</h2>{d.is_lead && open && <button className="linkish" onClick={() => setAddParty(!addParty)}>Add participant</button>}</div>
      {addParty && <AddParty id={id} onDone={reload} />}
      <table><tbody>
        {d.parties.map((p) => (
          <tr key={p.id}><th scope="row">{p.display_name}{p.is_lead ? ' (lead)' : ''}</th>
            <td>{p.side === 'seller' ? 'Seller side' : 'Buyer side'}</td>
            {d.is_lead && <td>{pct(p.share_bps)} · {money(p.amount, d.currency)}{p.principal_name ? ` · for ${p.principal_name}` : ''}</td>}
            <td><span className={`tag ${p.accepted ? 'ok' : 'muted'}`}>{p.accepted ? 'Accepted' : 'Not accepted'}</span>{p.confirmed_delivery && <span className="tag ok">Delivery confirmed</span>}</td>
            <td>{d.is_lead && !p.is_lead && open && <button className="linkish danger" onClick={() => window.confirm('Remove this participant?') && post(`deal-parties/${p.id}/`, {}, 'DELETE')}>Remove</button>}</td></tr>
        ))}
      </tbody></table>

      {open && !me.accepted && (
        <form className="panel" onSubmit={(e) => { e.preventDefault(); post(`deals/${id}/accept/`, accept); }}>
          <h3>Accept the terms</h3>
          {me.terms_changed && <p className="notice">The terms changed since you accepted. Please review and accept again.</p>}
          <label className="check"><input type="checkbox" checked={accept.principal_disclosed} onChange={(e) => setAccept({ ...accept, principal_disclosed: e.target.checked })} /><span>I have disclosed my commission on this deal to the person I act for{me.principal_name ? ` (${me.principal_name})` : ''}.</span></label>
          <Field label="Type your full name to accept"><input required value={accept.typed_name} onChange={(e) => setAccept({ ...accept, typed_name: e.target.value })} /></Field>
          <button className="btn" disabled={act.busy || !accept.principal_disclosed}>Accept</button>
        </form>
      )}

      {d.is_lead && d.status === 'agreed' && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); post(`deals/${id}/escrow/`, escrow); }}>
          <h3 className="wide">Instruct your escrow partner</h3>
          <p className="wide muted">Open the escrow with your licensed partner first, then record who and the partner’s reference. The partner reports funding and release back here.</p>
          <Field label="Escrow partner"><input required maxLength={80} value={escrow.provider} onChange={(e) => setEscrow({ ...escrow, provider: e.target.value })} /></Field>
          <Field label="Partner’s reference"><input required maxLength={80} value={escrow.provider_ref} onChange={(e) => setEscrow({ ...escrow, provider_ref: e.target.value })} /></Field>
          <div className="wide"><button className="btn" disabled={act.busy}>Record instruction</button></div>
        </form>
      )}

      {['funded', 'in_transit', 'delivered'].includes(d.status) && !d.i_confirmed && (
        <div className="panel"><h3>Delivery</h3><p>Confirm only when the work has arrived and matches the contract. The partner releases funds once both sides confirm.</p>
          <button className="btn" disabled={act.busy} onClick={() => window.confirm('Confirm that the work was delivered?') && post(`deals/${id}/confirm-delivery/`)}>Confirm delivery</button></div>
      )}
      {d.i_confirmed && d.escrow.state === 'funds_held' && <p className="muted">You confirmed delivery. Waiting for the other side.</p>}

      <Shipments deal={d} onDone={reload} />

      <div className="section-head"><h2>History</h2></div>
      <ul className="rows plain">{d.events.map((e, i) => <li key={i} className="whisper"><span className="muted">{when(e.at)}</span> · {e.kind.replace(/_/g, ' ')}{e.note ? `: ${e.note}` : ''} <span className="muted">({e.source})</span></li>)}</ul>

      {d.is_lead && ['draft', 'agreed', 'funding'].includes(d.status) && <button className="linkish danger" onClick={() => window.confirm('Cancel this deal?') && post(`deals/${id}/cancel/`)}>Cancel deal</button>}
    </section>
  );
}