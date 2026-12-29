import { useState } from 'react';

import { desk } from './api';
import { ErrorNote, Field, day, useAction, useLoad, when } from './ui';

const TONE = { verified: 'ok', in_review: 'warn', rejected: 'danger', expired: 'danger', not_started: 'muted' };
const today = () => new Date().toISOString().slice(0, 10);

function Card({ p, onChange }) {
  const [mode, setMode] = useState('');
  const [prov, setProv] = useState({ provider: p.provider, provider_ref: p.provider_ref });
  const [ver, setVer] = useState({ status: 'verified', verified_on: today(), expires_on: '' });
  const [share, setShare] = useState({ to_email: '', days: 14 });
  const { busy, error, run } = useAction();
  const send = (path, body, method = 'PATCH') => run(async () => { await desk(path, { method, body }); setMode(''); await onChange(); });
  return (
    <article className="recipient">
      <header><div><h3>{p.subject_name}</h3><small>{p.subject_type === 'entity' ? 'Entity' : 'Individual'}{p.country ? ` · ${p.country}` : ''}</small></div>
        <span className={`tag ${TONE[p.status]}`}>{p.status_label}</span></header>
      <p className="muted">{p.provider ? `${p.provider}${p.provider_ref ? ` · ref ${p.provider_ref}` : ''}` : 'No provider recorded'}
        {p.verified_on && ` · verified ${day(p.verified_on)}`}{p.expires_on && ` · expires ${day(p.expires_on)}`}{p.source && ` · ${p.source_label}`}</p>
      <div className="actions">
        <button className="linkish" onClick={() => setMode(mode === 'prov' ? '' : 'prov')}>Provider</button>
        <button className="linkish" onClick={() => setMode(mode === 'ver' ? '' : 'ver')}>Record a result</button>
        <button className="linkish" onClick={() => setMode(mode === 'share' ? '' : 'share')}>Share status</button>
        <button className="linkish danger" onClick={() => window.confirm('Delete this passport and its shares?') && send(`passports/${p.id}/`, {}, 'DELETE')}>Delete</button>
      </div>
      {mode === 'prov' && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); send(`passports/${p.id}/`, prov); }}>
          <Field label="KYC provider"><input value={prov.provider} onChange={(e) => setProv({ ...prov, provider: e.target.value })} /></Field>
          <Field label="Provider’s reference" hint="A signed update from the provider’s webhook uses this to find the record."><input value={prov.provider_ref} onChange={(e) => setProv({ ...prov, provider_ref: e.target.value })} /></Field>
          <div className="wide"><button className="btn quiet" disabled={busy}>Save</button></div>
        </form>
      )}
      {mode === 'ver' && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); send(`passports/${p.id}/`, { ...ver, expires_on: ver.expires_on || undefined }); }}>
          <p className="wide muted">Record what your provider told you. This is labelled as your record, not the provider’s.</p>
          <Field label="Result"><select value={ver.status} onChange={(e) => setVer({ ...ver, status: e.target.value })}><option value="verified">Verified</option><option value="in_review">In review</option><option value="rejected">Rejected</option></select></Field>
          <Field label="Verified on"><input type="date" max={today()} value={ver.verified_on} onChange={(e) => setVer({ ...ver, verified_on: e.target.value })} /></Field>
          <Field label="Expires on"><input type="date" value={ver.expires_on} onChange={(e) => setVer({ ...ver, expires_on: e.target.value })} /></Field>
          <div className="wide"><button className="btn quiet" disabled={busy}>Record</button></div>
        </form>
      )}
      {mode === 'share' && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); send(`passports/${p.id}/shares/`, share, 'POST'); }}>
          <Field label="Recipient’s email"><input type="email" required value={share.to_email} onChange={(e) => setShare({ ...share, to_email: e.target.value })} /></Field>
          <Field label="Days (1 to 30)"><input type="number" min="1" max="30" value={share.days} onChange={(e) => setShare({ ...share, days: e.target.value })} /></Field>
          <p className="wide muted">They see status, provider and dates only. No documents are held here. They must sign in as a member with this address.</p>
          <div className="wide"><button className="btn quiet" disabled={busy}>Share</button></div>
        </form>
      )}
      <ErrorNote>{error}</ErrorNote>
      {p.shares.length > 0 && (
        <table><tbody>{p.shares.map((s) => (
          <tr key={s.id}><th scope="row">{s.to_email}</th><td>{s.active ? `until ${when(s.expires_at)}` : 'Ended'}</td><td>{s.views} view{s.views === 1 ? '' : 's'}</td>
            <td>{s.active && <button className="linkish danger" onClick={() => send(`passport-shares/${s.id}/`, {}, 'DELETE')}>Revoke</button>}</td></tr>
        ))}</tbody></table>
      )}
    </article>
  );
}

function SharedWithMe() {
  const { data } = useLoad(() => desk('passports/shared-with-me/'), []);
  const [open, setOpen] = useState(null);
  const { error, run } = useAction();
  const [view, setView] = useState(null);
  if (!data?.length) return null;
  return (
    <div>
      <div className="section-head"><h2>Shared with you</h2></div>
      <ul className="rows">{data.map((s) => (
        <li key={s.id}><button className="rowbtn" onClick={() => run(async () => { setOpen(s.id); setView(await desk(`passports/shared/${s.id}/`)); })}>
          <span className="grow"><strong>{s.subject_name}</strong><small>From {s.from} · until {when(s.expires_at)}</small></span></button></li>
      ))}</ul>
      <ErrorNote>{error}</ErrorNote>
      {view && open && (
        <div className="panel"><h3>{view.subject_name}</h3>
          <p><span className={`tag ${TONE[view.status]}`}>{view.status_label}</span> {view.source_label}</p>
          <p className="muted">{view.provider}{view.verified_on && ` · verified ${day(view.verified_on)}`}{view.expires_on && ` · expires ${day(view.expires_on)}`}</p>
          <p className="notice">{view.note}</p></div>
      )}
    </div>
  );
}

export default function Passports() {
  const { data, error, loading, reload } = useLoad(() => desk('passports/'), []);
  const [form, setForm] = useState({ subject_name: '', subject_type: 'individual', country: '' });
  const [adding, setAdding] = useState(false);
  const { busy, error: formError, run } = useAction();
  return (
    <section>
      <header className="page-head"><div><p className="eyebrow">Visible only to you</p><h1>KYC passports</h1></div>
        {!adding && <button className="btn" onClick={() => setAdding(true)}>New passport</button>}</header>
      <p className="lede">One reusable record per client or entity: who verified them, when, and until when. You can share the status with another member for a limited time. No identity documents are stored here, and a passport is a record, not a clearance.</p>
      {adding && (
        <form className="panel grid" onSubmit={(e) => { e.preventDefault(); run(async () => { await desk('passports/', { method: 'POST', body: form }); setAdding(false); setForm({ subject_name: '', subject_type: 'individual', country: '' }); await reload(); }); }}>
          <Field label="Name"><input required maxLength={160} value={form.subject_name} onChange={(e) => setForm({ ...form, subject_name: e.target.value })} /></Field>
          <Field label="Type"><select value={form.subject_type} onChange={(e) => setForm({ ...form, subject_type: e.target.value })}><option value="individual">Individual</option><option value="entity">Entity</option></select></Field>
          <Field label="Country"><input value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })} /></Field>
          <div className="wide actions"><button className="btn" disabled={busy}>Create</button><button type="button" className="linkish" onClick={() => setAdding(false)}>Cancel</button><ErrorNote>{formError}</ErrorNote></div>
        </form>
      )}
      <ErrorNote>{error}</ErrorNote>
      {loading && <p className="muted">Loading…</p>}
      {data?.length === 0 && !adding && <div className="empty"><p>No passports yet.</p></div>}
      {data?.map((p) => <Card key={p.id} p={p} onChange={reload} />)}
      <SharedWithMe />
    </section>
  );
}