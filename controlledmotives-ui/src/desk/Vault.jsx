import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { desk, saveBlob } from './api';
import { ErrorNote, Field, day, useAction, useLoad, when } from './ui';

const money = (amount, cur) => `${cur} ${Number(amount).toLocaleString('en-GB', { maximumFractionDigits: 0 })}`;
const perCurrency = (obj) => {
  const entries = Object.entries(obj || {});
  return entries.length ? entries.map(([c, a]) => money(a, c)).join(' · ') : '—';
};
const today = () => new Date().toISOString().slice(0, 10);
const LOCATION_KINDS = [['residence', 'Residence'], ['museum_loan', 'Museum loan'], ['freeport', 'Freeport'], ['storage', 'Storage'], ['studio', 'Studio'], ['other', 'Other']];
const options = (list) => list.map(([v, l]) => <option key={v} value={v}>{l}</option>);

// ── Collections ──────────────────────────────────────────────────────────

export function VaultHome() {
  const { data, error, loading, reload } = useLoad(() => desk('vault/collections/'), []);
  const [form, setForm] = useState({ name: '', principal: '' });
  const [adding, setAdding] = useState(false);
  const { busy, error: formError, run } = useAction();
  const navigate = useNavigate();
  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow">Visible only to you</p><h1>Collection vault</h1></div>
        {!adding && <button className="btn" onClick={() => setAdding(true)}>New collection</button>}
      </header>
      <p className="lede">Where each work is, what it is insured for, what it cost, and what was done to it. One collection per family, trust or entity.</p>
      {adding && (
        <form className="panel grid" onSubmit={(e) => {
          e.preventDefault();
          run(async () => { const c = await desk('vault/collections/', { method: 'POST', body: form }); navigate(`/desk/vault/${c.id}`); });
        }}>
          <Field label="Collection name"><input required maxLength={160} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Whose collection" hint="Optional: a family, trust or company."><input maxLength={160} value={form.principal} onChange={(e) => setForm({ ...form, principal: e.target.value })} /></Field>
          <div className="wide actions"><button className="btn" disabled={busy}>Create</button><button type="button" className="linkish" onClick={() => setAdding(false)}>Cancel</button><ErrorNote>{formError}</ErrorNote></div>
        </form>
      )}
      <ErrorNote>{error}</ErrorNote>
      {loading && <p className="muted">Opening the vault…</p>}
      {data?.length === 0 && !adding && <div className="empty"><p>No collections yet. Create one, add the places its works are kept, then record each work.</p></div>}
      <ul className="rows">
        {data?.map((c) => (
          <li key={c.id}><Link to={`/desk/vault/${c.id}`}>
            <span className="grow"><strong>{c.name}</strong><small>{c.principal || 'No principal named'} · {c.holding_count} work{c.holding_count === 1 ? '' : 's'}</small></span>
            <time>Insured {perCurrency(c.totals.insured)}</time>
          </Link></li>
        ))}
      </ul>
      <button className="linkish" onClick={reload}>Refresh</button>
    </section>
  );
}

function AddLocation({ id, onDone }) {
  const [form, setForm] = useState({ kind: 'residence', name: '', city: '', country: '', custodian: '' });
  const { busy, error, run } = useAction();
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  return (
    <form className="panel grid" onSubmit={(e) => { e.preventDefault(); run(async () => { await desk(`vault/collections/${id}/locations/`, { method: 'POST', body: form }); await onDone(); }); }}>
      <Field label="Type"><select {...bind('kind')}>{options(LOCATION_KINDS)}</select></Field>
      <Field label="Name"><input required maxLength={160} {...bind('name')} placeholder="Chelsea house, Tate loan, Geneva Freeport" /></Field>
      <Field label="City"><input {...bind('city')} /></Field>
      <Field label="Country"><input {...bind('country')} /></Field>
      <Field label="Custodian or contact" wide><input {...bind('custodian')} /></Field>
      <div className="wide actions"><button className="btn" disabled={busy}>Add location</button><ErrorNote>{error}</ErrorNote></div>
    </form>
  );
}

function AddHolding({ id, locations, onDone }) {
  const inventory = useLoad(() => desk('works/'), []);
  const [form, setForm] = useState({ from_work: '', artist_name: '', title: '', year: '', medium: '', dimensions: '', location: '', acquired_on: '', acquired_from: '', cost_basis: '', cost_currency: 'USD' });
  const { busy, error, run } = useAction();
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  const submit = (e) => {
    e.preventDefault();
    run(async () => {
      const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ''));
      await desk(`vault/collections/${id}/holdings/`, { method: 'POST', body });
      await onDone();
    });
  };
  const copying = !!form.from_work;
  return (
    <form className="panel grid" onSubmit={submit}>
      {inventory.data?.length > 0 && (
        <Field label="Start from a work in your inventory" hint="Copies artist, title, medium, size and provenance. You can still override them." wide>
          <select {...bind('from_work')}><option value="">None: enter details below</option>
            {inventory.data.map((w) => <option key={w.id} value={w.id}>{w.artist_name}, {w.title}</option>)}</select>
        </Field>
      )}
      <Field label="Artist"><input required={!copying} {...bind('artist_name')} /></Field>
      <Field label="Title"><input required={!copying} {...bind('title')} /></Field>
      <Field label="Year"><input type="number" min="1000" max="2100" {...bind('year')} /></Field>
      <Field label="Medium"><input {...bind('medium')} /></Field>
      <Field label="Dimensions"><input {...bind('dimensions')} /></Field>
      <Field label="Where it is now"><select {...bind('location')}><option value="">Not recorded</option>{locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select></Field>
      <Field label="Acquired on"><input type="date" max={today()} {...bind('acquired_on')} /></Field>
      <Field label="Acquired from"><input {...bind('acquired_from')} /></Field>
      <Field label="Cost basis"><input type="number" min="0" step="0.01" {...bind('cost_basis')} /></Field>
      <Field label="Cost currency"><input maxLength={3} {...bind('cost_currency')} /></Field>
      <div className="wide actions"><button className="btn" disabled={busy}>Add to vault</button><ErrorNote>{error}</ErrorNote></div>
    </form>
  );
}

function LenderPack({ id, name, holdings }) {
  const eligible = holdings.filter((h) => h.status !== 'sold');
  const [picked, setPicked] = useState(() => new Set());
  const [form, setForm] = useState({ lender: '', consent_name: '', consent_date: today(), include_cost: false, format: 'pdf' });
  const { busy, error, run } = useAction();
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  const toggle = (hid) => setPicked((prev) => { const n = new Set(prev); if (n.has(hid)) n.delete(hid); else n.add(hid); return n; });
  const submit = (e) => {
    e.preventDefault();
    return run(async () => {
      const blob = await desk(`vault/collections/${id}/lender-pack/`, {
        method: 'POST', blob: true, body: { ...form, holdings: [...picked] } });
      saveBlob(blob, `${name} lender pack.${form.format}`);
    });
  };
  return (
    <form className="panel grid" onSubmit={submit}>
      <h3 className="wide">Lender information pack</h3>
      <p className="wide muted">Choose the works, say who the pack is for, and record that the owner agreed to share them. The file is built here for you to send yourself; nothing is sent from the platform. Private notes are never included, and cost basis stays out unless you tick it.</p>
      <fieldset className="wide pick-list">
        <legend>Works to include</legend>
        {eligible.length === 0 && <p className="muted">No works to include.</p>}
        {eligible.length > 1 && <button type="button" className="linkish" onClick={() => setPicked(picked.size === eligible.length ? new Set() : new Set(eligible.map((h) => h.id)))}>{picked.size === eligible.length ? 'Clear selection' : 'Select all'}</button>}
        {eligible.map((h) => (
          <label key={h.id} className="check"><input type="checkbox" checked={picked.has(h.id)} onChange={() => toggle(h.id)} />
            <span>{h.artist_name}, <em>{h.title}</em>{h.insured ? ` · insured ${money(h.insured.amount, h.insured.currency)}` : ' · no insurance value'}</span></label>
        ))}
      </fieldset>
      <Field label="Prepared for (lender)"><input required maxLength={160} value={form.lender} onChange={set('lender')} placeholder="e.g. Example Bank, Private Banking" /></Field>
      <Field label="Owner who agreed to share" hint="Typed name of the collector or the person authorised to agree."><input required maxLength={160} value={form.consent_name} onChange={set('consent_name')} /></Field>
      <Field label="Date they agreed"><input type="date" required max={today()} value={form.consent_date} onChange={set('consent_date')} /></Field>
      <Field label="File type"><select value={form.format} onChange={set('format')}><option value="pdf">PDF pack</option><option value="csv">Spreadsheet (CSV)</option></select></Field>
      <label className="check wide"><input type="checkbox" checked={form.include_cost} onChange={set('include_cost')} /><span>Include what the owner paid (cost basis)</span></label>
      <p className="wide muted">The pack repeats what you recorded and says so. It is not a valuation or a title opinion.</p>
      <div className="wide actions"><button className="btn" disabled={busy || picked.size === 0}>Create pack ({picked.size} work{picked.size === 1 ? '' : 's'})</button><ErrorNote>{error}</ErrorNote></div>
    </form>
  );
}

const INSURANCE = { current: ['Current', 'ok'], review_due: ['Over 3 years old', 'warn'], missing: ['No insurance value', 'warn'] };

export function CollectionView() {
  const { id } = useParams();
  const { data, error, loading, reload } = useLoad(() => desk(`vault/collections/${id}/`), [id]);
  const [panel, setPanel] = useState('');
  const exportAction = useAction();
  if (loading) return <p className="muted">Opening the collection…</p>;
  if (!data) return <ErrorNote>{error}</ErrorNote>;
  const t = data.totals;
  const done = async () => { setPanel(''); await reload(); };
  const download = (fmt) => exportAction.run(async () => saveBlob(await desk(`vault/collections/${id}/schedule.${fmt}`, { blob: true }), `${data.name} schedule.${fmt}`));
  const sorted = [...data.holdings].sort((a, b) => (a.status === 'sold') - (b.status === 'sold'));

  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow"><Link to="/desk/vault">Vault</Link>{data.principal && ` · ${data.principal}`}</p><h1>{data.name}</h1></div>
        <div className="actions">
          <button className="btn quiet" onClick={() => setPanel(panel === 'pack' ? '' : 'pack')}>Lender pack</button>
          <button className="btn quiet" onClick={() => setPanel(panel === 'loc' ? '' : 'loc')}>Add location</button>
          <button className="btn" onClick={() => setPanel(panel === 'work' ? '' : 'work')}>Add work</button>
        </div>
      </header>
      <dl className="figures">
        <div><dt>Works held</dt><dd>{data.holdings.filter((h) => h.status !== 'sold').length}</dd></div>
        <div><dt>Insured value</dt><dd className="small-dd">{perCurrency(t.insured)}</dd></div>
        <div><dt>Cost basis</dt><dd className="small-dd">{perCurrency(t.cost)}</dd></div>
        <div><dt>Market value on record</dt><dd className="small-dd">{perCurrency(t.market)}</dd></div>
      </dl>
      <p className="muted">Currencies are never added together. Totals use each work’s latest recorded value.</p>
      {panel === 'pack' && <LenderPack id={id} name={data.name} holdings={data.holdings} />}
      {panel === 'loc' && <AddLocation id={id} onDone={done} />}
      {panel === 'work' && <AddHolding id={id} locations={data.locations} onDone={done} />}
      <ErrorNote>{error || exportAction.error}</ErrorNote>

      <div className="section-head"><h2>Where the works are</h2></div>
      {data.locations.length === 0 && <div className="empty"><p>Add the places this collection’s works are kept: homes, museum loans, freeports.</p></div>}
      <ul className="rows plain">
        {data.locations.map((l) => {
          const s = t.by_location[l.id] || { count: 0, insured: {} };
          return (
            <li key={l.id} className="whisper"><div className="whisper-head">
              <span className="tag">{LOCATION_KINDS.find(([k]) => k === l.kind)?.[1]}</span>
              <span className="grow"><strong>{l.name}</strong><small>{[l.city, l.country, l.custodian].filter(Boolean).join(' · ') || 'No address recorded'}</small></span>
              <span className="muted">{s.count} work{s.count === 1 ? '' : 's'} · {perCurrency(s.insured)}</span>
            </div></li>
          );
        })}
        {(t.by_location[''] || null) && <li className="whisper"><div className="whisper-head"><span className="tag">None</span><span className="grow"><strong>Location not recorded</strong></span><span className="muted">{t.by_location[''].count} works</span></div></li>}
      </ul>

      <div className="section-head"><h2>Works</h2>
        <div className="actions"><button className="linkish" disabled={exportAction.busy} onClick={() => download('pdf')}>Insurance schedule (PDF)</button>
          <button className="linkish" disabled={exportAction.busy} onClick={() => download('csv')}>Spreadsheet (CSV)</button></div></div>
      {data.holdings.length === 0 && <div className="empty"><p>No works recorded yet.</p></div>}
      <ul className="rows">
        {sorted.map((h) => {
          const [label, tone] = INSURANCE[h.insurance_status];
          return (
            <li key={h.id}><Link to={`/desk/vault/holdings/${h.id}`}>
              <span className="grow"><strong>{h.artist_name}</strong> <em>{h.title}{h.year ? `, ${h.year}` : ''}</em>
                <small>{h.location_name || 'Location not recorded'} · {h.status_label}</small></span>
              <span className="right">
                {h.insured ? money(h.insured.amount, h.insured.currency) : '—'}
                <small className={tone}>{h.status === 'sold' ? '' : label}</small>
                {h.open_checks > 0 && <small className="warn">{h.open_checks} open check{h.open_checks > 1 ? 's' : ''}</small>}
              </span>
            </Link></li>
          );
        })}
      </ul>
    </section>
  );
}

// ── One work ─────────────────────────────────────────────────────────────

function Valuations({ id, items, onChange }) {
  const [form, setForm] = useState({ kind: 'insurance', amount: '', currency: 'USD', as_of: today(), appraiser: '' });
  const { busy, error, run } = useAction();
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  return (
    <div>
      <h2>Valuations</h2>
      <table><tbody>
        {items.map((v) => (
          <tr key={v.id}><th scope="row">{v.kind.replace('_', ' ')}</th><td>{money(v.amount, v.currency)}</td><td>{day(v.as_of)}</td><td>{v.appraiser}</td>
            <td><button className="linkish danger" onClick={() => window.confirm('Delete this valuation?') && run(async () => { await desk(`vault/valuations/${v.id}/`, { method: 'DELETE' }); await onChange(); })}>Delete</button></td></tr>
        ))}
        {items.length === 0 && <tr><td className="muted">None recorded.</td></tr>}
      </tbody></table>
      <form className="grid" onSubmit={(e) => { e.preventDefault(); run(async () => { await desk(`vault/holdings/${id}/valuations/`, { method: 'POST', body: form }); setForm({ ...form, amount: '', appraiser: '' }); await onChange(); }); }}>
        <Field label="Type"><select {...bind('kind')}><option value="insurance">Insurance</option><option value="market">Market</option><option value="appraisal">Appraisal</option><option value="auction_estimate">Auction estimate</option></select></Field>
        <Field label="Amount"><input type="number" required min="1" step="0.01" {...bind('amount')} /></Field>
        <Field label="Currency"><input maxLength={3} required {...bind('currency')} /></Field>
        <Field label="As of"><input type="date" required max={today()} {...bind('as_of')} /></Field>
        <Field label="Appraiser or insurer" wide><input {...bind('appraiser')} /></Field>
        <div className="wide actions"><button className="btn quiet" disabled={busy}>Record valuation</button><ErrorNote>{error}</ErrorNote></div>
      </form>
    </div>
  );
}

function ConditionLog({ id, items, onChange }) {
  const [form, setForm] = useState({ kind: 'inspection', on: today(), by: '', summary: '', cost: '' });
  const { busy, error, run } = useAction();
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  return (
    <div>
      <h2>Condition and restoration</h2>
      <ul className="rows plain">
        {items.map((e) => <li key={e.id} className="whisper"><strong>{e.kind.replace('_', ' ')}</strong> <span className="muted">{day(e.on)}{e.by ? ` · ${e.by}` : ''}{e.cost ? ` · ${money(e.cost, e.currency)}` : ''}</span><p>{e.summary}</p></li>)}
        {items.length === 0 && <li className="muted">Nothing logged.</li>}
      </ul>
      <form className="grid" onSubmit={(e) => { e.preventDefault(); run(async () => { await desk(`vault/holdings/${id}/log/`, { method: 'POST', body: { ...form, cost: form.cost || null } }); setForm({ ...form, summary: '', cost: '' }); await onChange(); }); }}>
        <Field label="Entry"><select {...bind('kind')}><option value="inspection">Condition inspection</option><option value="restoration">Restoration</option><option value="damage">Damage or incident</option><option value="conservation_note">Conservation note</option></select></Field>
        <Field label="Date"><input type="date" required max={today()} {...bind('on')} /></Field>
        <Field label="By"><input {...bind('by')} /></Field>
        <Field label="Cost (optional)"><input type="number" min="0" step="0.01" {...bind('cost')} /></Field>
        <Field label="What was found or done" wide><textarea required rows={3} {...bind('summary')} /></Field>
        <div className="wide actions"><button className="btn quiet" disabled={busy}>Add entry</button><ErrorNote>{error}</ErrorNote></div>
      </form>
    </div>
  );
}

const RESULT_TONE = { no_flags: 'ok', review: 'warn', hit: 'danger', pending: 'muted' };

function CheckCard({ c, onChange }) {
  const [deciding, setDeciding] = useState(false);
  const [form, setForm] = useState({ decision: 'cleared', note: '' });
  const { busy, error, run } = useAction();
  const screened = c.detail?.screened || [];
  return (
    <article className="recipient">
      <header><div><h3>{c.kind_label}</h3><small>{when(c.run_at)}{c.reference ? ` · ref ${c.reference}` : ''}</small></div>
        <span className={`tag ${RESULT_TONE[c.result]}`}>{c.result_label}</span></header>
      <p>{c.summary}</p>
      {screened.filter((s) => s.matches.length).map((s) => (
        <div key={s.name} className="enquiry"><div><strong>{s.name}</strong>
          {s.matches.map((m) => <p key={m.ref + m.name}>{m.name} · {m.source} {m.ref} · similarity {Math.round(m.score * 100)}%</p>)}</div></div>
      ))}
      {c.detail?.lists && <small className="muted">Screened names: {screened.map((s) => s.name).join(', ') || 'none'}</small>}
      {c.disposition && <p className="notice"><strong>{c.disposition === 'cleared' ? 'Reviewed and cleared' : c.disposition === 'escalated' ? 'Escalated' : 'Confirmed as a match'}</strong> on {when(c.disposed_at)}: {c.disposition_note}</p>}
      {c.result !== 'no_flags' && (!c.disposition || c.disposition === 'escalated') && !deciding && <button className="btn quiet" onClick={() => setDeciding(true)}>Record your decision</button>}
      {deciding && (
        <form className="grid" onSubmit={(e) => { e.preventDefault(); run(async () => { await desk(`vault/checks/${c.id}/disposition/`, { method: 'POST', body: form }); setDeciding(false); await onChange(); }); }}>
          <Field label="Decision"><select value={form.decision} onChange={(e) => setForm({ ...form, decision: e.target.value })}><option value="cleared">Reviewed: not a match, or resolved</option><option value="escalated">Escalate to counsel or compliance</option><option value="confirmed">Confirmed as a match</option></select></Field>
          <Field label="Your reasoning" hint="Kept on the file." wide><textarea required minLength={10} rows={3} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></Field>
          <div className="wide actions"><button className="btn" disabled={busy}>Save decision</button><button type="button" className="linkish" onClick={() => setDeciding(false)}>Cancel</button><ErrorNote>{error}</ErrorNote></div>
        </form>
      )}
    </article>
  );
}

function DueDiligence({ id, data, onChange }) {
  const [mode, setMode] = useState('');
  const [names, setNames] = useState(data.suggested_names.join('\n'));
  const [alr, setAlr] = useState({ outcome: 'no_match', reference: '', searched_on: today() });
  const [ticks, setTicks] = useState({});
  const { busy, error, run } = useAction();
  const post = (body) => run(async () => { await desk(`vault/holdings/${id}/checks/`, { method: 'POST', body }); setMode(''); await onChange(); });
  const nazi = data.gaps.some((g) => g.nazi_era);
  return (
    <div>
      <h2>Due diligence</h2>
      <p className="lede">These checks help you build a file. None of them proves title, authenticity or that a person is not sanctioned, and none clears a person for you.</p>
      {data.gaps.length > 0 && <p className="notice"><strong>Only you see this.</strong> No owner is recorded for {data.gaps.map((g) => `${g.from_year}–${g.to_year}`).join(', ')}.{nazi && ' One gap overlaps 1933–1945, which for a work made before 1946 usually needs specific documentation.'}</p>}
      <div className="actions">
        <button className="btn quiet" disabled={busy} onClick={() => post({ kind: 'provenance' })}>Check provenance gaps</button>
        <button className="btn quiet" onClick={() => setMode(mode === 'sanctions' ? '' : 'sanctions')}>Screen names</button>
        <button className="btn quiet" onClick={() => setMode(mode === 'alr' ? '' : 'alr')}>Record an ALR search</button>
        <button className="btn quiet" onClick={() => setMode(mode === 'title' ? '' : 'title')}>Title checklist</button>
      </div>
      <ErrorNote>{error}</ErrorNote>
      {mode === 'sanctions' && (
        <form className="panel" onSubmit={(e) => { e.preventDefault(); post({ kind: 'sanctions', names: names.split('\n').map((n) => n.trim()).filter(Boolean) }); }}>
          <Field label="Names to screen, one per line" hint={data.lists.length ? `Lists loaded: ${data.lists.map((l) => `${l.source} (${l.list_date})`).join(', ')}. Add the seller, intermediaries and the buyer.` : 'No sanctions list is loaded on this server yet. Ask the operator to load one.'}>
            <textarea rows={5} required value={names} onChange={(e) => setNames(e.target.value)} />
          </Field>
          <button className="btn" disabled={busy || !data.lists.length}>Screen</button>
        </form>
      )}
      {mode === 'alr' && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); post({ kind: 'alr', ...alr }); }}>
          <p className="wide muted">The platform does not query the Art Loss Register. Search it yourself or through your usual route, then record the result here.</p>
          <Field label="Outcome"><select value={alr.outcome} onChange={(e) => setAlr({ ...alr, outcome: e.target.value })}><option value="no_match">No match on the certificate</option><option value="possible_match">Possible match</option><option value="pending">Search requested, pending</option></select></Field>
          <Field label="Certificate reference"><input value={alr.reference} onChange={(e) => setAlr({ ...alr, reference: e.target.value })} /></Field>
          <Field label="Date searched"><input type="date" max={today()} value={alr.searched_on} onChange={(e) => setAlr({ ...alr, searched_on: e.target.value })} /></Field>
          <div className="wide"><button className="btn" disabled={busy}>Record</button></div>
        </form>
      )}
      {mode === 'title' && (
        <form className="panel" onSubmit={(e) => { e.preventDefault(); post({ kind: 'title', items: ticks }); }}>
          {data.checklist.map((i) => <label className="check" key={i.key}><input type="checkbox" checked={!!ticks[i.key]} onChange={(e) => setTicks({ ...ticks, [i.key]: e.target.checked })} /><span>{i.label}</span></label>)}
          <button className="btn" disabled={busy}>Save checklist</button>
        </form>
      )}
      {data.checks.map((c) => <CheckCard key={c.id} c={c} onChange={onChange} />)}
    </div>
  );
}

const SEAL = { pending: 'Waiting to be published', batched: 'Batched, awaiting the transaction', anchored: 'Anchored' };

function Seals({ id }) {
  const { data, error, reload } = useLoad(() => desk(`vault/holdings/${id}/seals/`), [id]);
  const { busy, error: actionError, run } = useAction();
  const seal = () => run(async () => { await desk(`vault/holdings/${id}/seals/`, { method: 'POST', body: {} }); await reload(); });
  const proof = (sid) => run(async () => saveBlob(await desk(`vault/seals/${sid}/proof.json`, { blob: true }), 'provenance-proof.json'));
  const waiting = (data || []).some((x) => x.status === 'pending');
  return (
    <div>
      <div className="section-head"><h2>Tamper-evident seal</h2>
        <button className="btn quiet" disabled={busy || waiting} onClick={seal}>{waiting ? 'A seal is waiting' : 'Seal this record'}</button></div>
      <p className="muted">Fixes this work’s identity, acquisition and provenance as they stand today. Only a fingerprint is ever published, so nothing about the work or the owner is visible to anyone. It later proves the record existed unchanged; it does not prove ownership or transfer title.</p>
      <ErrorNote>{error || actionError}</ErrorNote>
      <table><tbody>
        {(data || []).map((x) => (
          <tr key={x.id}>
            <th scope="row">{day(x.sealed_at)}</th>
            <td>{SEAL[x.status]}{x.status === 'anchored' && x.tx_hash ? ` · block ${x.block_number}` : ''}
              {x.changed_since && <small className="warn">Record edited since this seal</small>}</td>
            <td className="right">{x.status === 'anchored' && <button className="linkish" disabled={busy} onClick={() => proof(x.id)}>Download proof</button>}</td>
          </tr>
        ))}
        {data && data.length === 0 && <tr><td className="muted">Not sealed yet.</td></tr>}
      </tbody></table>
    </div>
  );
}

export function HoldingView() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useLoad(() => desk(`vault/holdings/${id}/`), [id]);
  const [move, setMove] = useState({ location: '', reason: '' });
  const [status, setStatus] = useState('');
  const action = useAction();
  if (loading) return <p className="muted">Opening the record…</p>;
  if (!data) return <ErrorNote>{error}</ErrorNote>;
  const h = data.holding;
  const [insLabel, insTone] = INSURANCE[data.insurance_status];
  const patch = (body) => action.run(async () => { await desk(`vault/holdings/${id}/`, { method: 'PATCH', body }); await reload(); });

  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow"><Link to="/desk/vault">Vault</Link> · <Link to={`/desk/vault/${data.collection.id}`}>{data.collection.name}</Link></p>
          <h1>{h.artist_name}, <em>{h.title}</em></h1>
          <p className="muted">{[h.year, h.medium, h.dimensions].filter(Boolean).join(' · ')}</p></div>
        <button className="linkish danger" onClick={() => window.confirm('Remove this work from the vault? Its history stays on file but it will no longer appear.') && action.run(async () => { await desk(`vault/holdings/${id}/`, { method: 'DELETE' }); navigate(`/desk/vault/${data.collection.id}`); })}>Remove from vault</button>
      </header>
      <ErrorNote>{action.error}</ErrorNote>
      <dl className="figures">
        <div><dt>Status</dt><dd className="small-dd">{data.locations.length || h.status ? h.status.replace('_', ' ') : ''}</dd></div>
        <div><dt>Cost basis</dt><dd className="small-dd">{h.cost_basis ? money(h.cost_basis, h.cost_currency) : '—'}</dd></div>
        <div><dt>Insurance value</dt><dd className="small-dd">{data.valuations.find((v) => v.kind === 'insurance') ? money(data.valuations.find((v) => v.kind === 'insurance').amount, data.valuations.find((v) => v.kind === 'insurance').currency) : '—'}<small className={insTone}>{insLabel}</small></dd></div>
        <div><dt>Acquired</dt><dd className="small-dd">{h.acquired_on ? day(h.acquired_on) : '—'}<small>{h.acquired_from}</small></dd></div>
      </dl>

      <div className="panel grid">
        <Field label="Status"><select value={status || h.status} onChange={(e) => { setStatus(e.target.value); patch({ status: e.target.value }); }}><option value="held">Held</option><option value="on_loan">On loan</option><option value="in_transit">In transit</option><option value="sold">Sold</option></select></Field>
        <Field label="Move to"><select value={move.location} onChange={(e) => setMove({ ...move, location: e.target.value })}><option value="">Choose a location</option>{data.locations.filter((l) => l.id !== h.location).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select></Field>
        <Field label="Reason for the move" wide><input value={move.reason} onChange={(e) => setMove({ ...move, reason: e.target.value })} placeholder="Optional" /></Field>
        <div className="wide actions"><button className="btn quiet" disabled={!move.location || action.busy} onClick={() => { patch({ location: move.location, move_reason: move.reason }); setMove({ location: '', reason: '' }); }}>Record move</button>
          <span className="muted">Now at: {data.locations.find((l) => l.id === h.location)?.name || 'not recorded'}</span></div>
      </div>

      <h2>Chain of custody</h2>
      <table><tbody>
        {data.movements.map((m) => <tr key={m.id}><th scope="row">{day(m.moved_on)}</th><td>{m.from ? `${m.from} → ` : ''}{m.to || 'Unassigned'}</td><td>{m.reason}{m.expected_return ? ` · due back ${day(m.expected_return)}` : ''}</td></tr>)}
        {data.movements.length === 0 && <tr><td className="muted">No moves recorded.</td></tr>}
      </tbody></table>

      <Valuations id={id} items={data.valuations} onChange={reload} />
      <ConditionLog id={id} items={data.log} onChange={reload} />
      <DueDiligence id={id} data={data} onChange={reload} />
      <Seals id={id} />
    </section>
  );
}