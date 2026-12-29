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

/* Taxes on a sale: by route, state or province, with the lines that can be recovered and ways to lower the bill. An estimate, never advice. */
const CAT = { painting: 'Hand-painted original (5% GST)', sculpture: 'Original sculpture (5% GST)', other: 'Print, photograph or mixed work (rate to confirm)' };
const SURE = { sourced: ['good', 'Checked'], recalled: ['warn', 'From memory'], unverified: ['bad', 'Placeholder'], 'set in settings': ['muted', 'Your setting'] };

function TaxPanel({ api, price, ccy, delivery, insurance, oc, dc }) {
  const [regions, setRegions] = useState(null);
  const [t, setT] = useState({ os: '', ds: '', cat: 'painting', inc: false, sreg: true, breg: false, adv: '', advBy: 'seller', cmp: false });
  const [res, setRes] = useState(null);
  const [err, setErr] = useState('');
  const [open, setOpen] = useState(false);
  const set = (k, v) => setT((x) => ({ ...x, [k]: v }));
  useEffect(() => {
    if (!open || regions) return undefined;
    let live = true;
    api.get('/escrow/tax/regions/').then((r) => { if (live && r.ok) setRegions(r.data); });
    return () => { live = false; };
  }, [open, regions]); // eslint-disable-line react-hooks/exhaustive-deps
  const pick = (country, want) => {
    const list = regions?.[country] || [];
    if (list.some((r) => r.code === want)) return want;
    return country === 'IN' ? 'MH' : 'ON';
  };
  const os = pick(oc, t.os);
  const ds = pick(dc, t.ds);
  useEffect(() => {
    if (!open || !regions || !(Number(price) > 0)) { setRes(null); return undefined; }
    const h = setTimeout(async () => {
      const q = new URLSearchParams({
        price, delivery_cost: delivery || '0', insurance_cost: insurance || '0', origin_country: oc, origin_region: os, destination_country: dc, destination_region: ds,
        category: t.cat, price_includes_tax: String(t.inc && oc === 'IN' && dc === 'IN'), seller_registered: String(t.sreg), buyer_registered: String(t.breg),
        advisor_percent: t.adv || '0', advisor_paid_by: t.advBy, compare: String(t.cmp),
      });
      const r = await api.get(`/escrow/tax/?${q}`);
      if (r.ok) { setRes(r.data); setErr(''); } else { setRes(null); setErr(r.data?.error?.details ? Object.values(r.data.error.details).flat().join(' ') : r.error?.message || 'Could not work out the taxes.'); }
    }, 400);
    return () => clearTimeout(h);
  }, [open, regions, price, delivery, insurance, oc, dc, os, ds, t.cat, t.inc, t.sreg, t.breg, t.adv, t.advBy, t.cmp]); // eslint-disable-line react-hooks/exhaustive-deps
  const sel = (country, value, key) => (
    <select value={value} onChange={(e) => set(key, e.target.value)} aria-label={key === 'os' ? 'Seller’s state or province' : 'Buyer’s state or province'}>
      {(regions?.[country] || []).map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
    </select>
  );
  const T = res?.totals;
  const crossBorder = oc !== dc;
  return (
    <details className="bk-tax" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary><b>Taxes on this sale</b> <small>(estimate: GST, customs, Canadian sales tax, ways to lower it)</small></summary>
      {!(Number(price) > 0) && <p className="bk-small">Enter the artwork price first.</p>}
      {open && !regions && <p className="bk-small">Loading…</p>}
      {open && regions && (<>
        <p className="bk-small">Route: <b>{oc === 'IN' ? 'India' : 'Canada'} to {dc === 'IN' ? 'India' : 'Canada'}</b>. Change the countries in the delivery section above.</p>
        <div className="bk-two">
          <Field label={`Seller’s ${oc === 'IN' ? 'state or territory' : 'province'}`}>{sel(oc, os, 'os')}</Field>
          <Field label={`Buyer’s ${dc === 'IN' ? 'state or territory' : 'province'}`}>{sel(dc, ds, 'ds')}</Field>
        </div>
        <Field label="What is being sold">
          <select value={t.cat} onChange={(e) => set('cat', e.target.value)}>{Object.entries(CAT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        </Field>
        <div className="bk-two">
          <Field label="Advisor’s commission (% of the price)"><input inputMode="decimal" value={t.adv} onChange={(e) => set('adv', e.target.value)} placeholder="0" /></Field>
          <Field label="Who pays the advisor">
            <select value={t.advBy} onChange={(e) => set('advBy', e.target.value)}><option value="seller">The gallery or seller</option><option value="buyer">The buyer</option></select>
          </Field>
        </div>
        <label className="bk-check"><input type="checkbox" checked={t.sreg} onChange={(e) => set('sreg', e.target.checked)} /> The seller is registered for GST/HST</label>
        <label className="bk-check"><input type="checkbox" checked={t.breg} onChange={(e) => set('breg', e.target.checked)} /> The buyer is a registered business that will use the work commercially (can claim tax credits)</label>
        {oc === 'IN' && dc === 'IN' && <label className="bk-check"><input type="checkbox" checked={t.inc} onChange={(e) => set('inc', e.target.checked)} /> The price already includes GST</label>}
        <label className="bk-check"><input type="checkbox" checked={t.cmp} onChange={(e) => set('cmp', e.target.checked)} /> Compare every {dc === 'IN' ? 'state' : 'province'}</label>
        {err && <p className="bk-warn">{err}</p>}
        {res && (<>
          {res.warnings.map((w) => <p className="bk-warn" key={w}>{w}</p>)}
          <table className="bk-table bk-money" aria-label="Taxes on this sale"><tbody>
            {res.lines.map((l, i) => (
              <tr key={i}><td>{l.label}{' '}<span className={`bk-chip bk-chip--${(SURE[l.confidence] || ['muted'])[0]}`}>{(SURE[l.confidence] || [0, l.confidence])[1]}</span><br />
                <small>{l.heads}{l.payer === 'seller' ? ' · the seller side' : l.kind === 'withholding' ? '' : ' · the buyer'}{l.recoverable ? ' · recoverable' : ''}{l.included_in_price ? ' · inside the price' : ''}</small>
                {l.note && <><br /><small>{l.note}</small></>}</td>
                <td className="r">{money(l.amount, ccy)}</td></tr>
            ))}
            <tr className="tot"><td>Taxes the buyer meets</td><td className="r">{money(T.buyer_taxes, ccy)} <small>({T.buyer_effective_rate}%)</small></td></tr>
            <tr><td>The buyer’s all-in cost <small>(price, taxes, delivery, advisor if the buyer pays)</small></td><td className="r">{money(T.buyer_all_in, ccy)}</td></tr>
            {Number(T.buyer_recoverable) > 0 && <tr><td>Of which a registered buyer gets back</td><td className="r">{money(T.buyer_recoverable, ccy)}</td></tr>}
            {Number(T.seller_taxes) > 0 && <tr><td>Taxes on the seller’s fees <small>(platform fee, advisor)</small></td><td className="r">{money(T.seller_taxes, ccy)}</td></tr>}
            {Number(T.withheld_from_seller) > 0 && <tr><td>Withheld from the seller’s payout <small>(credited, not a cost)</small></td><td className="r">{money(T.withheld_from_seller, ccy)}</td></tr>}
            <tr><td>The seller receives at payout, after fees, taxes and withholding</td><td className="r">{money(T.seller_cash_at_payout, ccy)}</td></tr>
          </tbody></table>
          {res.ways_to_lower.length > 0 && (<>
            <h4>Ways to lower it</h4>
            <ul className="bk-small">{res.ways_to_lower.map((w) => <li key={w.title}><b>{w.title}</b>{w.amount ? ` (${money(w.amount, ccy)})` : ''}. {w.detail}</li>)}</ul>
          </>)}
          {res.compare && (<>
            <h4>Every {dc === 'IN' ? 'state and territory' : 'province and territory'}, cheapest first</h4>
            <div style={{ maxHeight: 280, overflow: 'auto' }}>
              <table className="bk-table" aria-label="Tax by destination"><tbody>
                {res.compare.map((c) => <tr key={c.region}><td>{c.name}<br /><small>{c.heads}</small></td><td className="r">{money(c.buyer_taxes, ccy)} <small>({c.effective_rate}%)</small></td></tr>)}
              </tbody></table>
            </div>
          </>)}
          <p className="bk-small">{res.assumptions.join(' ')} {crossBorder ? 'Foreign-exchange conversion is not modelled; customs convert at their own rate.' : ''}</p>
          <p className="bk-small"><i>{res.disclaimer}</i></p>
        </>)}
      </>)}
    </details>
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
      <TaxPanel api={api} price={price} ccy={ccy} delivery={deliver ? dv.cost : '0'} insurance={deliver ? dv.insurance_cost : '0'} oc={rt.oc} dc={rt.dc} />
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