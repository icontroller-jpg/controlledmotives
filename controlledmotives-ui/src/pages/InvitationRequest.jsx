import { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import './Invitation.css';

// Where the request is posted. Local development points at your own Django through
// VITE_API_URL (for example http://localhost:8000 in .env.local); live uses the real API.
const API_BASE = import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com';
const INVITE_ENDPOINT = `${API_BASE}/api/invitations/`;

const KINDS = ['Painting', 'Sculpture', 'Photography', 'Works on paper', 'Mixed media', 'Digital work'];
const RANGES = [
  'Under $10,000',
  '$10,000 – $50,000',
  '$50,000 – $250,000',
  '$250,000 and above',
  'I would rather discuss it',
];
const STEPS = 3;

const emailOk = v => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim());

function validate(step, f) {
  if (step === 0) {
    if (f.name.trim().length < 2) return 'Please tell us your name.';
    if (!emailOk(f.email)) return 'Please enter a valid email address.';
  }
  if (step === 1 && f.interest.trim().length < 10) return 'A sentence or two will do.';
  if (step === 2 && f.kinds.length === 0) return 'Choose at least one kind of work.';
  return '';
}

export default function InvitationRequest() {
  const [step, setStep]       = useState(0);
  const [done, setDone]       = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError]     = useState('');
  const [form, setForm]       = useState({ name: '', email: '', interest: '', kinds: [], range: '' });

  const headingRef = useRef(null);
  const firstRender = useRef(true);

  // Move focus to the new heading when the step changes (not on first load).
  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return; }
    headingRef.current?.focus();
  }, [step, done]);

  const set = (key, value) => { setForm(f => ({ ...f, [key]: value })); setError(''); };
  const toggleKind = k => set('kinds', form.kinds.includes(k) ? form.kinds.filter(x => x !== k) : [...form.kinds, k]);

  const submit = async () => {
    setSending(true);
    try {
      const res = await fetch(INVITE_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: form.name.trim(),
          email: form.email.trim(),
          interest: form.interest.trim(),
          artwork_types: form.kinds,
          range: form.range,
        }),
      });
      if (res.status === 429) {
        setError('Too many requests from this connection. Please try again later.');
        return;
      }
      if (res.status === 400) {
        setError('Please check your details and try again.');
        return;
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setDone(true);
    } catch {
      setError('We could not send your request. Please try again in a moment.');
    } finally {
      setSending(false);
    }
  };

  const onSubmit = e => {
    e.preventDefault();
    if (sending) return;
    const problem = validate(step, form);
    if (problem) { setError(problem); return; }
    if (step < STEPS - 1) { setStep(step + 1); return; }
    submit();
  };

  const progress = done ? 100 : ((step + 1) / STEPS) * 100;

  return (
    <main className="inv">
      <div className="inv-wrap">

        <div className="inv-progress">
          <div
            className="inv-track"
            role="progressbar"
            aria-label="Invitation request progress"
            aria-valuemin={0}
            aria-valuemax={STEPS}
            aria-valuenow={done ? STEPS : step + 1}
          >
            <div className="inv-fill" style={{ width: `${progress}%` }} />
          </div>
          <span className="inv-count" aria-hidden="true">{done ? STEPS : step + 1} / {STEPS}</span>
        </div>

        {done ? (
          <section>
            <h1 className="inv-h" ref={headingRef} tabIndex={-1}>Thank you, {form.name.trim().split(' ')[0]}.</h1>
            <p className="inv-p">Your request has been received. We will write to {form.email.trim()} when we are ready to receive you.</p>
            <Link className="inv-next" to="/">Return to the house</Link>
          </section>
        ) : (
          <form onSubmit={onSubmit} noValidate>
            {step === 0 && (
              <section>
                <h1 className="inv-h" ref={headingRef} tabIndex={-1}>Whom shall we address?</h1>
                <label className="inv-field">
                  <span>Name</span>
                  <input type="text" autoComplete="name" value={form.name} onChange={e => set('name', e.target.value)} autoFocus />
                </label>
                <label className="inv-field">
                  <span>Email</span>
                  <input type="email" autoComplete="email" value={form.email} onChange={e => set('email', e.target.value)} />
                </label>
              </section>
            )}

            {step === 1 && (
              <section>
                <h1 className="inv-h" ref={headingRef} tabIndex={-1}>What draws you to this house?</h1>
                <label className="inv-field">
                  <span>A line about your interest</span>
                  <textarea rows={4} maxLength={280} value={form.interest} onChange={e => set('interest', e.target.value)} />
                </label>
                <p className="inv-hint">{form.interest.length} / 280</p>
              </section>
            )}

            {step === 2 && (
              <section>
                <h1 className="inv-h" ref={headingRef} tabIndex={-1}>What are you looking for?</h1>
                <fieldset className="inv-set">
                  <legend>Kinds of work</legend>
                  <div className="inv-chips">
                    {KINDS.map(k => (
                      <button type="button" key={k} className="inv-chip" aria-pressed={form.kinds.includes(k)} onClick={() => toggleKind(k)}>{k}</button>
                    ))}
                  </div>
                </fieldset>
                <fieldset className="inv-set">
                  <legend>Approximate range, if you wish</legend>
                  <div className="inv-chips">
                    {RANGES.map(r => (
                      <button type="button" key={r} className="inv-chip" aria-pressed={form.range === r} onClick={() => set('range', form.range === r ? '' : r)}>{r}</button>
                    ))}
                  </div>
                </fieldset>
              </section>
            )}

            <p className="inv-error" role="alert">{error}</p>

            <div className="inv-actions">
              {step > 0
                ? <button type="button" className="inv-back" onClick={() => { setError(''); setStep(step - 1); }}>Back</button>
                : <Link className="inv-back" to="/">Cancel</Link>}
              <button type="submit" className="inv-next" disabled={sending}>
                {step < STEPS - 1 ? 'Continue' : sending ? 'Sending' : 'Send request'}
              </button>
            </div>
          </form>
        )}

      </div>
    </main>
  );
}