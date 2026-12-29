import { useCallback, useEffect, useRef, useState } from 'react';

export function useLoad(fn, deps) {
  const [state, setState] = useState({ data: null, error: '', loading: true });
  const latest = useRef(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const data = await fn();
      if (mine === latest.current) setState({ data, error: '', loading: false });
    } catch (e) {
      if (mine === latest.current) setState((s) => ({ ...s, error: e.message, loading: false }));
    }
  }, deps);
  useEffect(() => { load(); }, [load]);
  return { ...state, reload: load };
}

/** Runs one action at a time, and keeps its error next to the button that caused it. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const running = useRef(false);
  const run = async (fn) => {
    if (running.current) return undefined;
    running.current = true;
    setBusy(true);
    setError('');
    try { return await fn(); } catch (e) { setError(e.message); return undefined; } finally {
      running.current = false;
      setBusy(false);
    }
  };
  return { busy, error, run, setError };
}

export const ErrorNote = ({ children }) => (children ? <p className="error" role="alert">{children}</p> : null);

export function Field({ label, hint, children, wide }) {
  return (
    <label className={wide ? 'field wide' : 'field'}>
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function CopyButton({ text, children }) {
  const [state, setState] = useState('');
  return (
    <button type="button" className="btn quiet" onClick={async () => {
      try { await navigator.clipboard.writeText(text); setState('Copied'); } catch { setState('Copy failed'); }
      setTimeout(() => setState(''), 1800);
    }}>{state || children}</button>
  );
}

/** Images need an auth header, so they are fetched and shown from memory. */
export function SecureImage({ load, id, alt, className, ratio }) {
  const [url, setUrl] = useState('');
  const [failed, setFailed] = useState(false);
  const loader = useRef(load);
  loader.current = load;
  useEffect(() => {
    let live = true;
    let made = '';
    setFailed(false);
    loader.current().then((blob) => {
      if (live) { made = URL.createObjectURL(blob); setUrl(made); }
    }).catch(() => live && setFailed(true));
    return () => { live = false; if (made) URL.revokeObjectURL(made); };
  }, [id]);
  if (!url) {
    return <div className={`placeholder ${className || ''}`} style={ratio ? { aspectRatio: ratio } : undefined}>
      {failed ? 'Image unavailable' : ''}
    </div>;
  }
  return <img src={url} alt={alt} className={className} draggable="false" />;
}

export const roomUrl = (token) => `${window.location.origin}/room#${token}`;

export const when = (iso) => (iso
  ? new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  : '—');

export const day = (iso) => (iso
  ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })
  : '—');

export const duration = (s) => (s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`);

export const yearsLabel = (e) => {
  if (e.from_year && e.to_year) return e.from_year === e.to_year ? `${e.from_year}` : `${e.from_year}–${e.to_year}`;
  if (e.from_year) return `From ${e.from_year}`;
  return e.to_year ? `Until ${e.to_year}` : 'Date not recorded';
};