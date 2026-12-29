import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import './Verify.css';

const BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';

// A tap can only be checked once (the chip's counter moves on), so React's double-run of effects in development
// must not send it twice.
const taps = new Map();
const checkTap = (e, c) => {
  const key = `${e}:${c}`;
  if (!taps.has(key)) {
    taps.set(key, fetch(`${BASE}/api/verify/tap/?e=${encodeURIComponent(e)}&c=${encodeURIComponent(c)}`)
      .then((r) => r.json().then((j) => ({ ok: r.ok, ...j })))
      .catch(() => ({ result: 'network' })));
  }
  return taps.get(key);
};

const TAP = {
  genuine: ['good', 'Genuine chip, fresh tap', 'This chip answered correctly just now. It is the chip registered to this artwork.'],
  already_seen: ['warn', 'This tap was already checked', 'Hold your phone to the artwork again for a fresh check. If you only reloaded this page, that is normal.'],
  replay: ['bad', 'Possibly a copied link', 'This link is older than a tap already seen on this chip. Do not rely on it. Tap the artwork itself.'],
  invalid: ['bad', 'Could not be verified', 'The code did not check out. The chip may be damaged or not one of ours, or the link was altered. Do not rely on this artwork until you have checked with the seller.'],
  tag_lost: ['bad', 'Chip reported lost or stolen', 'The chip answered, but it has been reported lost or stolen. Ask the seller to explain before going further.'],
  tag_revoked: ['bad', 'Chip has been withdrawn', 'This chip was withdrawn (for example damaged or replaced). The artwork details below are still on record.'],
  unavailable: ['warn', 'Checking is unavailable right now', 'Please try again later.'],
  network: ['warn', 'Could not reach the server', 'Check your connection and tap again.'],
};

const SURFACE = {
  consistent: ['good', 'Consistent with the registered surface'],
  inconclusive: ['warn', 'Inconclusive'],
  no_match: ['bad', 'Does not match the registered surface'],
  no_reference: ['warn', 'No surface reference is on record for this artwork'],
  unreadable: ['warn', 'That photo could not be read'],
};

const AUTH = { independently_verified: 'good', artist_claimed: '', under_review: 'warn', disputed: 'bad', revoked: 'bad', unverified: '' };

function Artwork({ a }) {
  return (
    <section className="vf-card">
      <p className="vf-eyebrow">On record</p>
      <h2>{a.title}</h2>
      {a.artist && <p className="vf-artist">{a.artist}</p>}
      <p className="vf-chips">
        <span className={`vf-chip ${AUTH[a.authenticity] || ''}`}>{a.authenticity_label}</span>
        {a.independent_attestations > 0 && <span className="vf-chip">{a.independent_attestations} independent attestation{a.independent_attestations > 1 ? 's' : ''}</span>}
        {a.possible_duplicate && <span className="vf-chip warn">Possible duplicate on record</span>}
      </p>
      <dl>
        <dt>Identity card</dt><dd className="mono">{a.identity_id}</dd>
        <dt>Registered</dt><dd>{a.registered_on}</dd>
        <dt>Certificate</dt><dd>{a.certificate ? <>Version {a.certificate.version}, issued {a.certificate.issued_on}<br /><span className="mono">{a.certificate.verification_id}</span></> : 'None issued yet'}</dd>
        <dt>Provenance records</dt><dd>{a.provenance_records}{a.ledger_head && <> · latest <span className="mono">{a.ledger_head}</span></>}</dd>
      </dl>
      <p className="vf-fine">Owner names, prices and private evidence are never shown here.</p>
    </section>
  );
}

function Surface({ identityId, region }) {
  const [state, setState] = useState({ busy: false, res: null });
  const send = async (file) => {
    if (!file) return;
    setState({ busy: true, res: null });
    const body = new FormData();
    body.append('ref', identityId);
    body.append('image', file);
    try {
      const r = await fetch(`${BASE}/api/verify/surface/`, { method: 'POST', body });
      setState({ busy: false, res: await r.json().catch(() => ({ result: 'unreadable' })) });
    } catch {
      setState({ busy: false, res: { result: 'unreadable', detail: 'Could not reach the server.' } });
    }
  };
  const r = state.res;
  const [tone, label] = r ? (SURFACE[r.result] || ['warn', 'Could not check']) : [];
  return (
    <section className="vf-card">
      <p className="vf-eyebrow">Second check</p>
      <h2>Scan the surface</h2>
      <p>{region ? <>Photograph this area from about 10 cm away, square-on, in even daylight: <strong>{region}</strong>.</> : 'No marked area is on record for this artwork.'}</p>
      {region && (
        <label className="vf-btn">
          {state.busy ? 'Checking…' : 'Take or choose a photo'}
          <input type="file" accept="image/*" capture="environment" hidden disabled={state.busy} onChange={(e) => send(e.target.files[0])} />
        </label>
      )}
      {r && (
        <div className={`vf-result ${tone}`} role="status">
          <strong>{label}</strong>
          {r.detail && <p>{r.detail}</p>}
          {typeof r.score === 'number' && <p className="vf-fine">Similarity {Math.round(r.score * 100)} of 100. Above about 40 is consistent; below about 22 is not.</p>}
          {r.caveat && <p className="vf-fine">{r.caveat}</p>}
        </div>
      )}
    </section>
  );
}

export default function Verify() {
  const [q] = useSearchParams();
  const e = q.get('e'), c = q.get('c');
  const [tap, setTap] = useState(e && c ? null : undefined);

  useEffect(() => {
    if (!e || !c) return undefined;
    let live = true;
    checkTap(e, c).then((r) => live && setTap(r));
    return () => { live = false; };
  }, [e, c]);

  const info = tap && TAP[tap.result];
  return (
    <main className="vf">
      <header><p className="vf-brand">Controlled Motives</p><h1>Check this artwork</h1></header>
      {tap === undefined && (
        <section className="vf-card">
          <p>Hold the top of your phone against the artwork's frame or back, where the chip is. This page opens with the result.</p>
          <p className="vf-fine">No account is needed. A check only reads public record details.</p>
        </section>
      )}
      {tap === null && <p className="vf-card">Checking the chip…</p>}
      {info && (
        <section className={`vf-result big ${info[0]}`} role="status">
          <strong>{info[1]}</strong>
          <p>{tap.note || info[2]}</p>
        </section>
      )}
      {tap?.artwork && <Artwork a={tap.artwork} />}
      {tap?.artwork && tap.result !== 'replay' && <Surface identityId={tap.artwork.identity_id} region={tap.artwork.surface_scan_region} />}
      <footer className="vf-fine">A chip proves the artwork carries a registered, unclonable tag. It does not prove who owns the work or that nobody moved the chip, so keep the certificate and invoice with it.</footer>
    </main>
  );
}