#!/usr/bin/env bash
# Run from the controlledmotives-ui folder (the one with package.json):  bash create_bank_ui.sh
set -e
mkdir -p src/pages
cat > src/pages/Bank.jsx <<'CM_EOF_FILE'
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';

import { customerApi, demoSession, explain, money, sha256File, store, token, when } from './bankApi';
import './Bank.css';

const VERIFY = { not_assessed: ['warn', 'Awaiting verification'], confirmed: ['good', 'Verified'], not_confirmed: ['bad', 'Not confirmed'], inconclusive: ['warn', 'Inconclusive'] };
const APP = {
  submitted: ['warn', 'Sent to the bank'], acknowledged: ['warn', 'Received by the bank'], under_review: ['warn', 'Under review'],
  info_requested: ['warn', 'The bank needs more information'], approved: ['good', 'Approved by the bank'], declined: ['bad', 'Declined by the bank'],
  disbursed: ['good', 'Paid out by the bank'], withdrawn: ['muted', 'Withdrawn'],
};
const ESC = {
  created: ['warn', 'Set up'], allocated: ['warn', 'Split recorded'], awaiting_funds: ['warn', 'Waiting for the buyer’s funds'],
  funds_cleared: ['good', 'Funds confirmed by the bank'], release_pending: ['warn', 'Release in progress'], refund_pending: ['warn', 'Refund in progress'],
  released: ['good', 'Released by the bank'], refunded: ['good', 'Refunded by the bank'], cancelled: ['muted', 'Cancelled'],
};
const ACT = { pending_approval: 'Waiting for a second approval', approved: 'Approved, sending to the bank', submitted: 'With the bank', executed: 'Done', rejected: 'Rejected', failed: 'Failed at the bank' };
const PAY = { created: 'Queued', submitted: 'With the bank', settled: 'Settled', failed: 'Failed' };
const PURPOSE = { proceeds: 'Seller side', platform_fee: 'Platform fee', delivery: 'Delivery and insurance', refund: 'Refund to the buyer' };
const SOURCE = { manual: 'typed in by the parties', estimate: 'built-in estimate, not a carrier price', carrier_quote: 'carrier quote', specialist_quote: 'a specialist’s written quote' };
const COUNTRY = { IN: 'India', CA: 'Canada' };
const DELIVERY = { quoted: 'Arranged, waiting for the seller to dispatch', dispatched: 'On its way', delivered: 'Receipt confirmed by the buyer' };

/* The whole money picture of a sale: what the buyer pays and where every cent goes. */
function Breakdown({ b, ccy }) {
  if (!b) return null;
  const hasDelivery = Number(b.carrier_total) > 0;
  const hasFee = Number(b.platform_fee) > 0;
  return (
    <table className="bk-table bk-money" aria-label="Money breakdown"><tbody>
      <tr><td>Artwork price</td><td className="r">{money(b.artwork_price, ccy)}</td></tr>
      {hasDelivery && <tr><td>Delivery <small>(on top, paid by the buyer)</small></td><td className="r">{money(b.delivery_cost, ccy)}</td></tr>}
      {Number(b.insurance_cost) > 0 && <tr><td>Insurance <small>(on top, paid by the buyer)</small></td><td className="r">{money(b.insurance_cost, ccy)}</td></tr>}
      <tr className="tot"><td>The buyer pays the bank</td><td className="r">{money(b.buyer_total, ccy)}</td></tr>
      <tr><td colSpan="2"><small>Where it goes when the bank pays out:</small></td></tr>
      <tr><td>Seller side <small>(price{hasFee ? ' minus the platform’s cut' : ''}, shared as agreed)</small></td><td className="r">{money(b.seller_side_total, ccy)}</td></tr>
      {hasFee && <tr><td>Platform’s cut <small>({b.platform_fee_percent}% of the artwork price only)</small></td><td className="r">{money(b.platform_fee, ccy)}</td></tr>}
      {hasDelivery && <tr><td>Carrier <small>(delivery and insurance, at cost)</small></td><td className="r">{money(b.carrier_total, ccy)}</td></tr>}
    </tbody></table>
  );
}

const Chip = ({ map, v }) => { const [tone, label] = map[v] || ['muted', v]; return <span className={`bk-chip bk-chip--${tone}`}>{label}</span>; };
const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40);

function Field({ label, children, hint }) {
  return <label className="bk-field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
}

export default function Bank() {
  const [tok, setTok] = useState(token.get());
  const [paste, setPaste] = useState('');
  const [me, setMe] = useState(null);
  const [elig, setElig] = useState(null);
  const [tab, setTab] = useState('art');
  const [arts, setArts] = useState([]);
  const [apps, setApps] = useState([]);
  const [txns, setTxns] = useState([]);
  const [note, setNote] = useState(null);
  const [busy, setBusy] = useState(false);
  const [people, setPeople] = useState(() => { try { return JSON.parse(store.get('cm_demo_people') || '[]'); } catch { return []; } });
  const [persona, setPersona] = useState(store.get('cm_demo_persona'));

  // The sandbox console hands a session over in the URL fragment; take it and remove it from the address bar.
  useEffect(() => {
    const m = /token=(cmb_[\w-]+)/.exec(window.location.hash);
    if (m) { token.set(m[1]); setTok(m[1]); window.history.replaceState(null, '', window.location.pathname); }
  }, []);

  const api = useMemo(() => customerApi(tok), [tok]);
  const say = (kind, text) => setNote({ kind, text });
  const fail = (r) => say('bad', explain(r.error));

  const refresh = useCallback(async () => {
    if (!tok) return;
    const [m, e] = await Promise.all([api.get('/customers/me/'), api.get('/customers/eligibility/')]);
    if (!m.ok) { if (m.error?.code === 'session_invalid') { token.set(''); setTok(''); } setMe(null); say('bad', explain(m.error)); return; }
    setMe(m.data); setElig(e.data);
    const [a, f, t] = await Promise.all([
      e.data?.art_register ? api.get('/artworks/') : null,
      e.data?.finance_apply ? api.get('/finance/applications/') : null,
      e.data?.escrow_party ? api.get('/escrow/transactions/') : null,
    ]);
    setArts(a?.data?.items || []); setApps(f?.data?.items || []); setTxns(t?.data?.items || []);
  }, [api, tok]);
  useEffect(() => { refresh(); }, [refresh]);

  const run = async (fn, okText) => {
    setBusy(true); setNote(null);
    const r = await fn();
    setBusy(false);
    if (!r.ok) { fail(r); return r; }
    if (okText) say('good', okText);
    await refresh();
    return r;
  };

  const startDemo = async (who) => {
    setBusy(true); setNote(null);
    const r = await demoSession(who);
    setBusy(false);
    if (!r.ok) {
      say('bad', r.status === 404
        ? 'The demo is switched off on this server. A developer can switch it on by adding OPENBANK_SANDBOX_DEMO = True to the Django settings (development only).'
        : explain(r.error));
      return;
    }
    token.set(r.data.access_token); store.set('cm_demo_persona', who); store.set('cm_demo_people', JSON.stringify(r.data.people));
    setPeople(r.data.people); setPersona(who); setTab('art'); setTok(r.data.access_token);
  };
  const demo = !!me?.sandbox_demo;
  const bankAct = (action, id, extra = {}) => run(() => api.post('/sandbox/demo-bank/', { action, id, ...extra }), 'The demo bank did that for you.');

  const signOut = () => { token.set(''); store.set('cm_demo_persona', ''); setPersona(''); setTok(''); setMe(null); setElig(null); setArts([]); setApps([]); setTxns([]); };

  return (
    <div className="bk">
      <header className="bk-head">
        <div>
          <p className="bk-eyebrow">Controlled Motives · with your bank</p>
          <h1>Art loans and safe sales</h1>
          <p className="bk-lede">Use your artwork to ask a bank for a loan, or sell it with the buyer’s money held safely by the bank. The bank makes every decision and every payment. This page sends it the information and shows you what it says back.</p>
        </div>
        {me && <div className="bk-session"><strong>{me.name}</strong><span>Bank sign-in active · ends in about 15 minutes</span><span>Your customer id: <code>{me.id}</code></span><button className="bk-link" onClick={signOut}>Sign out</button></div>}
      </header>

      {note && <div className={`bk-note bk-note--${note.kind}`} role="status">{note.text}<button onClick={() => setNote(null)} aria-label="Dismiss">×</button></div>}

      {!tok && <Welcome {...{ startDemo, busy, paste, setPaste, setTok }} />}

      {tok && me && elig && (
        <>
          <div className="bk-tags" aria-label="What your bank has enabled">
            {[['art_register', 'Register artworks'], ['finance_apply', 'Apply for loans'], ['escrow_party', 'Safe sales (escrow)']].map(([k, l]) => (
              <span key={k} className={`bk-chip bk-chip--${elig[k] ? 'good' : 'muted'}`}>{elig[k] ? '✓' : '–'} {l}</span>))}
            <span className="bk-small">Set by your bank, not by us.</span>
          </div>
          {demo && <DemoBar {...{ persona, people, startDemo, busy, arts, apps, txns, me, setTab }} />}
          <nav className="bk-tabs" role="tablist">
            {[['art', `1 · My artworks (${arts.length})`], ['fin', `2 · Loans (${apps.length})`], ['esc', `3 · Safe sales (${txns.length})`]].map(([k, l]) => (
              <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>))}
          </nav>
          {tab === 'art' && <ArtTab {...{ api, arts, elig, run, busy, demo, bankAct }} />}
          {tab === 'fin' && <FinTab {...{ apps, demo, bankAct, busy }} />}
          {tab === 'esc' && <EscTab {...{ api, me, txns, elig, run, busy, demo, bankAct, people, persona }} />}
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ artworks */

function ArtTab({ api, arts, elig, run, busy, demo, bankAct }) {
  const [f, setF] = useState({ title: '', artist_name: '', year: '', medium: '', dimensions: '', edition: '', location: '', identity_ref: '' });
  const [files, setFiles] = useState([]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const pick = async (e) => {
    const list = await Promise.all([...e.target.files].map(async (x) => ({ kind: 'document', filename: x.name, sha256: await sha256File(x), size: x.size })));
    setFiles(list);
  };
  const submit = async (e) => {
    e.preventDefault();
    const body = { ...f, year: f.year ? Number(f.year) : null, evidence: files };
    Object.keys(body).forEach((k) => body[k] === '' && delete body[k]);
    const r = await run(() => api.post('/artworks/', body), 'Artwork registered.');
    if (r.ok) { setF({ title: '', artist_name: '', year: '', medium: '', dimensions: '', edition: '', location: '', identity_ref: '' }); setFiles([]); }
  };

  return (
    <div className="bk-grid">
      <section className="bk-card">
        <h2>Register an artwork</h2>
        {!elig.art_register ? <p>Your bank has not enabled artwork registration for you yet.</p> : (
          <form onSubmit={submit} className="bk-form">
            <Field label="Title"><input required value={f.title} onChange={set('title')} /></Field>
            <Field label="Artist"><input required value={f.artist_name} onChange={set('artist_name')} /></Field>
            <div className="bk-two">
              <Field label="Year"><input inputMode="numeric" value={f.year} onChange={set('year')} /></Field>
              <Field label="Edition"><input value={f.edition} onChange={set('edition')} placeholder="1/5, unique…" /></Field>
            </div>
            <Field label="Medium"><input value={f.medium} onChange={set('medium')} /></Field>
            <Field label="Dimensions"><input value={f.dimensions} onChange={set('dimensions')} placeholder="120 × 90 cm" /></Field>
            <Field label="Where it is kept"><input value={f.location} onChange={set('location')} /></Field>
            <Field label="Authenticity record id (optional)" hint="The id from the artwork’s uniqueness record, if it has one."><input value={f.identity_ref} onChange={set('identity_ref')} /></Field>
            <Field label="Supporting documents" hint="Invoices, certificates, condition reports. Only a fingerprint of each file is sent now; the bank asks for the files itself.">
              <input type="file" multiple onChange={pick} />
            </Field>
            {files.length > 0 && <ul className="bk-small">{files.map((x) => <li key={x.sha256}>{x.filename} · {x.sha256.slice(0, 12)}…</li>)}</ul>}
            <button className="bk-btn" disabled={busy}>Register</button>
          </form>
        )}
      </section>
      <div className="bk-stack">
        {arts.length === 0 && <section className="bk-card bk-empty">No artworks yet.</section>}
        {arts.map((a) => <ArtCard key={a.id} {...{ a, api, elig, run, busy, demo, bankAct }} />)}
      </div>
    </div>
  );
}

function ArtCard({ a, api, elig, run, busy, demo, bankAct }) {
  const [open, setOpen] = useState(false);
  const [amt, setAmt] = useState('');
  const [purpose, setPurpose] = useState('');
  const [term, setTerm] = useState('');
  const ver = a.verification[0];
  const val = a.valuations.find((v) => v.status === 'report_attached');
  const missing = [!(a.verification.some((v) => v.outcome === 'confirmed')) && 'a confirmed verification', !val && 'an independent valuation'].filter(Boolean);

  const apply = async (e) => {
    e.preventDefault();
    await run(() => api.post('/finance/applications/', { art_id: a.id, requested_amount: amt, currency: val?.currency || 'USD', purpose, ...(term ? { term_months: Number(term) } : {}) }), 'Sent to your bank. They will contact you about next steps.');
    setOpen(false);
  };

  return (
    <article className="bk-card">
      <h3>{a.title}</h3>
      <p className="bk-small">Artwork id: <code>{a.id}</code></p>
      <p className="bk-sub">{a.artist_name}{a.year ? `, ${a.year}` : ''}{a.medium ? ` · ${a.medium}` : ''}{a.dimensions ? ` · ${a.dimensions}` : ''}</p>
      <dl className="bk-facts">
        <div><dt>Verification</dt><dd>{ver ? <Chip map={VERIFY} v={ver.outcome} /> : <span className="bk-chip bk-chip--muted">Not requested</span>}{ver?.note && <small> {ver.note}</small>}</dd></div>
        <div><dt>Valuation</dt><dd>{val ? <>{money(val.value_low, val.currency)} to {money(val.value_high)} <small>by {val.valuer_name}</small></> : <span className="bk-chip bk-chip--muted">{a.valuations.length ? 'Requested' : 'Not requested'}</span>}</dd></div>
      </dl>
      {val && <p className="bk-small">Independent valuation. A range of opinion, not an offer to lend.</p>}
      <div className="bk-actions">
        {!ver && <button className="bk-btn bk-btn--ghost" disabled={busy} onClick={() => run(() => api.post(`/artworks/${a.id}/verification/`, {}), 'Verification requested.')}>Ask for verification</button>}
        {a.valuations.length === 0 && <button className="bk-btn bk-btn--ghost" disabled={busy} onClick={() => run(() => api.post('/valuations/', { art_id: a.id }), 'Valuation requested.')}>Ask for a valuation</button>}
        {elig.finance_apply && <button className="bk-btn" onClick={() => setOpen(!open)}>{open ? 'Cancel' : 'Apply for a loan'}</button>}
      </div>
      {demo && (ver?.outcome === 'not_assessed' || !val) && (
        <div className="bk-demo">
          <span>Demo bank</span>
          {ver?.outcome === 'not_assessed' && <button className="bk-btn bk-btn--demo" disabled={busy} onClick={() => bankAct('verify', a.id)}>Confirm the artwork is genuine</button>}
          {!val && <button className="bk-btn bk-btn--demo" disabled={busy} onClick={() => bankAct('value', a.id)}>Add a valuation (USD 18,000 to 24,000)</button>}
        </div>
      )}
      {open && (
        <form onSubmit={apply} className="bk-form bk-inset">
          {missing.length > 0 && <p className="bk-warn">The bank will expect {missing.join(' and ')} first. You can still try; it will tell you what is missing.</p>}
          <div className="bk-two">
            <Field label={`Amount (${val?.currency || 'USD'})`}><input required inputMode="decimal" value={amt} onChange={(e) => setAmt(e.target.value)} /></Field>
            <Field label="Term in months (optional)"><input inputMode="numeric" value={term} onChange={(e) => setTerm(e.target.value)} /></Field>
          </div>
          <Field label="What is it for?"><input value={purpose} onChange={(e) => setPurpose(e.target.value)} /></Field>
          <p className="bk-small">The bank alone decides whether to lend, and on what terms.</p>
          <button className="bk-btn" disabled={busy}>Send to the bank</button>
        </form>
      )}
    </article>
  );
}

/* ------------------------------------------------------------------- finance */

function FinTab({ apps, demo, bankAct, busy }) {
  if (!apps.length) return <section className="bk-card bk-empty">No loan applications yet. Go to “My artworks” and press “Apply for a loan” on an artwork.</section>;
  return (
    <div className="bk-stack">
      {apps.map((a) => (
        <article className="bk-card" key={a.id}>
          <div className="bk-between"><h3>{money(a.requested_amount, a.currency)}</h3><Chip map={APP} v={a.status} /></div>
          <p className="bk-sub">Reference {a.reference}{a.bank_ref ? ` · bank ref ${a.bank_ref}` : ''}{a.purpose ? ` · ${a.purpose}` : ''}</p>
          <ol className="bk-timeline">
            {(a.history || []).map((h, i) => <li key={i}><b>{(APP[h.status] || [0, h.status])[1]}</b><span>{when(h.at)}{h.actor === 'system' ? '' : ''}{h.note ? ` · ${h.note}` : ''}</span></li>)}
          </ol>
          <p className="bk-small">{a.notice}</p>
          {demo && ['submitted', 'acknowledged', 'under_review', 'info_requested'].includes(a.status) && (
            <div className="bk-demo"><span>Demo bank</span>
              <button className="bk-btn bk-btn--demo" disabled={busy} onClick={() => bankAct('application', a.id, { status: 'approved' })}>Approve the loan</button>
              <button className="bk-btn bk-btn--demo" disabled={busy} onClick={() => bankAct('application', a.id, { status: 'declined' })}>Decline it</button></div>)}
          <p className="bk-small">Application id: <code>{a.id}</code></p>
          <p className="bk-small">Fingerprint of what was sent: <code>{a.snapshot_sha256.slice(0, 16)}…</code></p>
        </article>
      ))}
    </div>
  );
}

/* -------------------------------------------------------------------- escrow */

function EscTab({ api, me, txns, elig, run, busy, demo, bankAct, people, persona }) {
  const [creating, setCreating] = useState(false);
  if (!elig.escrow_party) return <section className="bk-card">Your bank has not enabled escrow sales for you yet.</section>;
  return (
    <div className="bk-stack">
      <div className="bk-between">
        <p className="bk-small bk-grow">A safe sale (escrow): the buyer pays the bank, the bank holds the money, and hands it out as agreed once the buyer says the artwork arrived as promised.</p>
        <button className="bk-btn" onClick={() => setCreating(!creating)}>{creating ? 'Cancel' : 'Start a sale'}</button>
      </div>
      {creating && <NewSale {...{ api, me, run, busy, demo, people, persona, done: () => setCreating(false) }} />}
      {txns.length === 0 && !creating && <section className="bk-card bk-empty">No escrow sales yet.</section>}
      {txns.map((t) => <Txn key={t.id} {...{ t, api, me, run, busy, demo, bankAct }} />)}
    </div>
  );
}

function NewSale({ api, me, run, busy, demo, people, persona, done }) {
  const [price, setPrice] = useState(demo ? '20000' : '');
  const [ccy, setCcy] = useState('USD');
  const pid = (k) => people.find((x) => x.persona === k)?.id || '';
  const [parties, setParties] = useState(demo && persona === 'gallery' && people.length
    ? [{ customer_id: me.id, role: 'gallery', side: 'seller' }, { customer_id: pid('buyer'), role: 'buyer', side: 'buyer' }, { customer_id: pid('artist'), role: 'artist', side: 'beneficiary' }]
    : [{ customer_id: me.id, role: 'gallery', side: 'seller' }, { customer_id: '', role: 'buyer', side: 'buyer' }]);
  const DEFAULT_COND = 'Artwork delivered and condition checked';
  const [conds, setConds] = useState([DEFAULT_COND]);
  const [deliver, setDeliver] = useState(!!demo);
  const [dv, setDv] = useState({ carrier: demo ? 'Fine Art Couriers' : '', service: demo ? 'Crated, insured' : '', cost: demo ? '450' : '', insurance_cost: demo ? '120' : '', beneficiary_ref: demo ? 'demo-carrier' : '' });
  const [src, setSrc] = useState({ source: 'manual', ref: '' });
  const [specialist, setSpecialist] = useState(false);
  const [sq, setSq] = useState({ num: '', valid: '', name: '', sha: '' });
  const eff = specialist ? { source: 'specialist_quote', ref: sq.num } : src;   // what the cost is recorded as coming from
  const setD = (k, v) => { setDv({ ...dv, [k]: v }); if (!specialist && (k === 'cost' || k === 'insurance_cost' || k === 'carrier')) setSrc({ source: 'manual', ref: '' }); };
  const attachQuote = async (f) => { if (f) setSq((s0) => ({ ...s0, name: f.name, sha: '' })); if (f) { const sha = await sha256File(f); setSq((s0) => ({ ...s0, name: f.name, sha })); } };
  const [rt, setRt] = useState({ oc: 'IN', op: demo ? '400001' : '', dc: 'CA', dp: demo ? 'M5V 2T6' : '', w: demo ? '8' : '', l: demo ? '80' : '', wd: demo ? '60' : '', h: demo ? '15' : '' });
  const setR = (k, v) => setRt({ ...rt, [k]: v });
  const [rates, setRates] = useState(null);
  const [rateErr, setRateErr] = useState('');
  const [rateBusy, setRateBusy] = useState(false);
  const getRates = async () => {
    setRateBusy(true); setRateErr(''); setRates(null);
    const q = new URLSearchParams({ origin_country: rt.oc, origin_postal: rt.op, destination_country: rt.dc, destination_postal: rt.dp, weight_kg: rt.w, length_cm: rt.l, width_cm: rt.wd, height_cm: rt.h, declared_value: price || '0', currency: ccy });
    const r = await api.get(`/escrow/rates/?${q}`);
    setRateBusy(false);
    if (r.ok) { setRates(r.data); if (r.data.needs_specialist_quote) setSpecialist(true); } else setRateErr(r.data?.error?.details ? Object.values(r.data.error.details).flat().join(' ') : r.error?.message || 'Could not look up rates.');
  };
  const useRate = (o) => { setSpecialist(false); setDv({ ...dv, carrier: o.provider_label, service: o.service_label, cost: o.price, insurance_cost: o.insurance_cost }); setSrc({ source: o.kind, ref: o.quote_ref }); };
  const [quote, setQuote] = useState(null);
  useEffect(() => {
    if (!(Number(price) > 0)) { setQuote(null); return undefined; }
    const h = setTimeout(async () => {
      const q = new URLSearchParams({ price, delivery_cost: deliver ? dv.cost || '0' : '0', insurance_cost: deliver ? dv.insurance_cost || '0' : '0' });
      const r = await api.get(`/escrow/quote/?${q}`);
      setQuote(r.ok ? r.data : null);
    }, 350);
    return () => clearTimeout(h);
  }, [price, deliver, dv.cost, dv.insurance_cost]); // eslint-disable-line react-hooks/exhaustive-deps
  const setP = (i, k, v) => setParties(parties.map((p, j) => (j === i ? { ...p, [k]: v } : p)));

  const submit = async (e) => {
    e.preventDefault();
    // With delivery arranged the bank-side condition “delivered” is added automatically, so the default wording is not repeated.
    const conditions = conds.filter((d) => d && !(deliver && d === DEFAULT_COND)).map((d) => ({ key: slug(d) || 'condition', description: d }));
    const delivery = deliver ? { carrier: dv.carrier, service: dv.service, cost: dv.cost || '0', insurance_cost: dv.insurance_cost || '0', ...(dv.beneficiary_ref ? { beneficiary_ref: dv.beneficiary_ref } : {}), rate_source: eff.source, ...(eff.ref ? { rate_ref: eff.ref } : {}),
      ...(specialist ? { quote_doc_sha256: sq.sha, quote_doc_name: sq.name, quote_valid_until: sq.valid } : {}) } : undefined;
    const r = await run(() => api.post('/escrow/transactions/', { price, currency: ccy, parties: parties.filter((p) => p.customer_id), conditions, ...(delivery ? { delivery } : {}) }), 'Sale opened. Now record how the proceeds are split.');
    if (r.ok) done();
  };
  return (
    <form className="bk-card bk-form" onSubmit={submit}>
      <h2>Start a safe sale</h2>
      {demo && persona !== 'gallery' && <p className="bk-warn">Easiest to start the sale as the Gallery (use the buttons at the top).</p>}
      <div className="bk-two">
        <Field label="Sale price"><input required inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} /></Field>
        <Field label="Currency"><input required maxLength={3} value={ccy} onChange={(e) => setCcy(e.target.value.toUpperCase())} /></Field>
      </div>
      <label className="bk-check"><input type="checkbox" checked={deliver} onChange={(e) => setDeliver(e.target.checked)} /> The artwork is delivered by a carrier, and the buyer pays for it on top of the price</label>
      {deliver && (
        <div className="bk-inset">
          <div className="bk-rates">
            <h4>Look up delivery rates <small>India and Canada</small></h4>
            <p className="bk-small">Enter the parcel details to see rates. Crated or white-glove shipping is not quoted this way: get the specialist’s quote and type it in below.</p>
            <div className="bk-two">
              <Field label="From"><select value={rt.oc} onChange={(e) => setR('oc', e.target.value)}>{Object.entries(COUNTRY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
              <Field label="Postal code"><input value={rt.op} onChange={(e) => setR('op', e.target.value)} placeholder={rt.oc === 'IN' ? '400001' : 'M5V 2T6'} /></Field>
            </div>
            <div className="bk-two">
              <Field label="To"><select value={rt.dc} onChange={(e) => setR('dc', e.target.value)}>{Object.entries(COUNTRY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
              <Field label="Postal code"><input value={rt.dp} onChange={(e) => setR('dp', e.target.value)} placeholder={rt.dc === 'IN' ? '110001' : 'M5V 2T6'} /></Field>
            </div>
            <div className="bk-four">
              <Field label="Packed weight (kg)"><input inputMode="decimal" value={rt.w} onChange={(e) => setR('w', e.target.value)} /></Field>
              <Field label="Length (cm)"><input inputMode="decimal" value={rt.l} onChange={(e) => setR('l', e.target.value)} /></Field>
              <Field label="Width (cm)"><input inputMode="decimal" value={rt.wd} onChange={(e) => setR('wd', e.target.value)} /></Field>
              <Field label="Height (cm)"><input inputMode="decimal" value={rt.h} onChange={(e) => setR('h', e.target.value)} /></Field>
            </div>
            <button type="button" className="bk-btn bk-btn--ghost" disabled={rateBusy || !(Number(price) > 0)} onClick={getRates}>{rateBusy ? 'Looking up…' : 'Get delivery rates'}</button>
            {rateErr && <p className="bk-warn">{rateErr}</p>}
            {rates && (<>
              {rates.note && <p className="bk-warn">{rates.note}</p>}
              {rates.options.length > 0 && (
                <table className="bk-table"><tbody>
                  {rates.options.map((o) => (
                    <tr key={o.provider + o.service}>
                      <td><b>{o.provider_label}</b> {o.service_label}<br /><small>{o.est_days}{o.kind === 'estimate' ? ' · estimate, not a carrier price' : ''}</small></td>
                      <td className="r">{money(o.price, o.currency)}<br /><small>+ insurance {money(o.insurance_cost, o.currency)}</small></td>
                      <td className="r"><button type="button" className="bk-link" onClick={() => useRate(o)}>{src.ref === o.quote_ref ? '✓ Using this' : 'Use this'}</button></td>
                    </tr>))}
                </tbody></table>)}
              {rates.providers.filter((p) => !p.ok && !rates.note).map((p) => <p key={p.provider} className="bk-small">{p.label}: {p.message}</p>)}
            </>)}
          </div>
          <div className="bk-rates">
            <label className="bk-check"><input type="checkbox" checked={specialist} onChange={(e) => setSpecialist(e.target.checked)} /> I have a specialist fine-art shipper’s written quote (crating, white glove, oversize)</label>
            {specialist && (<>
              <p className="bk-small">Parcel rates do not cover this kind of freight. Type the amounts from the quote below, and attach the quote so the bank can see exactly what was agreed. Only its fingerprint is sent, never the document.</p>
              <div className="bk-two">
                <Field label="Quote number"><input required value={sq.num} onChange={(e) => setSq({ ...sq, num: e.target.value })} /></Field>
                <Field label="Valid until"><input type="date" required value={sq.valid} min={new Date().toISOString().slice(0, 10)} onChange={(e) => setSq({ ...sq, valid: e.target.value })} /></Field>
              </div>
              <Field label="The quote document" hint={sq.sha ? `${sq.name} · fingerprint ${sq.sha.slice(0, 12)}…` : 'PDF or image of the quote'}><input type="file" aria-label="Quote document" required={!sq.sha} onChange={(e) => attachQuote(e.target.files[0])} /></Field>
            </>)}
          </div>
          <div className="bk-two">
            <Field label="Carrier"><input required value={dv.carrier} onChange={(e) => setD('carrier', e.target.value)} /></Field>
            <Field label="Service"><input value={dv.service} onChange={(e) => setD('service', e.target.value)} placeholder="Crated, white glove…" /></Field>
          </div>
          <div className="bk-two">
            <Field label="Delivery cost (the carrier’s quote)"><input inputMode="decimal" value={dv.cost} onChange={(e) => setD('cost', e.target.value)} /></Field>
            <Field label="Insurance cost (the insurer’s quote)"><input inputMode="decimal" value={dv.insurance_cost} onChange={(e) => setD('insurance_cost', e.target.value)} /></Field>
          </div>
          <p className="bk-small">Cost source: {SOURCE[eff.source]}. You can always change the amounts to the final quote the carrier gives.</p>
          <Field label="Carrier payee reference from the bank" hint="Never an account number. Needed when delivery has a cost."><input value={dv.beneficiary_ref} onChange={(e) => setD('beneficiary_ref', e.target.value.trim())} /></Field>
        </div>
      )}
      {quote && (<><h3>What this sale looks like</h3><Breakdown b={quote} ccy={ccy} /></>)}
      <h3>People in this sale</h3>
      <p className="bk-small">{demo && persona === 'gallery' ? 'The demo buyer and artist are filled in for you.' : 'Use each person’s bank customer id. You are the first row.'}</p>
      {parties.map((p, i) => (
        <div className="bk-party" key={i}>
          <input aria-label="Customer id" placeholder="Customer id" value={p.customer_id} disabled={i === 0} onChange={(e) => setP(i, 'customer_id', e.target.value.trim())} />
          <input aria-label="Role" placeholder="gallery, artist, buyer…" value={p.role} onChange={(e) => setP(i, 'role', e.target.value)} />
          <select aria-label="Side" value={p.side} onChange={(e) => setP(i, 'side', e.target.value)}>
            <option value="buyer">Buyer</option><option value="seller">Seller</option><option value="beneficiary">Shares proceeds</option>
          </select>
          {i > 1 && <button type="button" className="bk-link" onClick={() => setParties(parties.filter((_, j) => j !== i))}>Remove</button>}
        </div>
      ))}
      <button type="button" className="bk-link" onClick={() => setParties([...parties, { customer_id: '', role: '', side: 'beneficiary' }])}>+ Add a person</button>
      <h3>Release conditions</h3>
      {conds.map((c, i) => (
        <div className="bk-row" key={i}>
          <input aria-label="Condition" value={c} onChange={(e) => setConds(conds.map((x, j) => (j === i ? e.target.value : x)))} />
          <button type="button" className="bk-link" onClick={() => setConds(conds.filter((_, j) => j !== i))}>Remove</button>
        </div>
      ))}
      {deliver && <p className="bk-small">“Artwork delivered” is added for you: the seller side is not paid until the buyer confirms it arrived.</p>}
      <button type="button" className="bk-link" onClick={() => setConds([...conds, ''])}>+ Add a condition</button>
      <button className="bk-btn" disabled={busy}>Start the sale</button>
    </form>
  );
}

function Txn({ t, api, me, run, busy, demo, bankAct }) {
  const [open, setOpen] = useState(false);
  const mine = t.parties.find((p) => p.customer_id === me.id);
  const live = t.actions.find((a) => ['pending_approval', 'approved', 'submitted'].includes(a.status));
  const openConds = t.conditions.filter((c) => !c.confirmed);
  const [refundRef, setRefundRef] = useState('');
  const [track, setTrack] = useState(demo ? 'DEMO-TRACK-001' : '');
  const nameOf = (id) => t.parties.find((p) => p.customer_id === id)?.name || 'Someone';

  return (
    <article className="bk-card">
      <button className="bk-fold" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span><b>{money(t.price, t.currency)}</b> <small>{t.reference}{t.delivery ? ` · buyer pays ${money(t.breakdown.buyer_total, t.currency)} with delivery` : ''}</small></span>
        <span><Chip map={ESC} v={t.status} />{t.simulated && <span className="bk-chip bk-chip--sim" title="No real money moves until the bank switches on live payments.">Simulated</span>}</span>
      </button>
      {open && (
        <div className="bk-detail">
          <p className="bk-small">{t.notice}</p>
          <p className="bk-small">Sale id: <code>{t.id}</code></p>
          {demo && t.status === 'awaiting_funds' && <div className="bk-demo"><span>Demo bank</span><button className="bk-btn bk-btn--demo" disabled={busy} onClick={() => bankAct('funds', t.id)}>The buyer’s money has arrived</button></div>}
          {demo && ['release_pending', 'refund_pending'].includes(t.status) && <div className="bk-demo"><span>Demo bank</span><button className="bk-btn bk-btn--demo" disabled={busy} onClick={() => bankAct('settle', t.id)}>Pay everyone out</button></div>}
          <h4>The money</h4>
          <Breakdown b={t.breakdown} ccy={t.currency} />
          {t.delivery && (<>
            <h4>Delivery</h4>
            <p className="bk-small"><b>{t.delivery.carrier}</b>{t.delivery.service ? ` · ${t.delivery.service}` : ''} · {DELIVERY[t.delivery.status]}{t.delivery.tracking_ref ? ` · tracking ${t.delivery.tracking_ref}` : ''}<br /><small>Cost: {SOURCE[t.delivery.rate_source] || t.delivery.rate_source}{t.delivery.rate_source === 'specialist_quote' ? ` · quote ${t.delivery.rate_ref}, valid until ${t.delivery.quote_valid_until}, document ${t.delivery.quote_doc_name || ''} (fingerprint ${t.delivery.quote_doc_sha256.slice(0, 12)}…)` : ''}</small></p>
            {t.status === 'funds_cleared' && t.delivery.status === 'quoted' && mine?.side === 'seller' && (
              <div className="bk-inset">
                <div className="bk-row">
                  <input aria-label="Tracking reference" placeholder="Tracking reference" value={track} onChange={(e) => setTrack(e.target.value.trim())} />
                  <button className="bk-btn" disabled={busy || track.length < 3} onClick={() => run(() => api.post(`/escrow/transactions/${t.id}/dispatch/`, { tracking_ref: track }), 'Marked as dispatched. The buyer can now confirm it arrived.')}>Mark as dispatched</button>
                </div>
                <small>Only ship once the bank has confirmed it holds the buyer’s money.</small>
              </div>)}
            {t.status !== 'funds_cleared' && t.delivery.status === 'quoted' && ['created', 'allocated', 'awaiting_funds'].includes(t.status) && <p className="bk-small">Do not ship yet. The seller dispatches only after the bank confirms the buyer’s money.</p>}
          </>)}
          <h4>People</h4>
          <ul className="bk-list">{t.parties.map((p) => <li key={p.customer_id}>{p.name} <small>{p.role} · {p.side === 'beneficiary' ? 'shares proceeds' : p.side}</small></li>)}</ul>

          {t.allocations.length > 0 && (<>
            <h4>Split of the proceeds</h4>
            <table className="bk-table"><tbody>
              {t.allocations.map((a, i) => <tr key={i}><td>{nameOf(a.customer_id)}</td><td>{a.percent ? `${a.percent}%` : ''}</td><td className="r">{money(a.amount, t.currency)}</td></tr>)}
            </tbody></table>
          </>)}
          {t.status === 'created' && mine?.side === 'seller' && <Split {...{ t, api, run, busy, demo }} />}
          {t.status === 'created' && mine?.side !== 'seller' && <p className="bk-small">Waiting for the seller to record the split.</p>}

          {t.conditions.length > 0 && (<>
            <h4>Release conditions</h4>
            <ul className="bk-list">{t.conditions.map((c) => (
              <li key={c.key}>{c.confirmed ? '✓' : '○'} {c.description}
                {!c.confirmed && mine?.side === 'buyer' && c.key === 'delivered' && t.delivery && t.delivery.status === 'quoted' && <small> · the seller has not dispatched it yet</small>}
                {!c.confirmed && mine?.side === 'buyer' && !(c.key === 'delivered' && t.delivery && t.delivery.status === 'quoted') && <button className="bk-link" disabled={busy} onClick={() => run(() => api.post(`/escrow/transactions/${t.id}/conditions/${c.key}/confirm/`, {}), 'Condition confirmed.')}> I confirm this</button>}
                {!c.confirmed && mine?.side !== 'buyer' && <small> · waiting for the buyer</small>}
              </li>))}</ul>
          </>)}

          {t.status === 'funds_cleared' && !live && (
            <div className="bk-inset">
              <h4>Pay out or refund</h4>
              <div className="bk-actions">
                <button className="bk-btn" disabled={busy || openConds.length > 0} onClick={() => run(() => api.post(`/escrow/transactions/${t.id}/release-request/`, { reason: 'Conditions met' }), 'Release requested. A second person now needs to approve it.')}>Ask for the payout</button>
                {openConds.length > 0 && <small>Every condition must be confirmed first.</small>}
              </div>
              <div className="bk-row">
                <input aria-label="Refund reference" placeholder="Buyer’s refund reference" value={refundRef} onChange={(e) => setRefundRef(e.target.value.trim())} />
                <button className="bk-btn bk-btn--ghost" disabled={busy || refundRef.length < 3} onClick={() => run(() => api.post(`/escrow/transactions/${t.id}/refund-request/`, { reason: 'Refund requested', refund_beneficiary_ref: refundRef }), 'Refund requested. A second person now needs to approve it.')}>Ask for a refund</button>
              </div>
            </div>
          )}
          {t.actions.map((a) => (
            <div className="bk-inset" key={a.id}>
              <div className="bk-between"><b>{a.kind === 'release' ? 'Release' : 'Refund'}</b><span className="bk-small">{ACT[a.status]}</span></div>
              {a.status === 'pending_approval' && a.requested_by !== me.id && (
                <div className="bk-actions">
                  <button className="bk-btn" disabled={busy} onClick={() => run(() => api.post(`/escrow/actions/${a.id}/decision/`, { decision: 'approve' }), 'Approved. The instruction is going to the bank.')}>Approve</button>
                  <button className="bk-btn bk-btn--ghost" disabled={busy} onClick={() => run(() => api.post(`/escrow/actions/${a.id}/decision/`, { decision: 'reject' }), 'Rejected.')}>Reject</button>
                </div>)}
              {a.status === 'pending_approval' && a.requested_by === me.id && <p className="bk-small">You asked for this. Someone else must approve it.</p>}
              {a.payments.length > 0 && <ul className="bk-list">{a.payments.map((p) => <li key={p.id}>{money(p.amount, p.currency)} <small>{PURPOSE[p.purpose] || ''} · {PAY[p.status]}{p.simulated ? ' · simulated' : ''}</small></li>)}</ul>}
            </div>
          ))}
          <h4>History</h4>
          <ol className="bk-timeline">{t.history.map((h, i) => <li key={i}><b>{(ESC[h.status] || [0, h.status])[1]}</b><span>{when(h.at)}{h.note ? ` · ${h.note}` : ''}</span></li>)}</ol>
        </div>
      )}
    </article>
  );
}

function Split({ t, api, run, busy, demo }) {
  const people = t.parties.filter((p) => p.side !== 'buyer');
  const [rows, setRows] = useState(people.map((p, i) => ({ customer_id: p.customer_id, percent: demo ? String(i === 0 ? 100 - 20 * (people.length - 1) : 20) : '', beneficiary_ref: demo ? `demo-payee-${i + 1}` : '', btype: 'commission_agreement', bref: demo ? 'Sample agreement' : '', sha: demo ? 'a'.repeat(64) : '', file: '' })));
  const set = (i, k, v) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const total = rows.reduce((s, r) => s + (Number(r.percent) || 0), 0);
  const pool = Number(t.breakdown.seller_side_total);
  const ready = Math.abs(total - 100) < 0.0005 && rows.every((r) => r.beneficiary_ref.length >= 3 && r.bref && r.sha);

  const file = async (i, f) => { if (f) { const sha = await sha256File(f); setRows((rs) => rs.map((r, j) => (j === i ? { ...r, sha, file: f.name, bref: r.bref || f.name } : r))); } };
  const submit = (e) => {
    e.preventDefault();
    run(() => api.post(`/escrow/transactions/${t.id}/allocations/`, {
      allocations: rows.map((r) => ({ customer_id: r.customer_id, percent: r.percent, beneficiary_ref: r.beneficiary_ref, basis: { type: r.btype, reference: r.bref.slice(0, 80), sha256: r.sha } })),
    }), 'Split recorded and sent to the bank.');
  };
  return (
    <form className="bk-inset bk-form" onSubmit={submit}>
      <h4>Agree who gets what</h4>
      {demo && <p className="bk-warn">Demo: filled in with a sample split and a sample agreement. You can change it.</p>}
      <p className="bk-small">You are sharing <b>{money(t.breakdown.seller_side_total, t.currency)}</b>{Number(t.breakdown.platform_fee) > 0 ? ` (the price minus the platform’s ${t.breakdown.platform_fee_percent}% cut)` : ''}. Delivery and insurance are not part of it.</p>
      <p className="bk-small">Each share needs the agreement it is based on (we keep its fingerprint) and the payee reference your bank gave you. Never type an account number.</p>
      {rows.map((r, i) => (
        <fieldset key={r.customer_id} className="bk-split">
          <legend>{t.parties.find((p) => p.customer_id === r.customer_id).name}</legend>
          <div className="bk-two">
            <Field label="Share (%)" hint={`About ${money(pool * (Number(r.percent) || 0) / 100, t.currency)}`}><input inputMode="decimal" value={r.percent} onChange={(e) => set(i, 'percent', e.target.value)} /></Field>
            <Field label="Payee reference from the bank"><input value={r.beneficiary_ref} onChange={(e) => set(i, 'beneficiary_ref', e.target.value.trim())} /></Field>
          </div>
          <div className="bk-two">
            <Field label="Based on"><select value={r.btype} onChange={(e) => set(i, 'btype', e.target.value)}>
              <option value="commission_agreement">Commission agreement</option><option value="consignment_agreement">Consignment agreement</option><option value="invoice">Invoice</option><option value="other">Other document</option></select></Field>
            <Field label="Agreement file" hint={r.sha ? `Fingerprint ${r.sha.slice(0, 12)}…` : 'Choose the document'}><input type="file" onChange={(e) => file(i, e.target.files[0])} /></Field>
          </div>
        </fieldset>
      ))}
      <p className={Math.abs(total - 100) < 0.0005 ? 'bk-small' : 'bk-warn'}>Total {total}% {Math.abs(total - 100) < 0.0005 ? '' : '(must be 100%)'}</p>
      <button className="bk-btn" disabled={busy || !ready}>Save the split</button>
    </form>
  );
}

/* ------------------------------------------------------------- for starters */

const WORDS = [
  ['Escrow (a “safe sale”)', 'The buyer pays the bank, not the seller. The bank keeps the money safe until the buyer confirms the artwork arrived, then pays everyone.'],
  ['Verification', 'An expert checks the artwork is genuine and really belongs to you.'],
  ['Valuation', 'An independent expert says what the artwork is roughly worth. It is an opinion, not a price.'],
  ['The split', 'How the sale money is shared, for example 80% to the gallery and 20% to the artist.'],
  ['Payout (release)', 'The bank pays the money out as agreed. A second person must approve it, so nobody can do it alone.'],
  ['Simulated', 'Pretend money. Nothing real moves until a bank switches on real payments.'],
];

function Words() {
  return (
    <details className="bk-details bk-words">
      <summary>What do these words mean?</summary>
      <dl>{WORDS.map(([w, d]) => <div key={w}><dt>{w}</dt><dd>{d}</dd></div>)}</dl>
    </details>
  );
}

function Welcome({ startDemo, busy, paste, setPaste, setTok }) {
  return (
    <>
      <section className="bk-card bk-welcome">
        <h2>Try it in about 3 minutes</h2>
        <p>Art can help you get a loan, and an art sale can be paid through a bank so nobody gets cheated. This page lets you try both with pretend money. You play everyone, and a pretend bank.</p>
        <ol className="bk-steps">
          <li><b>Add an artwork</b><span>One you own, with a few details.</span></li>
          <li><b>Get it checked and valued</b><span>Experts confirm it is genuine and say roughly what it is worth.</span></li>
          <li><b>Ask the bank for a loan</b><span>The bank looks at the artwork and decides. Not us.</span></li>
          <li><b>Sell it safely</b><span>The buyer’s money waits at the bank until they confirm the artwork arrived, then everyone is paid as agreed.</span></li>
        </ol>
        <button className="bk-btn bk-btn--big" disabled={busy} onClick={() => startDemo('gallery')}>Start the demo</button>
        <p className="bk-small">No sign-up. Nothing is real. You start as a gallery that wants to sell an artwork. You can switch to the buyer and the artist at any time.</p>
      </section>
      <section className="bk-card"><Words /></section>
      <section className="bk-card">
        <details className="bk-details">
          <summary>I am a developer or my bank sent me here</summary>
          <p className="bk-small">Your bank signs you in and brings you here. We never see your bank password, PIN or one-time codes. If you were given a session code, paste it:</p>
          <div className="bk-row">
            <input value={paste} onChange={(e) => setPaste(e.target.value.trim())} placeholder="cmb_…" aria-label="Session code" />
            <button className="bk-btn" disabled={!paste.startsWith('cmb_')} onClick={() => { token.set(paste); setTok(paste); setPaste(''); }}>Use code</button>
          </div>
          <p className="bk-small">Building an integration? Use the <Link to="/bank/console">developer console</Link>.</p>
        </details>
      </section>
    </>
  );
}

const ROLE = { gallery: ['Gallery', 'sells the artwork'], buyer: ['Buyer', 'pays for it'], artist: ['Artist', 'gets a share of the sale'] };

function nextStep({ arts, apps, txns, me, persona }) {
  const t = txns[0];
  if (t) {
    const side = t.parties.find((p) => p.customer_id === me.id)?.side;
    const live = t.actions.find((a) => ['pending_approval', 'approved', 'submitted'].includes(a.status));
    const other = persona === 'gallery' ? 'the Buyer' : 'the Gallery';
    if (t.status === 'created') return side === 'seller' ? { tab: 'esc', text: 'Open your sale (tap it), check the split that is filled in, and press “Save the split”.' } : { tab: 'esc', text: 'The Gallery sets up the split first. Switch to the Gallery above.' };
    if (['allocated', 'awaiting_funds'].includes(t.status)) return { tab: 'esc', text: 'Open the sale and press the dashed “Demo bank” button. It pretends the buyer’s money arrived at the bank.' };
    if (t.status === 'funds_cleared') {
      if (live) return live.requested_by === me.id ? { tab: 'esc', text: `You asked for the payout. A second person must agree, so switch to ${other} above, open the sale and press Approve.` } : { tab: 'esc', text: 'Open the sale and press Approve. That lets the bank pay everyone.' };
      if (t.delivery && t.delivery.status === 'quoted') return side === 'seller' ? { tab: 'esc', text: 'The bank holds the money. Open the sale and press “Mark as dispatched”.' } : { tab: 'esc', text: 'The Gallery has to dispatch the artwork first. Switch to the Gallery above, open the sale and press “Mark as dispatched”.' };
      if (t.conditions.some((c) => !c.confirmed)) return side === 'buyer' ? { tab: 'esc', text: 'Open the sale and press “I confirm this”. You are saying the artwork arrived as promised.' } : { tab: 'esc', text: 'The Buyer has to confirm the artwork arrived. Switch to the Buyer above, open the sale and press “I confirm this”.' };
      return { tab: 'esc', text: 'All confirmed. Open the sale and press “Ask for the payout”.' };
    }
    if (['release_pending', 'refund_pending'].includes(t.status)) return { tab: 'esc', text: 'Open the sale and press the dashed “Demo bank” button “Pay everyone out”.' };
    if (t.status === 'released') return { done: true, text: 'Done. The bank paid everyone as agreed. You can start another sale, or sign out to begin again.' };
  }
  const a = arts[0];
  if (!a) return { tab: 'art', text: 'Add an artwork: fill in the form on the left (a title and an artist are enough) and press Register.' };
  const ver = a.verification[0];
  const val = a.valuations.find((v) => v.status === 'report_attached');
  if (!ver) return { tab: 'art', text: 'On your artwork, press “Ask for verification”. That asks an expert to confirm it is genuine.' };
  if (ver.outcome === 'not_assessed' || !val) return { tab: 'art', text: 'Use the dashed “Demo bank” buttons on your artwork: confirm it is genuine, then add a valuation.' };
  if (!apps.length) return { tab: 'art', text: 'Your artwork is checked and valued. Press “Apply for a loan” on it (optional), or go to “Safe sales” to sell it.' };
  if (!['approved', 'disbursed', 'declined'].includes(apps[0].status)) return { tab: 'fin', text: 'Open “Loans” and press the dashed “Approve the loan” button to play the bank.' };
  return { tab: 'esc', text: 'Now try a safe sale. Open “Safe sales”, press “Start a sale”. The demo buyer and artist are filled in for you.' };
}

function DemoBar({ persona, people, startDemo, busy, arts, apps, txns, me, setTab }) {
  const step = nextStep({ arts, apps, txns, me, persona });
  return (
    <section className="bk-card bk-guide">
      <div className="bk-who">
        <span className="bk-small">You are playing:</span>
        {Object.entries(ROLE).map(([k, [name, what]]) => (
          <button key={k} className={`bk-persona ${persona === k ? 'on' : ''}`} disabled={busy || persona === k} onClick={() => startDemo(k)} title={`The ${name} ${what}`}>{name}<small>{what}</small></button>
        ))}
      </div>
      <div className={`bk-next ${step.done ? 'done' : ''}`}>
        <b>{step.done ? '✓ ' : 'Your next step: '}</b>{step.text}
        {step.tab && !step.done && <> <button className="bk-link" onClick={() => setTab(step.tab)}>Take me there</button></>}
      </div>
      <p className="bk-small">Everything here is pretend, including the money. The dashed “Demo bank” buttons stand in for the real bank.</p>
      <Words />
    </section>
  );
}
CM_EOF_FILE
cat > src/pages/BankConsole.jsx <<'CM_EOF_FILE'
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { V1, explain, newKey, newSandboxKeypair, registerSandboxClient, requestLog, signedApi, signingSupported, store, token, when } from './bankApi';
import './Bank.css';

function Out({ r }) {
  if (!r) return null;
  return <pre className={`bk-out ${r.ok ? '' : 'bad'}`}>{r.ok ? `${r.status}${r.replay ? ' (replayed)' : ''}\n${JSON.stringify(r.data, null, 2)}` : `${r.status || 'no response'} ${r.error?.code || ''}\n${explain(r.error)}\n${JSON.stringify(r.error?.details ?? '', null, 2).replace(/^""$/, '')}`}</pre>;
}

const Field = ({ label, children }) => <label className="bk-field"><span>{label}</span>{children}</label>;

const TABS = [['cust', 'Customers'], ['art', 'Artworks'], ['loan', 'Loans'], ['escrow', 'Escrow'], ['recon', 'Reconciliation'], ['log', 'Activity']];

export default function BankConsole() {
  const [supported, setSupported] = useState(null);
  const [keyId, setKeyId] = useState(store.get('cm_sbx_keyid'));
  const [priv, setPriv] = useState(store.get('cm_sbx_priv'));
  const [tab, setTab] = useState('cust');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [manual, setManual] = useState({ keyId: '', priv: '' });
  const [log, setLog] = useState([]);
  useEffect(() => { signingSupported().then(setSupported); }, []);
  useEffect(() => requestLog.on(() => setLog([...requestLog.all()])), []);
  useEffect(() => { store.set('cm_sbx_keyid', keyId); store.set('cm_sbx_priv', priv); }, [keyId, priv]);

  const connected = keyId && priv;
  const api = connected ? signedApi({ keyId, privateB64: priv }) : null;

  const connect = async () => {
    setBusy(true); setErr('');
    try {
      const k = await newSandboxKeypair();
      const r = await registerSandboxClient(k.publicB64);
      if (!r.ok) {
        setErr(r.status === 404
          ? 'Sandbox self-registration is switched off on this server. Set OPENBANK_SANDBOX_DEMO = True in the Django settings for development, or register a client in the Django admin and use “Use an existing client” below.'
          : explain(r.error));
      } else { setPriv(k.privateB64); setKeyId(r.data.key_id); }
    } catch (e) { setErr('This browser could not create a signing key.'); }
    setBusy(false);
  };
  const disconnect = () => { setKeyId(''); setPriv(''); };

  return (
    <div className="bk bk--wide">
      <header className="bk-head">
        <div>
          <p className="bk-eyebrow">Controlled Motives · Open API</p>
          <h1>Developer console</h1>
          <p className="bk-lede">Exercise the bank-facing API end to end: sign customers in, record verification and valuation, deliver the bank’s decisions, clear funds and settle payments. Sandbox only, no real money moves.</p>
        </div>
        <div className="bk-actions">
          <Link className="bk-btn bk-btn--ghost" to="/bank">Customer view</Link>
          <a className="bk-btn bk-btn--ghost" href={`${V1}/openapi.json`} target="_blank" rel="noreferrer">API contract</a>
        </div>
      </header>

      {supported === false && <div className="bk-note bk-note--bad">This browser cannot sign with Ed25519. Use a current Chrome, Edge, Firefox or Safari.</div>}

      <div className="bk-status" role="status">
        <span className="bk-chip bk-chip--sim">Sandbox</span>
        {connected ? <><span className="bk-chip bk-chip--good">Connected</span><code>{keyId}</code><span className="bk-small">Requests are signed in this browser</span><button className="bk-link" onClick={disconnect}>Disconnect</button></>
          : <span className="bk-chip bk-chip--muted">Not connected</span>}
      </div>

      {!connected && (
        <section className="bk-card">
          <h2>Connect</h2>
          <p>Creates a signing key in this browser and registers its public half with the sandbox server. The private key never leaves this tab.</p>
          <button className="bk-btn" disabled={busy || supported === false} onClick={connect}>{busy ? 'Connecting…' : 'Connect to sandbox'}</button>
          {err && <p className="bk-warn" role="alert">{err}</p>}
          <details className="bk-details" style={{ marginTop: 16 }}>
            <summary>Use an existing client</summary>
            <p className="bk-small">For a client an operator registered in the Django admin. Enter its key id and the private key you hold.</p>
            <div className="bk-two">
              <Field label="Key id"><input value={manual.keyId} onChange={(e) => setManual({ ...manual, keyId: e.target.value.trim() })} placeholder="k_…" /></Field>
              <Field label="Private key (base64)"><input type="password" autoComplete="off" value={manual.priv} onChange={(e) => setManual({ ...manual, priv: e.target.value.trim() })} /></Field>
            </div>
            <button className="bk-btn bk-btn--ghost" disabled={!manual.keyId || !manual.priv} onClick={() => { setKeyId(manual.keyId); setPriv(manual.priv); }}>Connect</button>
          </details>
        </section>
      )}

      {connected && (
        <>
          <nav className="bk-tabs" role="tablist">
            {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}{k === 'log' && log.length ? ` (${log.length})` : ''}</button>)}
          </nav>
          {tab === 'cust' && <Customers api={api} />}
          {tab === 'art' && <ArtDesk api={api} />}
          {tab === 'loan' && <AppDesk api={api} />}
          {tab === 'escrow' && <EscrowDesk api={api} />}
          {tab === 'recon' && <Recon api={api} />}
          {tab === 'log' && (
            <section className="bk-card">
              <h2>Activity</h2>
              {log.length === 0 ? <p className="bk-small">No requests yet.</p> : (
                <table className="bk-table"><thead><tr><th>Time</th><th>Request</th><th>Result</th><th className="r">Latency</th></tr></thead><tbody>{log.map((l, i) => (
                  <tr key={i}><td>{l.at.toLocaleTimeString()}</td><td>{l.method} {l.path}</td><td className={l.status >= 400 || !l.status ? 'bad' : ''}>{l.status || 'no response'} {l.code || ''}{l.replay ? ' · replay' : ''}</td><td className="r">{l.ms} ms</td></tr>))}</tbody></table>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}

function Customers({ api }) {
  const [f, setF] = useState({ subject: '', display_name: '', roles: 'customer', art_register: true, finance_apply: true, escrow_party: true });
  const [list, setList] = useState(() => { try { return JSON.parse(store.get('cm_sbx_customers') || '[]'); } catch { return []; } });
  const [r, setR] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  const save = (l) => { setList(l); store.set('cm_sbx_customers', JSON.stringify(l)); };

  const go = async (e) => {
    e.preventDefault();
    const res = await api.post('/auth/bank-session/', {
      subject: f.subject, display_name: f.display_name, roles: f.roles.split(',').map((x) => x.trim()).filter(Boolean), kyc_status: 'verified',
      entitlements: ['art_register', 'finance_apply', 'escrow_party'].filter((k) => f[k]),
    });
    setR(res);
    if (res.ok) save([{ id: res.data.customer.id, name: res.data.customer.name, subject: f.subject, token: res.data.access_token, at: new Date().toISOString() }, ...list.filter((c) => c.subject !== f.subject)]);
  };
  const reopen = async (c) => {
    const res = await api.post('/auth/bank-session/', { subject: c.subject, display_name: c.name, roles: ['customer'], entitlements: ['art_register', 'finance_apply', 'escrow_party'], kyc_status: 'verified' });
    if (res.ok) { save(list.map((x) => (x.subject === c.subject ? { ...x, token: res.data.access_token } : x))); window.open(`/bank#token=${res.data.access_token}`, '_blank'); }
    setR(res);
  };
  const open = (c) => { token.set(''); window.open(`/bank#token=${c.token}`, '_blank'); };

  return (
    <section className="bk-card">
      <h2>Sign customers in</h2>
      <p className="bk-small">The bank vouches for a customer and gets a 15-minute session. Signing the same person in again ends their earlier session.</p>
      <form className="bk-form" onSubmit={go}>
        <div className="bk-two">
          <Field label="Bank’s id for the customer"><input required value={f.subject} onChange={set('subject')} placeholder="nmb-cust-001" /></Field>
          <Field label="Name"><input required value={f.display_name} onChange={set('display_name')} /></Field>
        </div>
        <Field label="Roles (comma separated)"><input value={f.roles} onChange={set('roles')} placeholder="gallery, artist, advisor…" /></Field>
        <div className="bk-checks">
          {[['art_register', 'Register artworks'], ['finance_apply', 'Apply for finance'], ['escrow_party', 'Escrow sales']].map(([k, l]) => <label key={k}><input type="checkbox" checked={f[k]} onChange={set(k)} /> {l}</label>)}
        </div>
        <button className="bk-btn">Sign in</button>
      </form>
      <Out r={r} />
      {list.length > 0 && (
        <table className="bk-table"><tbody>{list.map((c) => (
          <tr key={c.subject}><td>{c.name}<br /><small>{c.subject}</small></td><td><code>{c.id}</code></td>
            <td className="r"><button className="bk-link" onClick={() => open(c)}>Open portal</button> · <button className="bk-link" onClick={() => reopen(c)}>New session</button></td></tr>))}</tbody></table>
      )}
    </section>
  );
}

function ArtDesk({ api }) {
  const [id, setId] = useState('');
  const [art, setArt] = useState(null);
  const [r, setR] = useState(null);
  const [v, setV] = useState({ valuer_name: 'Independent Valuers Ltd', valuer_credentials: 'MRICS', currency: 'USD', value_low: '', value_high: '', methodology: 'Comparable sales', report_sha256: '0'.repeat(63) + '1' });
  const load = async () => { const res = await api.get(`/artworks/${id}/`); setR(res.ok ? null : res); setArt(res.ok ? res.data : null); };
  const outcome = async (vid, o) => { setR(await api.post(`/verifications/${vid}/outcome/`, { outcome: o, note: 'Sandbox' })); await load(); };
  const attach = async (e) => {
    e.preventDefault();
    setR(await api.post('/valuations/', { art_id: id, ...v, valued_on: new Date().toISOString().slice(0, 10) }));
    await load();
  };
  return (
    <section className="bk-card">
      <h2>Verification and valuation</h2>
      <div className="bk-row"><input value={id} onChange={(e) => setId(e.target.value.trim())} placeholder="Artwork id (from the portal)" /><button className="bk-btn bk-btn--ghost" onClick={load} disabled={!id}>Load</button></div>
      {art && (<>
        <p><b>{art.title}</b> · {art.artist_name}</p>
        {art.verification.map((x) => (
          <div className="bk-between bk-inset" key={x.id}><span>Verification <code>{x.id.slice(0, 8)}</code>: <b>{x.outcome.replace('_', ' ')}</b></span>
            {x.outcome === 'not_assessed' && <span className="bk-actions">
              <button className="bk-btn" onClick={() => outcome(x.id, 'confirmed')}>Confirm</button>
              <button className="bk-btn bk-btn--ghost" onClick={() => outcome(x.id, 'not_confirmed')}>Not confirmed</button>
              <button className="bk-btn bk-btn--ghost" onClick={() => outcome(x.id, 'inconclusive')}>Inconclusive</button></span>}
          </div>))}
        {art.verification.length === 0 && <p className="bk-small">No verification requested by the customer yet.</p>}
        <form className="bk-form bk-inset" onSubmit={attach}>
          <h4>Attach an independent valuation report</h4>
          <div className="bk-two">
            <Field label="Valuer"><input required value={v.valuer_name} onChange={(e) => setV({ ...v, valuer_name: e.target.value })} /></Field>
            <Field label="Credentials"><input value={v.valuer_credentials} onChange={(e) => setV({ ...v, valuer_credentials: e.target.value })} /></Field>
          </div>
          <div className="bk-two">
            <Field label="Low"><input required inputMode="decimal" value={v.value_low} onChange={(e) => setV({ ...v, value_low: e.target.value })} /></Field>
            <Field label="High"><input required inputMode="decimal" value={v.value_high} onChange={(e) => setV({ ...v, value_high: e.target.value })} /></Field>
          </div>
          <Field label="Currency"><input maxLength={3} value={v.currency} onChange={(e) => setV({ ...v, currency: e.target.value.toUpperCase() })} /></Field>
          <button className="bk-btn">Attach report</button>
        </form>
      </>)}
      <Out r={r} />
    </section>
  );
}

function AppDesk({ api }) {
  const [id, setId] = useState('');
  const [app, setApp] = useState(null);
  const [r, setR] = useState(null);
  const load = async () => { const res = await api.get(`/finance/applications/${id}/`); setR(res.ok ? null : res); setApp(res.ok ? res.data : null); };
  const send = async (status) => {
    setR(await api.post('/webhooks/nmb/', { id: `evt-${newKey()}`, type: 'application.status_changed', data: { reference: app.reference, status, bank_ref: app.bank_ref } }));
    await load();
  };
  return (
    <section className="bk-card">
      <h2>Financing decisions</h2>
      <div className="bk-row"><input value={id} onChange={(e) => setId(e.target.value.trim())} placeholder="Application id" /><button className="bk-btn bk-btn--ghost" onClick={load} disabled={!id}>Load</button></div>
      {app && (<>
        <p><b>{app.requested_amount} {app.currency}</b> · {app.reference} · status <b>{app.status}</b></p>
        <details className="bk-details"><summary>What the bank received (frozen at submission)</summary><pre className="bk-out">{JSON.stringify(app.snapshot, null, 2)}</pre></details>
        <div className="bk-actions">{['under_review', 'info_requested', 'approved', 'declined', 'disbursed'].map((s) => <button key={s} className="bk-btn bk-btn--ghost" onClick={() => send(s)}>{s.replace('_', ' ')}</button>)}</div>
      </>)}
      <Out r={r} />
    </section>
  );
}

function EscrowDesk({ api }) {
  const [id, setId] = useState('');
  const [t, setT] = useState(null);
  const [amt, setAmt] = useState('');
  const [r, setR] = useState(null);
  const load = async () => { const res = await api.get(`/escrow/transactions/${id}/status/`); setR(res.ok ? null : res); if (res.ok) { setT(res.data); setAmt((a) => a || res.data.breakdown.buyer_total); } else setT(null); };
  const ev = async (type, data) => { setR(await api.post('/webhooks/nmb/', { id: `evt-${newKey()}`, type, data })); await load(); };
  const payments = t ? t.actions.flatMap((a) => a.payments) : [];
  return (
    <section className="bk-card">
      <h2>Escrow funding and settlement</h2>
      <div className="bk-row"><input value={id} onChange={(e) => setId(e.target.value.trim())} placeholder="Escrow transaction id" /><button className="bk-btn bk-btn--ghost" onClick={load} disabled={!id}>Load</button></div>
      {t && (<>
        <p><b>{t.breakdown.buyer_total} {t.currency}</b> <small>(price {t.price} + delivery and insurance {t.breakdown.carrier_total}; platform cut {t.breakdown.platform_fee} comes out of the price)</small> · {t.reference} · status <b>{t.status.replace('_', ' ')}</b> {t.simulated && '· simulated'}</p>
        {t.status === 'awaiting_funds' && (
          <div className="bk-inset">
            <p className="bk-small">Buyer’s money has arrived at the bank. Change the amount to test a mismatch: it will be refused and logged for reconciliation.</p>
            <div className="bk-row"><input value={amt} onChange={(e) => setAmt(e.target.value)} aria-label="Amount cleared" />
              <button className="bk-btn" onClick={() => ev('escrow.funds_cleared', { reference: t.reference, amount: amt, currency: t.currency, bank_ref: `BNK-${Date.now()}` })}>Funds cleared</button></div>
          </div>)}
        {payments.length > 0 && (
          <table className="bk-table"><tbody>{payments.map((p) => (
            <tr key={p.id}><td>{p.reference}</td><td>{p.amount} {p.currency}</td><td>{p.status}</td>
              <td className="r">{['created', 'submitted'].includes(p.status) && <><button className="bk-link" onClick={() => ev('payment.settled', { reference: p.reference, amount: p.amount, currency: p.currency, bank_ref: p.bank_ref })}>Settle</button> · <button className="bk-link" onClick={() => ev('payment.failed', { reference: p.reference, reason: 'Sandbox failure' })}>Fail</button></>}</td></tr>))}</tbody></table>)}
        <ol className="bk-timeline">{t.history.map((h, i) => <li key={i}><b>{h.status.replace('_', ' ')}</b><span>{when(h.at)} · {h.actor}</span></li>)}</ol>
      </>)}
      <Out r={r} />
    </section>
  );
}

function Recon({ api }) {
  const [rows, setRows] = useState(null);
  const [r, setR] = useState(null);
  const load = async () => { const res = await api.get('/bank/reconciliation/'); setR(res.ok ? null : res); setRows(res.ok ? res.data.entries : null); };
  return (
    <section className="bk-card">
      <h2>Reconciliation</h2>
      <button className="bk-btn bk-btn--ghost" onClick={load}>Load entries</button>
      {rows && (rows.length === 0 ? <p className="bk-small">No entries yet.</p> : (
        <table className="bk-table"><thead><tr><th>Reference</th><th>Expected</th><th>Bank said</th><th>State</th></tr></thead><tbody>{rows.map((x, i) => (
          <tr key={i}><td>{x.platform_ref}</td><td>{x.expected_amount} {x.currency}</td><td>{x.actual_amount ?? ''}</td><td className={x.state === 'matched' ? '' : x.state === 'awaiting' ? '' : 'bad'}>{x.state.replace('_', ' ')}{x.note ? ` · ${x.note}` : ''}</td></tr>))}</tbody></table>))}
      <Out r={r} />
    </section>
  );
}
CM_EOF_FILE
cat > src/pages/Bank.css <<'CM_EOF_FILE'
.bk{--bg:#f6f4ef;--card:#fff;--ink:#1d1b17;--mut:#6b665c;--line:#e4dfd3;--accent:#1f3a34;--accent-ink:#fff;--good:#1d6b45;--goodbg:#e3f1e9;--warn:#8a5a00;--warnbg:#fbf0d9;--bad:#a3281f;--badbg:#fae4e1;
  min-height:100vh;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:32px clamp(16px,4vw,56px) 80px;width:100%;max-width:none;margin:0}
.bk--wide{max-width:none}
@media (prefers-color-scheme:dark){.bk{--bg:#14130f;--card:#1d1b17;--ink:#efece4;--mut:#a39d90;--line:#34312a;--accent:#9fd1c0;--accent-ink:#10231e;--good:#7fd1a3;--goodbg:#173325;--warn:#f0c068;--warnbg:#33290f;--bad:#f09a92;--badbg:#3a1b18}}
.bk *{box-sizing:border-box}
.bk h1{font:600 clamp(26px,4vw,38px)/1.15 Georgia,"Times New Roman",serif;margin:2px 0 8px}
.bk h2{font:600 20px/1.25 Georgia,serif;margin:0 0 10px}.bk h3{font-size:17px;margin:0 0 2px}.bk h4{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--mut);margin:18px 0 6px}
.bk-head{display:flex;gap:24px;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;margin-bottom:20px}
.bk-eyebrow{font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--mut);margin:0}
.bk-lede{max-width:70ch;color:var(--mut);margin:0}
.bk-session{margin-left:auto;display:flex;flex-direction:column;gap:2px;font-size:14px;text-align:right}.bk-session span{color:var(--mut)}.bk-session code{font-size:12px;word-break:break-all}
.bk-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px;margin:0 0 16px}
.bk-empty{color:var(--mut);text-align:center}
.bk-grid{display:grid;grid-template-columns:minmax(300px,420px) minmax(0,1fr);gap:16px;align-items:start}
@media (max-width:820px){.bk-grid{grid-template-columns:1fr}}
.bk-stack{display:flex;flex-direction:column}
@media (min-width:1280px){.bk-grid .bk-stack{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:16px;align-content:start}.bk-grid .bk-stack .bk-card{margin:0}}
.bk-sub{color:var(--mut);margin:0 0 10px;font-size:14px}.bk-small{font-size:13px;color:var(--mut);margin:6px 0}
.bk-warn{font-size:13px;color:var(--warn);background:var(--warnbg);padding:8px 10px;border-radius:8px;margin:6px 0}
.bk-form{display:flex;flex-direction:column;gap:12px}
.bk-field{display:flex;flex-direction:column;gap:4px;font-size:13px;color:var(--mut)}.bk-field small{font-size:12px}
.bk input:not([type=checkbox]):not([type=file]),.bk select{font:inherit;color:var(--ink);background:transparent;border:1px solid var(--line);border-radius:8px;padding:9px 10px;width:100%;min-width:0}
.bk input:focus,.bk select:focus,.bk button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.bk-two{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media (max-width:520px){.bk-two{grid-template-columns:1fr}}
.bk-row{display:flex;gap:8px;align-items:center}.bk-row input{flex:1}
.bk-party{display:grid;grid-template-columns:2fr 1.2fr 1fr auto;gap:8px;align-items:center}@media (max-width:640px){.bk-party{grid-template-columns:1fr 1fr}}
.bk-btn{font:600 14px/1 system-ui;background:var(--accent);color:var(--accent-ink);border:1px solid var(--accent);border-radius:999px;padding:11px 18px;cursor:pointer;text-decoration:none;display:inline-block}
.bk-btn--ghost{background:transparent;color:var(--accent)}.bk-btn:disabled{opacity:.45;cursor:not-allowed}
.bk-link{background:none;border:0;color:var(--accent);text-decoration:underline;cursor:pointer;font:inherit;font-size:13px;padding:0}
.bk-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px}
.bk-between{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}.bk-grow{flex:1;margin:0}
.bk-chip{display:inline-block;font-size:12px;font-weight:600;padding:3px 9px;border-radius:999px;margin-right:6px}
.bk-chip--good{background:var(--goodbg);color:var(--good)}.bk-chip--warn{background:var(--warnbg);color:var(--warn)}.bk-chip--bad{background:var(--badbg);color:var(--bad)}
.bk-chip--muted{background:var(--line);color:var(--mut)}.bk-chip--sim{border:1px dashed var(--mut);color:var(--mut)}
.bk-tags{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
.bk-tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin-bottom:16px;overflow-x:auto}
.bk-tabs button{background:none;border:0;border-bottom:2px solid transparent;font:600 15px system-ui;color:var(--mut);padding:10px 14px;cursor:pointer;white-space:nowrap}
.bk-tabs button.on{color:var(--ink);border-bottom-color:var(--accent)}
.bk-note{display:flex;justify-content:space-between;gap:12px;padding:10px 14px;border-radius:10px;margin-bottom:16px;font-size:14px}
.bk-note button{background:none;border:0;font-size:20px;cursor:pointer;color:inherit}
.bk-note--good{background:var(--goodbg);color:var(--good)}.bk-note--bad{background:var(--badbg);color:var(--bad)}
.bk-facts{display:grid;gap:6px;margin:8px 0}.bk-facts div{display:flex;gap:12px;align-items:baseline}.bk-facts dt{width:96px;color:var(--mut);font-size:13px}.bk-facts dd{margin:0}
.bk-inset{background:color-mix(in srgb,var(--line) 35%,transparent);border-radius:10px;padding:12px;margin-top:12px}
.bk-fold{all:unset;box-sizing:border-box;width:100%;display:flex;justify-content:space-between;gap:12px;align-items:center;cursor:pointer;flex-wrap:wrap}.bk-fold:focus-visible{outline:2px solid var(--accent)}
.bk-fold small{color:var(--mut);margin-left:6px}
.bk-list{list-style:none;padding:0;margin:0}.bk-list li{padding:4px 0}.bk-list small{color:var(--mut)}
.bk-table{width:100%;border-collapse:collapse;font-size:14px;margin-top:10px}.bk-table td,.bk-table th{padding:7px 6px;border-top:1px solid var(--line);text-align:left;vertical-align:top}.bk-table .r{text-align:right}.bk-table th{font-size:12px;color:var(--mut)}
.bk-table .bad,.bk-out.bad{color:var(--bad)}
.bk-timeline{list-style:none;margin:0;padding:0 0 0 14px;border-left:2px solid var(--line)}.bk-timeline li{padding:4px 0 8px 12px;display:flex;flex-direction:column}.bk-timeline span{font-size:12px;color:var(--mut)}
.bk-split{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:0}.bk-split legend{padding:0 6px;font-weight:600;font-size:14px}
.bk-details summary{cursor:pointer;color:var(--accent);font-size:14px}
.bk-checks{display:flex;gap:16px;flex-wrap:wrap;font-size:14px}
.bk-out{background:#0f1512;color:#cfe9dc;border-radius:10px;padding:12px;font:12px/1.5 ui-monospace,Consolas,monospace;overflow:auto;max-height:280px;white-space:pre-wrap;word-break:break-all;margin:10px 0 0}
.bk code{font-size:12px;word-break:break-all}

.bk-welcome p{max-width:70ch}
.bk-steps{list-style:none;counter-reset:s;padding:0;margin:16px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
.bk-steps li{counter-increment:s;background:color-mix(in srgb,var(--line) 35%,transparent);border-radius:12px;padding:14px 14px 14px 52px;position:relative;display:flex;flex-direction:column;gap:2px}
.bk-steps li::before{content:counter(s);position:absolute;left:14px;top:14px;width:26px;height:26px;border-radius:50%;background:var(--accent);color:var(--accent-ink);font:700 14px/26px system-ui;text-align:center}
.bk-steps span{font-size:14px;color:var(--mut)}
.bk-btn--big{font-size:17px;padding:16px 30px}
.bk-words dl{margin:10px 0 0;display:grid;gap:10px}.bk-words dt{font-weight:600}.bk-words dd{margin:0;color:var(--mut);font-size:14px}
.bk-guide{border-color:var(--accent)}
.bk-who{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.bk-persona{display:flex;flex-direction:column;align-items:flex-start;gap:0;background:transparent;border:1px solid var(--line);border-radius:12px;padding:8px 14px;cursor:pointer;color:var(--ink);font:600 15px system-ui}
.bk-persona small{font:400 12px system-ui;color:var(--mut)}
.bk-persona.on{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}.bk-persona.on small{color:inherit;opacity:.8}
.bk-persona:disabled:not(.on){opacity:.5;cursor:wait}
.bk-next{background:var(--warnbg);color:var(--ink);border-radius:10px;padding:12px 14px;font-size:15px}
.bk-next.done{background:var(--goodbg)}
.bk-demo{display:flex;gap:8px;flex-wrap:wrap;align-items:center;border:1px dashed var(--mut);border-radius:10px;padding:8px 10px;margin-top:12px}
.bk-demo>span{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--mut);font-weight:700}
.bk-btn--demo{background:transparent;color:var(--ink);border:1px dashed var(--accent);padding:9px 14px}

.bk-status{display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin-bottom:16px}
.bk-status code{font-size:13px}
.bk-card p+.bk-btn{margin-top:6px}.bk-checks input{accent-color:var(--accent)}
.bk-check{display:flex;gap:8px;align-items:flex-start;font-size:14px;margin-top:14px}
.bk-money .tot td{font-weight:600;border-top:2px solid var(--line)}
.bk-money small{color:var(--mut);font-weight:400}

.bk-rates{background:color-mix(in srgb,var(--line) 20%,transparent);border:1px dashed var(--line);border-radius:10px;padding:12px;margin-bottom:12px}
.bk-rates h4 small{font-weight:400;color:var(--mut);margin-left:6px}
.bk-four{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
@media(max-width:640px){.bk-four{grid-template-columns:repeat(2,1fr)}}
CM_EOF_FILE
cat > src/pages/bankApi.js <<'CM_EOF_FILE'
// Thin client for the Controlled Motives Open API (/api/v1). No dependencies.
//  - customers: Bearer session token (issued by the bank server)
//  - sandbox console: Ed25519 request signing with WebCrypto (SANDBOX keys only; a real bank signs on its own server)

// In dev the Vite proxy forwards /api to Django, so the base is empty. In production set VITE_API_URL.
export const BASE = import.meta.env.VITE_API_URL || '';
export const V1 = '/api/v1';

const TOKEN_KEY = 'cm_bank_token';
const keep = {
  get: (k) => { try { return sessionStorage.getItem(k) || ''; } catch { return ''; } },
  set: (k, v) => { try { v ? sessionStorage.setItem(k, v) : sessionStorage.removeItem(k); } catch { /* private mode */ } },
};
export const token = {
  get: () => keep.get(TOKEN_KEY),
  set: (t) => keep.set(TOKEN_KEY, t),
};
export const store = keep;

export const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `k-${Date.now()}-${Math.random().toString(16).slice(2)}`);

const log = [];
const listeners = new Set();
export const requestLog = { all: () => log, on: (f) => { listeners.add(f); return () => listeners.delete(f); } };

async function send(method, path, body, headers) {
  const started = performance.now();
  const raw = body === undefined ? undefined : JSON.stringify(body);
  const res = await fetch(`${BASE}${V1}${path}`, { method, headers: { ...(raw ? { 'Content-Type': 'application/json' } : {}), ...headers }, body: raw })
    .catch(() => null);
  let json = null;
  if (res) { try { json = await res.json(); } catch { json = null; } }
  const out = {
    ok: !!res && res.ok,
    status: res ? res.status : 0,
    data: json,
    replay: !!res && res.headers.get('Idempotent-Replay') === 'true',
    error: res && res.ok ? null : !res ? { code: 'network', message: 'Could not reach the server.' }
      : (json && json.error) || (json && json.note ? { code: json.result || 'rejected', message: json.note } : { code: `http_${res.status}`, message: `The server answered ${res.status}.` }),
  };
  log.unshift({ at: new Date(), method, path, status: out.status, ms: Math.round(performance.now() - started), code: out.error && out.error.code, replay: out.replay });
  log.length = Math.min(log.length, 40);
  listeners.forEach((f) => f());
  return out;
}

// ---- customer session -----------------------------------------------------
export function customerApi(tok = token.get()) {
  const h = (post) => ({ Authorization: `Bearer ${tok}`, ...(post ? { 'Idempotency-Key': newKey() } : {}) });
  return {
    get: (path) => send('GET', path, undefined, h(false)),
    post: (path, body, idemKey) => send('POST', path, body ?? {}, { ...h(true), ...(idemKey ? { 'Idempotency-Key': idemKey } : {}) }),
  };
}

// ---- sandbox demo (only works when the server has OPENBANK_SANDBOX_DEMO on) -----
export const demoSession = (persona) => send('POST', '/sandbox/demo-session/', { persona }, {});

export const registerSandboxClient = (publicKey) => send('POST', '/sandbox/register-client/', { public_key: publicKey }, {});

// ---- signed server calls (sandbox console) ---------------------------------
const b64d = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64e = (u8) => btoa(String.fromCharCode(...u8));
const hex = (buf) => [...new Uint8Array(buf)].map((x) => x.toString(16).padStart(2, '0')).join('');
const enc = new TextEncoder();

export const signingSupported = async () => {
  try { await crypto.subtle.generateKey({ name: 'Ed25519' }, false, ['sign']); return true; } catch { return false; }
};

// 32-byte Ed25519 seed -> PKCS8 so WebCrypto will import it.
const PKCS8_PREFIX = Uint8Array.from([0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20]);

export async function newSandboxKeypair() {
  const kp = await crypto.subtle.generateKey({ name: 'Ed25519' }, true, ['sign', 'verify']);
  const pkcs8 = new Uint8Array(await crypto.subtle.exportKey('pkcs8', kp.privateKey));
  const pub = new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey));
  return { privateB64: b64e(pkcs8.slice(pkcs8.length - 32)), publicB64: b64e(pub) };
}

export function signedApi({ keyId, privateB64 }) {
  let keyP;
  const key = () => {
    if (!keyP) {
      const seed = b64d(privateB64);
      const pk = new Uint8Array(PKCS8_PREFIX.length + 32);
      pk.set(PKCS8_PREFIX); pk.set(seed, PKCS8_PREFIX.length);
      keyP = crypto.subtle.importKey('pkcs8', pk, { name: 'Ed25519' }, false, ['sign']);
    }
    return keyP;
  };
  const call = async (method, path, body, idemKey) => {
    const raw = body === undefined ? '' : JSON.stringify(body);
    const full = `${V1}${path}`;
    const ts = String(Math.floor(Date.now() / 1000));
    const nonce = hex(crypto.getRandomValues(new Uint8Array(12)));
    const digest = hex(await crypto.subtle.digest('SHA-256', enc.encode(raw)));
    const canonical = enc.encode(`${ts}\n${nonce}\n${method}\n${full}\n${digest}`);
    const sig = new Uint8Array(await crypto.subtle.sign({ name: 'Ed25519' }, await key(), canonical));
    const headers = { 'X-CM-Key-Id': keyId, 'X-CM-Timestamp': ts, 'X-CM-Nonce': nonce, 'X-CM-Signature': b64e(sig) };
    if (method === 'POST') headers['Idempotency-Key'] = idemKey || newKey();
    return send(method, path, raw ? body : undefined, headers);
  };
  return { get: (p) => call('GET', p), post: (p, b, k) => call('POST', p, b ?? {}, k) };
}

// ---- helpers ----------------------------------------------------------------
export async function sha256File(file) {
  return hex(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()));
}

export const money = (v, ccy) => (v == null ? '' : `${ccy ? `${ccy} ` : ''}${Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
export const when = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '');

// Plain-language messages for the error codes the API returns.
const WORDS = {
  idempotency_key_required: 'Something went wrong sending that. Please try again.',
  session_invalid: 'Your session has ended. Ask the bank to sign you in again.',
  application_incomplete: 'The bank needs a confirmed verification and an independent valuation before it can look at this.',
  funds_not_cleared: 'The bank has not confirmed the buyer’s funds yet, so nothing can be released or refunded.',
  conditions_open: 'Not all release conditions have been confirmed by the buyer yet.',
  maker_checker: 'A second person must approve this. You cannot approve your own request.',
  action_in_flight: 'A release or refund is already in progress.',
  allocation_total: 'The split must add up to exactly 100% (or exactly the price).',
  wrong_state: 'That is not possible at this stage.',
  forbidden: 'You do not have permission to do that.',
  not_found: 'That record could not be found.',
  rate_limited: 'Too many requests. Wait a moment and try again.',
  network: 'Could not reach the server. Check your connection.',
};
export function explain(err) {
  if (!err) return '';
  const base = WORDS[err.code] || err.message || 'That did not work.';
  const d = err.details;
  if (d && d.missing) return `${base} Missing: ${d.missing.map((m) => m.replace(/_/g, ' ')).join(', ')}.`;
  if (d && d.open) return `${base} Open: ${d.open.join(', ')}.`;
  if (err.code === 'validation_error' && d && typeof d === 'object') {
    const parts = Object.entries(d).map(([k, v]) => `${k}: ${[].concat(JSON.stringify(v)).join(' ').replace(/[\[\]"{}]/g, '')}`);
    return `Please check the form. ${parts.join('; ')}`;
  }
  return base;
}
CM_EOF_FILE
echo "Wrote 4 files into src/pages/."
