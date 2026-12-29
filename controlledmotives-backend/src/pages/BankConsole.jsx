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
