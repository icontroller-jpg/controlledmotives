import { useEffect, useRef, useState } from 'react';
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

const LEVEL = { strong: 'good', likely: 'good', supporting: 'warn', weak: 'warn', conflict: 'bad', against: 'bad' };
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

// ── Live surface scanner ───────────────────────────────────────────────────
// Opens the rear camera with a square guide, checks focus, light, glare and steadiness every few frames, and only
// enables the shutter when the picture is good enough to compare. A plain file picker stays as the fallback.
const GRID = 128;
const GOOD_FRAMES = 3;

function measure(video, ctx, prev) {
  const w = video.videoWidth, h = video.videoHeight;
  if (!w || !h) return null;
  const s = Math.min(w, h) * 0.8;                       // the guide square covers the middle 80%
  ctx.drawImage(video, (w - s) / 2, (h - s) / 2, s, s, 0, 0, GRID, GRID);
  const px = ctx.getImageData(0, 0, GRID, GRID).data;
  const g = new Float32Array(GRID * GRID);
  let sum = 0, hot = 0;
  for (let i = 0; i < g.length; i++) {
    const v = 0.299 * px[i * 4] + 0.587 * px[i * 4 + 1] + 0.114 * px[i * 4 + 2];
    g[i] = v; sum += v; if (v >= 250) hot++;
  }
  const mean = sum / g.length;
  let lap = 0, lap2 = 0, n = 0;
  for (let y = 1; y < GRID - 1; y++) {
    for (let x = 1; x < GRID - 1; x++) {
      const i = y * GRID + x;
      const l = 4 * g[i] - g[i - 1] - g[i + 1] - g[i - GRID] - g[i + GRID];
      lap += l; lap2 += l * l; n++;
    }
  }
  const sharp = lap2 / n - (lap / n) ** 2;              // variance of the Laplacian: higher is crisper
  let move = 0;
  if (prev) { for (let i = 0; i < g.length; i += 7) move += Math.abs(g[i] - prev[i]); move /= g.length / 7; }
  return { g, mean, sharp, glare: hot / g.length, move: prev ? move : 99 };
}

function advice(m) {
  if (!m) return ['Starting the camera…', false];
  if (m.mean < 55) return ['Too dark. Move to daylight or switch on the light.', false];
  if (m.mean > 205 || m.glare > 0.04) return ['Glare. Tilt the phone slightly or step out of the reflection.', false];
  if (m.move > 6) return ['Hold steady…', false];
  if (m.sharp < 18) return ['Out of focus. Move to about 10 cm and let it focus.', false];
  return ['Good. Tap the shutter.', true];
}

function Scanner({ onShot, onCancel }) {
  const video = useRef(null);
  const work = useRef(document.createElement('canvas'));
  const [msg, setMsg] = useState(['Starting the camera…', false]);
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState(null);
  const [torch, setTorch] = useState({ can: false, on: false });
  const stream = useRef(null);

  useEffect(() => {
    let stop = false, timer = null, prev = null, good = 0;
    work.current.width = work.current.height = GRID;
    const ctx = work.current.getContext('2d', { willReadFrequently: true });
    (async () => {
      if (!navigator.mediaDevices?.getUserMedia) { setProblem('This browser cannot open the camera here (it needs https).'); return; }
      try {
        const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1920 } }, audio: false });
        if (stop) { s.getTracks().forEach((t) => t.stop()); return; }
        stream.current = s;
        const caps = s.getVideoTracks()[0].getCapabilities?.() || {};
        setTorch({ can: !!caps.torch, on: false });
        video.current.srcObject = s;
        video.current.scrollIntoView({ block: 'center', behavior: 'smooth' });
        await video.current.play();
        timer = setInterval(() => {
          const m = measure(video.current, ctx, prev);
          prev = m ? m.g : prev;
          const [text, ok] = advice(m);
          good = ok ? good + 1 : 0;
          setMsg([text, ok]);
          setReady(good >= GOOD_FRAMES);
        }, 250);
      } catch (e) {
        setProblem(e && e.name === 'NotAllowedError' ? 'Camera permission was refused. Allow it in your browser settings, or choose a photo instead.' : 'Could not open the camera. Choose a photo instead.');
      }
    })();
    return () => { stop = true; clearInterval(timer); stream.current?.getTracks().forEach((t) => t.stop()); };
  }, []);

  const shoot = () => {
    const v = video.current;
    const s = Math.min(v.videoWidth, v.videoHeight) * 0.8;
    const out = Math.min(1024, Math.round(s));
    const c = document.createElement('canvas');
    c.width = c.height = out;
    c.getContext('2d').drawImage(v, (v.videoWidth - s) / 2, (v.videoHeight - s) / 2, s, s, 0, 0, out, out);
    c.toBlob((blob) => blob && onShot(blob), 'image/jpeg', 0.92);
  };
  const flip = async () => {
    const t = stream.current?.getVideoTracks()[0];
    try { await t.applyConstraints({ advanced: [{ torch: !torch.on }] }); setTorch((x) => ({ ...x, on: !x.on })); } catch { /* not supported */ }
  };

  if (problem) return <div className="vf-result warn"><strong>{problem}</strong><p><button type="button" className="vf-link" onClick={onCancel}>Back</button></p></div>;
  return (
    <div className="vf-scan">
      <div className="vf-view">
        <video ref={video} playsInline muted />
        <div className={`vf-guide ${msg[1] ? 'ok' : ''}`}><i /><i /><i /><i /></div>
      </div>
      <p className={`vf-tip ${msg[1] ? 'ok' : ''}`} role="status">{msg[0]}</p>
      <div className="vf-actions">
        <button type="button" className="vf-shutter" disabled={!ready} onClick={shoot} aria-label="Take the photo" />
        {torch.can && <button type="button" className="vf-link" onClick={flip}>{torch.on ? 'Light off' : 'Light on'}</button>}
        <button type="button" className="vf-link" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}

function Surface({ identityId, region, proof }) {
  const [state, setState] = useState({ busy: false, res: null, shot: null });
  const [scanning, setScanning] = useState(false);
  useEffect(() => () => state.shot && URL.revokeObjectURL(state.shot), [state.shot]);

  const send = async (file) => {
    if (!file) return;
    setScanning(false);
    setState({ busy: true, res: null, shot: URL.createObjectURL(file) });
    const body = new FormData();
    body.append('ref', identityId);
    if (proof) body.append('proof', proof);   // proves a genuine tap just happened, so the chip can lift a partial match
    body.append('image', file, 'surface.jpg');
    try {
      const r = await fetch(`${BASE}/api/verify/surface/`, { method: 'POST', body });
      const res = r.status === 429
        ? { result: 'unreadable', detail: 'Too many checks. Wait a minute and try again.' }
        : await r.json().catch(() => ({ result: 'unreadable' }));
      setState((s) => ({ ...s, busy: false, res }));
    } catch {
      setState((s) => ({ ...s, busy: false, res: { result: 'unreadable', detail: 'Could not reach the server.' } }));
    }
  };
  const r = state.res;
  const [tone, label] = r ? (SURFACE[r.result] || ['warn', 'Could not check']) : [];
  return (
    <section className="vf-card">
      <p className="vf-eyebrow">Second check</p>
      <h2>Scan the surface</h2>
      <p>{region ? <>Aim the camera at this area from about 10 cm away, square-on, in even daylight: <strong>{region}</strong>.</> : 'No marked area is on record for this artwork.'}</p>
      {region && scanning && <Scanner onShot={send} onCancel={() => setScanning(false)} />}
      {region && !scanning && (
        <p className="vf-row">
          <button type="button" className="vf-btn" disabled={state.busy} onClick={() => setScanning(true)}>{state.busy ? 'Checking…' : r ? 'Scan again' : 'Open the scanner'}</button>
          <label className="vf-link">or choose a photo<input type="file" accept="image/*" capture="environment" hidden disabled={state.busy} onChange={(e) => send(e.target.files[0])} /></label>
        </p>
      )}
      {state.shot && !scanning && <img className="vf-shot" src={state.shot} alt="The photo you took" />}
      {r?.combined && (
        <div className={`vf-result big ${LEVEL[r.combined.level] || 'warn'}`} role="status">
          <strong>{r.combined.label}</strong>
          <p>{r.combined.text}</p>
          <p className="vf-fine">{r.chip_verified ? 'Includes the chip tap you just made.' : 'No fresh chip tap was included.'}</p>
        </div>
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
      {tap?.artwork && tap.result !== 'replay' && <Surface identityId={tap.artwork.identity_id} region={tap.artwork.surface_scan_region} proof={tap.proof} />}
      <footer className="vf-fine">A chip proves the artwork carries a registered, unclonable tag. It does not prove who owns the work or that nobody moved the chip, so keep the certificate and invoice with it.</footer>
    </main>
  );
}