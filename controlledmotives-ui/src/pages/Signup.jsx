import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { getDefaultRouteForUserType } from '../utils/authRouting';
import './Signup.css';

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;

function buildOAuthUrl(userType) {
  const params = new URLSearchParams({
    client_id: GOOGLE_CLIENT_ID,
    redirect_uri: `${import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com'}/auth/callback`,
    response_type: 'code',
    scope: 'openid email profile',
    access_type: 'offline',
    prompt: 'select_account',
    state: JSON.stringify({ user_type: userType }),
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${params}`;
}

const ACCOUNT_TYPES = [
  { id: 'collector', label: 'Collector', icon: '◎' },
  { id: 'artist',    label: 'Artist',    icon: '◈' },
  { id: 'gallery',   label: 'Gallery',   icon: '▣' },
];

export default function Signup() {
  const navigate = useNavigate();

  const [step,        setStep]        = useState(1); // 1 = type, 2 = details
  const [userType,    setUserType]    = useState('');
  const [form,        setForm]        = useState({ name: '', email: '', password: '', city: '', website: '' });
  const [error,       setError]       = useState('');
  const [submitting,  setSubmitting]  = useState(false);

  const handleTypeSelect = (type) => {
    setUserType(type);
    setStep(2);
  };

  const handleChange = (e) => {
    setForm(prev => ({ ...prev, [e.target.name]: e.target.value }));
  };

  const handleSubmit = async () => {
    setError('');
    if (!form.email || !form.password || !form.name) {
      setError('Please fill in all required fields.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await fetch('https://api.controlledmotives.com/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: form.name,
          email: form.email,
          password: form.password,
          user_type: userType,
          ...(userType === 'gallery' && {
            city: form.city,
            website: form.website,
          }),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || 'Registration failed.');
      localStorage.setItem('access_token', data.access);
      localStorage.setItem('refresh_token', data.refresh);
      // A brand-new signup already knows its category locally — no need
      // to round-trip through a query param the way the Google flow does.
      navigate(getDefaultRouteForUserType(userType));
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleGoogleSignup = () => {
    window.location.href = buildOAuthUrl(userType || 'collector');
  };

  return (
    <div className="signup">

      {/* ── Left panel ── */}
      <div className="signup__panel">
        <span className="signup__logo">controlled.motives</span>

        <div className="signup__headline-wrap">
          <h1 className="signup__headline">
            <span>Join the</span>
            <span>space.</span>
            <span className="signup__headline-last">Carefully.</span>
          </h1>
          <p className="signup__subline">
            Choose how you want<br />to exist here.
          </p>
        </div>

        <div className="signup__step-indicators">
          {[1, 2].map(n => (
            <div key={n} className={`signup__step-dot ${step >= n ? 'signup__step-dot--active' : ''}`} />
          ))}
        </div>
      </div>

      {/* ── Right form panel ── */}
      <div className="signup__form-panel">
        <div className="signup__form-inner">

          {/* ── Step 1: Choose account type ── */}
          {step === 1 && (
            <>
              <p className="signup__eyebrow">Create account</p>
              <p className="signup__step-label">I am a —</p>

              <div className="signup__type-grid">
                {ACCOUNT_TYPES.map(type => (
                  <button
                    key={type.id}
                    className="signup__type-card"
                    onClick={() => handleTypeSelect(type.id)}
                    type="button"
                  >
                    <span className="signup__type-icon">{type.icon}</span>
                    <span className="signup__type-name">{type.label}</span>
                    <span className="signup__type-arrow">→</span>
                  </button>
                ))}
              </div>

              <p className="signup__footer">
                Already have an account? <Link to="/login">Sign in</Link>
              </p>
            </>
          )}

          {/* ── Step 2: Fill in details ── */}
          {step === 2 && (
            <>
              <div className="signup__back-row">
                <button className="signup__back" onClick={() => setStep(1)} type="button">← Back</button>
                <p className="signup__eyebrow" style={{ margin: 0 }}>
                  {ACCOUNT_TYPES.find(t => t.id === userType)?.label} account
                </p>
              </div>

              {error && <p className="signup__error">{error}</p>}

              {/* Google */}
              <button className="signup__google" type="button" onClick={handleGoogleSignup}>
                <svg viewBox="0 0 24 24" width="16" height="16" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                  <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                  <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                  <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/>
                  <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
                </svg>
                Continue with Google
              </button>

              <div className="signup__divider">or</div>

              {/* Common fields */}
              <div className="signup__field">
                <label className="signup__label" htmlFor="name">
                  {userType === 'gallery' ? 'Gallery name' : 'Username'}
                </label>
                <input
                  className="signup__input"
                  id="name"
                  name="name"
                  type="text"
                  placeholder={userType === 'gallery' ? 'e.g. Void Space Gallery' : 'yourname'}
                  value={form.name}
                  onChange={handleChange}
                  autoComplete="username"
                />
              </div>

              <div className="signup__field">
                <label className="signup__label" htmlFor="email">Email</label>
                <input
                  className="signup__input"
                  id="email"
                  name="email"
                  type="email"
                  placeholder="your@email.com"
                  value={form.email}
                  onChange={handleChange}
                  autoComplete="email"
                />
              </div>

              <div className="signup__field">
                <label className="signup__label" htmlFor="password">Password</label>
                <input
                  className="signup__input"
                  id="password"
                  name="password"
                  type="password"
                  placeholder="••••••••"
                  value={form.password}
                  onChange={handleChange}
                  autoComplete="new-password"
                />
              </div>

              {/* Gallery-only fields */}
              {userType === 'gallery' && (
                <div className="signup__gallery-fields">
                  <div className="signup__field">
                    <label className="signup__label" htmlFor="city">City</label>
                    <input
                      className="signup__input"
                      id="city"
                      name="city"
                      type="text"
                      placeholder="New Delhi"
                      value={form.city}
                      onChange={handleChange}
                    />
                  </div>
                  <div className="signup__field">
                    <label className="signup__label" htmlFor="website">Website <span className="signup__optional">(optional)</span></label>
                    <input
                      className="signup__input"
                      id="website"
                      name="website"
                      type="url"
                      placeholder="yourwebsite.com"
                      value={form.website}
                      onChange={handleChange}
                    />
                  </div>
                  <p className="signup__gallery-note">
                    Gallery accounts get a verified badge, exhibition mode, and are featured in the Galleries directory.
                  </p>
                </div>
              )}

              <button
                className="signup__submit"
                type="button"
                onClick={handleSubmit}
                disabled={submitting}
              >
                {submitting ? 'Creating…' : `Create ${userType} account`}
              </button>

              <p className="signup__footer">
                Already have an account? <Link to="/login">Sign in</Link>
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}