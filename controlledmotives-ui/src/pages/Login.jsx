import { useState, useEffect, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useGoogleOneTap } from '../hooks/useGoogleOneTap';
import { api } from '../api';
import { warmBackend } from '../lib/warmBackend';
import './Login.css';

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;

const STATEMENTS = [
  {
    lines: ["Art doesn't", "explain", "itself."],
    sub: ["A private space for", "art that refuses", "to be polite."],
  },
  {
    lines: ["Some things", "aren't for", "everyone."],
    sub: ["Curated for those", "who already know", "what they want."],
  },
  {
    lines: ["Nothing here", "is", "accidental."],
    sub: ["Every work chosen", "with intention.", "Nothing else."],
  },
];


function buildOAuthUrl() {
  const params = new URLSearchParams({
    client_id: GOOGLE_CLIENT_ID,
    redirect_uri: `${import.meta.env.VITE_API_URL || 'https://api.controlledmotives.com'}/auth/callback`,
    response_type: 'code',
    scope: 'openid email profile',
    access_type: 'offline',
    prompt: 'select_account',
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${params}`;
}

export default function Login() {
  const navigate = useNavigate();

  const [error, setError] = useState('');
  const [oneTapAvailable, setOneTapAvailable] = useState(true);
  const [current, setCurrent] = useState(0);
  const [visible, setVisible] = useState(0);
  const timerRef = useRef(null);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Set the moment Google hands us the user's identity, before the backend
  // has answered (it may be waking up). Display only.
  const [pendingUser, setPendingUser] = useState(null);
  const [waking, setWaking] = useState(false);

  // Start waking the backend as soon as the login page opens, so it is
  // usually ready by the time the user picks a Google account.
  useEffect(() => { warmBackend(); }, []);

  useGoogleOneTap({
    onPending: (user) => { setError(''); setPendingUser(user); },
    onWaking: () => setWaking(true),
    onSuccess(data) {
      localStorage.setItem('access_token', data.access);
      localStorage.setItem('refresh_token', data.refresh);
      localStorage.setItem('user_type', data.user_type);
      window.location.href = data.needs_type_selection ? '/choose-type' : '/';
    },
    onError: (msg) => { setPendingUser(null); setWaking(false); setError(msg); },
    onNotDisplayed: () => setOneTapAvailable(false),
  });

  const goTo = (i) => {
    setVisible(-1);
    setTimeout(() => {
      setCurrent(i);
      setVisible(i);
    }, 500);
  };

  const startTimer = () => {
    timerRef.current = setInterval(() => {
      setCurrent((prev) => {
        const next = (prev + 1) % STATEMENTS.length;
        setVisible(-1);
        setTimeout(() => setVisible(next), 500);
        return next;
      });
    }, 4000);
  };

  useEffect(() => {
    setVisible(0);
    startTimer();
    return () => clearInterval(timerRef.current);
  }, []);

  const handleDotClick = (i) => {
    clearInterval(timerRef.current);
    goTo(i);
    startTimer();
  };

  // CHANGED — this used to call window.google.accounts.id.prompt() again
  // here if oneTapAvailable was true, on top of the automatic .prompt()
  // useGoogleOneTap already fires on mount. Google's own docs treat one
  // prompt() call per lifecycle as the contract; calling it a second
  // time on the same google.accounts.id instance — especially while the
  // first moment might still be active/not yet dismissed — is documented
  // as producing undefined/inconsistent behavior, not a clean "try
  // again". A visible button click is a deliberate, explicit user
  // action anyway: it doesn't need to attempt the silent One Tap path at
  // all, it can go straight to the real consent-screen redirect. The
  // hook's own automatic on-mount attempt is still what covers the
  // silent/returning-user case.
  const handleGoogleLogin = () => {
    // The user is about to spend several seconds on Google's page; start the
    // backend boot now (keepalive lets this request survive the redirect).
    warmBackend({ force: true });
    window.location.href = buildOAuthUrl();
  };

  // CHANGED — was a direct fetch to /login/ (LoginView). Now goes
  // through api.login(), which hits /api/token/ (TokenObtainPairView,
  // now throttled — see ThrottledTokenObtainPairView in the backend
  // patch) and already handles the follow-up /api/me/ call and
  // localStorage writes internally (storeAuthResponse).
  const handlePasswordLogin = async () => {
    setError('');
    if (!email || !password) {
      setError('Enter your email and password.');
      return;
    }
    setSubmitting(true);
    try {
      // NOTE — same field-name caveat as before: /api/token/ authenticates
      // via CustomUser's USERNAME_FIELD, which is 'username' unless
      // overridden on the model. This form collects an email. If there's
      // no email-based auth backend configured, this needs to either
      // collect a username instead, or the backend needs one.
      await api.login(email, password);
      navigate('/');
    } catch (err) {
      setError(err.message || 'Login failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const stmt = STATEMENTS[current];

  return (
    <div className="login">
      <div className="login__panel">
        <span className="login__logo">controlled.motives</span>

        <div className="login__headline-wrap">
          <div className={`login__statement ${visible === current ? 'login__statement--visible' : ''}`}>
            <h1 className="login__headline">
              {stmt.lines.map((line, i) => (
                <span
                  key={i}
                  className={i === stmt.lines.length - 1 ? 'login__headline-last' : ''}
                >
                  {line}
                </span>
              ))}
            </h1>
            <p className="login__subline">
              {stmt.sub.map((line, i) => (
                <span key={i}>{line}<br /></span>
              ))}
            </p>
          </div>
        </div>

        <div className="login__dots" aria-label="Statement navigation">
          {STATEMENTS.map((_, i) => (
            <button
              key={i}
              className={`login__dot ${i === current ? 'login__dot--active' : ''}`}
              onClick={() => handleDotClick(i)}
              aria-label={`Statement ${i + 1}`}
            />
          ))}
        </div>
      </div>

      <div className="login__form-panel">
        <div className="login__form-inner">
          {pendingUser ? (
            <div role="status" aria-live="polite" style={{ textAlign: 'center', padding: '24px 0' }}>
              {pendingUser.picture && (
                <img
                  src={pendingUser.picture}
                  alt=""
                  referrerPolicy="no-referrer"
                  width="64"
                  height="64"
                  style={{ borderRadius: '50%', display: 'block', margin: '0 auto 16px' }}
                />
              )}
              <p className="login__eyebrow">
                Welcome{(pendingUser.givenName || pendingUser.name) ? `, ${pendingUser.givenName || pendingUser.name}` : ''}
              </p>
              <p style={{ margin: 0, fontSize: '0.9rem', opacity: 0.7 }}>
                {waking
                  ? 'Signing you in. Waking things up, this can take a moment…'
                  : 'Signing you in…'}
              </p>
            </div>
          ) : (
          <>
          <p className="login__eyebrow">Welcome back</p>

          {error && <p className="login__error">{error}</p>}

          <button className="login__google" type="button" onClick={handleGoogleLogin}>
            <svg viewBox="0 0 24 24" width="15" height="15" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
              <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
              <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
              <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/>
              <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
            </svg>
          </button>

          <div className="login__divider">or</div>

          <div className="login__field">
            <label className="login__label" htmlFor="email">Email</label>
            <input
              className="login__input"
              id="email"
              type="email"
              placeholder="your@email.com"
              autoComplete="email"
              value={email}
              onChange={e => setEmail(e.target.value)}
            />
          </div>

          <div className="login__field">
            <label className="login__label" htmlFor="password">Password</label>
            <input
              className="login__input"
              id="password"
              type="password"
              placeholder="••••••••"
              autoComplete="current-password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter') handlePasswordLogin(); }}
            />
          </div>

          <button className="login__submit" type="button" onClick={handlePasswordLogin} disabled={submitting}>
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>

            <div className="login__forgot">
              <Link to="/forgot-password">Forgot password?</Link>
            </div>

          <p className="login__footer">
            No account? <Link to="/signup">Join</Link>
          </p>

          <p className="login__legal">
            By continuing you agree to our{' '}
            <Link to="/terms" target="_blank" rel="noopener noreferrer">Terms</Link>
            {' '}and{' '}
            <Link to="/privacy" target="_blank" rel="noopener noreferrer">Privacy Policy</Link>.
          </p>
          </>
          )}
        </div>
      </div>
    </div>
  );
}