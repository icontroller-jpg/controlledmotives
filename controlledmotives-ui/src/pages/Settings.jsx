import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, logout } from '../api';
import './Settings.css';

/* ── Icons ────────────────────────────────────────────────── */
const ChevronIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="9 18 15 12 9 6" />
  </svg>
);
const CheckIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="20 6 9 17 4 12" />
  </svg>
);
const AlertIcon = () => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
    <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
  </svg>
);

/* ── Section registry ─────────────────────────────────────── */
const SECTIONS = [
  { id: 'account',       label: 'Account' },
  { id: 'profile',       label: 'Profile' },
  { id: 'notifications', label: 'Notifications' },
  { id: 'privacy',       label: 'Privacy' },
  { id: 'payments',      label: 'Payments' },
  { id: 'security',      label: 'Security' },
  { id: 'danger',        label: 'Close account' },
];

const CURRENCIES = ['USD', 'INR', 'EUR', 'GBP', 'ZAR'];

/* ── Primitives ───────────────────────────────────────────── */
function Toggle({ checked, onChange, disabled }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={!!checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={'st-toggle' + (checked ? ' st-toggle--on' : '')}
    >
      <span className="st-toggle__knob" />
    </button>
  );
}

function Row({ title, hint, children, stacked }) {
  return (
    <div className={'st-row' + (stacked ? ' st-row--stacked' : '')}>
      <div className="st-row__text">
        <span className="st-row__title">{title}</span>
        {hint && <span className="st-row__hint">{hint}</span>}
      </div>
      {children && <div className="st-row__control">{children}</div>}
    </div>
  );
}

function LinkRow({ to, title, hint, external }) {
  const inner = (
    <>
      <div className="st-row__text">
        <span className="st-row__title">{title}</span>
        {hint && <span className="st-row__hint">{hint}</span>}
      </div>
      <span className="st-row__chevron"><ChevronIcon /></span>
    </>
  );
  return external ? (
    <a className="st-row st-row--link" href={to} target="_blank" rel="noopener noreferrer">{inner}</a>
  ) : (
    <Link className="st-row st-row--link" to={to}>{inner}</Link>
  );
}

function Panel({ id, title, blurb, children }) {
  return (
    <section className="st-panel" id={id}>
      <header className="st-panel__head">
        <h2 className="st-panel__title">{title}</h2>
        {blurb && <p className="st-panel__blurb">{blurb}</p>}
      </header>
      <div className="st-panel__body">{children}</div>
    </section>
  );
}

/* ── Page ─────────────────────────────────────────────────── */
export default function Settings() {
  const { tab } = useParams();
  const navigate = useNavigate();

  const [active, setActive]     = useState(
    SECTIONS.some(s => s.id === tab) ? tab : 'account'
  );
  const [loading, setLoading]   = useState(true);
  const [settings, setSettings] = useState(null);
  const [error, setError]       = useState('');
  const [saved, setSaved]       = useState('');

  useEffect(() => {
    if (!localStorage.getItem('access_token')) { navigate('/login'); return; }
    let alive = true;
    (async () => {
      try {
        const data = await api.getSettings();
        if (alive) setSettings(data);
      } catch (err) {
        if (alive) setError(err.message);
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, [navigate]);

  useEffect(() => {
    if (SECTIONS.some(s => s.id === tab) && tab !== active) setActive(tab);
  }, [tab]); // eslint-disable-line react-hooks/exhaustive-deps

  const go = (id) => {
    setActive(id);
    setError(''); setSaved('');
    navigate('/settings/' + id, { replace: true });
    window.scrollTo(0, 0);
  };

  /* Optimistic patch — reverts to the pre-change snapshot on failure. */
  const patchSettings = useCallback(async (changes, label = 'Saved') => {
    let snapshot;
    setSettings(s => { snapshot = s; return { ...s, ...changes }; });
    setError(''); setSaved('');
    try {
      const data = await api.updateSettings(changes);
      if (data) setSettings(s => ({ ...s, ...data }));
      setSaved(label);
      setTimeout(() => setSaved(''), 2200);
    } catch (err) {
      setSettings(snapshot);
      setError(err.message);
    }
  }, []);

  if (loading) {
    return (
      <div className="st-page">
        <div className="st-skel st-skel--head" />
        <div className="st-skel st-skel--body" />
      </div>
    );
  }

  const s = settings || {};

  return (
    <div className="st-page">

      <header className="st-head">
        <p className="st-head__eyebrow">Settings</p>
        <h1 className="st-head__title">Preferences</h1>
        <p className="st-head__sub">
          {s.email ? s.email : 'Your account'}
          {s.username ? <span className="st-head__handle"> &middot; @{s.username}</span> : null}
        </p>
      </header>

      <div className="st-layout">

        {/* Section nav */}
        <nav className="st-nav" aria-label="Settings sections">
          {SECTIONS.map(sec => (
            <button
              key={sec.id}
              type="button"
              onClick={() => go(sec.id)}
              className={
                'st-nav__item' +
                (active === sec.id ? ' st-nav__item--active' : '') +
                (sec.id === 'danger' ? ' st-nav__item--danger' : '')
              }
            >
              {sec.label}
            </button>
          ))}
        </nav>

        {/* Content */}
        <div className="st-content">

          {error && (
            <div className="st-banner st-banner--error">
              <AlertIcon /> <span>{error}</span>
            </div>
          )}
          {saved && (
            <div className="st-banner st-banner--ok">
              <CheckIcon /> <span>{saved}</span>
            </div>
          )}

          {active === 'account'       && <AccountPanel s={s} patch={patchSettings} />}
          {active === 'profile'       && <ProfilePanel s={s} patch={patchSettings} />}
          {active === 'notifications' && <NotificationsPanel s={s} patch={patchSettings} />}
          {active === 'privacy'       && <PrivacyPanel s={s} patch={patchSettings} />}
          {active === 'payments'      && <PaymentsPanel s={s} patch={patchSettings} />}
          {active === 'security'      && <SecurityPanel s={s} />}
          {active === 'danger'        && <DangerPanel s={s} />}

        </div>
      </div>
    </div>
  );
}

/* ── Account ──────────────────────────────────────────────── */
function AccountPanel({ s, patch }) {
  const [email, setEmail]       = useState(s.email || '');
  const [username, setUsername] = useState(s.username || '');
  const emailDirty    = email !== (s.email || '');
  const usernameDirty = username !== (s.username || '');

  const saveUsername = async () => {
    await patch({ username }, 'Username updated');
    // api.js mirrors username into localStorage on login/sync — keep the
    // two in step so Navbar and profile links don't point at the old handle.
    localStorage.setItem('username', username);
  };

  return (
    <Panel
      title="Account"
      blurb="Your login identity. Changing your email requires re-verification."
    >
      <div className="st-group">
        <label className="st-field">
          <span className="st-field__label">Email</span>
          <div className="st-field__inline">
            <input
              className="st-input"
              type="email"
              value={email}
              onChange={e => setEmail(e.target.value)}
              autoComplete="email"
            />
            <button
              type="button"
              className="st-btn st-btn--dark"
              disabled={!emailDirty || !email.includes('@')}
              onClick={() => patch({ email }, 'Verification sent')}
            >
              Update
            </button>
          </div>
          {s.email_verified === false && (
            <span className="st-field__hint st-field__hint--warn">
              Unverified — check your inbox for the confirmation link.
            </span>
          )}
        </label>

        <label className="st-field">
          <span className="st-field__label">Username</span>
          <div className="st-field__inline">
            <span className="st-input-prefix">@</span>
            <input
              className="st-input st-input--prefixed"
              value={username}
              onChange={e => setUsername(e.target.value.replace(/[^a-zA-Z0-9._]/g, '').toLowerCase())}
              autoComplete="username"
            />
            <button
              type="button"
              className="st-btn st-btn--dark"
              disabled={!usernameDirty || username.length < 3}
              onClick={saveUsername}
            >
              Update
            </button>
          </div>
          <span className="st-field__hint">
            Your profile lives at controlledmotives.com/profile/{username || 'username'}
          </span>
        </label>

        <Row
          title="Account type"
          hint="Artist, gallery, and collector accounts see different tools."
        >
          <span className="st-tag">{s.user_type || s.account_type || 'Not set'}</span>
        </Row>

        <Row title="Language" hint="Interface language.">
          <select
            className="st-select"
            value={s.language || 'en'}
            onChange={e => patch({ language: e.target.value }, 'Language updated')}
          >
            <option value="en">English</option>
            <option value="hi">हिन्दी</option>
            <option value="fr">Français</option>
          </select>
        </Row>
      </div>
    </Panel>
  );
}

/* ── Profile ──────────────────────────────────────────────── */
function ProfilePanel({ s, patch }) {
  return (
    <Panel
      title="Profile"
      blurb="How your work and presence appear to collectors and visitors."
    >
      <div className="st-group">
        <LinkRow
          to="/profile/edit"
          title="Edit profile"
          hint="Display name, bio, avatar, links, location."
        />
        <LinkRow
          to={s.username ? '/profile/' + s.username : '/profile'}
          title="View public profile"
          hint="See exactly what visitors see."
        />
        <Row
          title="Show collection on profile"
          hint="Display owned works publicly. Prices stay hidden either way."
        >
          <Toggle
            checked={s.show_collection !== false}
            onChange={v => patch({ show_collection: v })}
          />
        </Row>
        <Row
          title="Show provenance badges"
          hint="Surface AI-disclosure and provenance verification on your listings."
        >
          <Toggle
            checked={s.show_provenance !== false}
            onChange={v => patch({ show_provenance: v })}
          />
        </Row>
      </div>
    </Panel>
  );
}

/* ── Notifications ────────────────────────────────────────── */
const NOTIFS = [
  ['notify_follows',    'New followers',        'Someone follows your account.'],
  ['notify_likes',      'Flowers and likes',    'Activity on your posts and artworks.'],
  ['notify_comments',   'Comments and replies', 'Direct responses to your work.'],
  ['notify_sales',      'Sales and offers',     'Purchases, offers, and edition activity.'],
  ['notify_gallery',    'Gallery invitations',  'Roster invites from galleries.'],
  ['notify_wallet',     'Wallet activity',      'Deposits, transfers, payouts, and on-chain confirmations.'],
  ['notify_newsletter', 'Editorial digest',     'Occasional curation and platform news.'],
];

function NotificationsPanel({ s, patch }) {
  return (
    <Panel title="Notifications" blurb="Choose what reaches you, and where.">
      <div className="st-group">
        <Row title="Channel" hint="Applies to every category below.">
          <select
            className="st-select"
            value={s.notify_channel || 'both'}
            onChange={e => patch({ notify_channel: e.target.value })}
          >
            <option value="both">In-app and email</option>
            <option value="app">In-app only</option>
            <option value="email">Email only</option>
            <option value="none">Nothing</option>
          </select>
        </Row>
      </div>

      <div className="st-group">
        {NOTIFS.map(([key, title, hint]) => (
          <Row key={key} title={title} hint={hint}>
            <Toggle
              checked={s[key] !== false}
              onChange={v => patch({ [key]: v })}
              disabled={s.notify_channel === 'none'}
            />
          </Row>
        ))}
      </div>

      <LinkRow to="/notifications" title="Notification inbox" hint="Everything you've received." />
    </Panel>
  );
}

/* ── Privacy ──────────────────────────────────────────────── */
function PrivacyPanel({ s, patch }) {
  return (
    <Panel
      title="Privacy"
      blurb="Control discoverability. Public content pages are indexable by search engines."
    >
      <div className="st-group">
        <Row
          title="Private account"
          hint="Only approved followers can see your posts. Your profile stays listed."
        >
          <Toggle checked={!!s.is_private} onChange={v => patch({ is_private: v })} />
        </Row>
        <Row
          title="Appear in search and discovery"
          hint="Turn off to be excluded from on-site search and suggested-users surfaces."
        >
          <Toggle
            checked={s.discoverable !== false}
            onChange={v => patch({ discoverable: v })}
          />
        </Row>
        <Row
          title="Search engine indexing"
          hint="Allow your public profile to appear in Google and other engines."
        >
          <Toggle checked={s.indexable !== false} onChange={v => patch({ indexable: v })} />
        </Row>
        <Row
          title="Story view receipts"
          hint="Let others see that you viewed their story."
        >
          <Toggle
            checked={s.story_read_receipts !== false}
            onChange={v => patch({ story_read_receipts: v })}
          />
        </Row>
        <Row title="Who can message you">
          <select
            className="st-select"
            value={s.dm_policy || 'everyone'}
            onChange={e => patch({ dm_policy: e.target.value })}
          >
            <option value="everyone">Everyone</option>
            <option value="following">People you follow</option>
            <option value="verified">Verified accounts</option>
            <option value="nobody">No one</option>
          </select>
        </Row>
      </div>

      <div className="st-group">
        <LinkRow to="/privacy" title="Privacy policy" />
        <LinkRow to="/terms" title="Terms of service" />
        <LinkRow to="/help" title="Help centre" />
      </div>
    </Panel>
  );
}

/* ── Payments ─────────────────────────────────────────────── */
function PaymentsPanel({ s, patch }) {
  return (
    <Panel
      title="Payments"
      blurb="Currency display, wallet, and payout routing."
    >
      <div className="st-group">
        <Row
          title="Display currency"
          hint="Prices shown across the site. Settlement currency is unaffected."
        >
          <select
            className="st-select"
            value={s.currency || 'USD'}
            onChange={e => patch({ currency: e.target.value }, 'Currency updated')}
          >
            {CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
          </select>
        </Row>
        <Row
          title="Auto-detect currency by location"
          hint="Overrides the selection above on each visit."
        >
          <Toggle
            checked={!!s.currency_auto}
            onChange={v => patch({ currency_auto: v })}
          />
        </Row>
      </div>

      <div className="st-group">
        <LinkRow to="/wallet" title="Wallet" hint="Balances, transfers, and on-chain activity." />
        <LinkRow to="/wallet/cash-out" title="Cash out" hint="Withdraw to a bank account or UPI." />
        <LinkRow to="/wallet/history" title="Transaction history" />
        <LinkRow
          to="/pricing"
          title="Plan and fees"
          hint={s.plan ? 'Current plan: ' + s.plan : undefined}
        />
      </div>
    </Panel>
  );
}

/* ── Security ─────────────────────────────────────────────── */
function SecurityPanel({ s }) {
  const navigate = useNavigate();
  const [current, setCurrent] = useState('');
  const [next, setNext]       = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy]       = useState(false);
  const [msg, setMsg]         = useState('');
  const [err, setErr]         = useState('');

  const mismatch = confirm.length > 0 && next !== confirm;
  const canSubmit = current && next.length >= 8 && next === confirm && !busy;

  const changePassword = async () => {
    setBusy(true); setErr(''); setMsg('');
    try {
      await api.changePassword({ current_password: current, new_password: next });
      setCurrent(''); setNext(''); setConfirm('');
      setMsg('Password changed.');
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const signOutEverywhere = async () => {
    if (!window.confirm('Sign out of every device, including this one?')) return;
    try {
      await api.revokeAllSessions();
    } catch {
      // Blacklisting may fail server-side; clearing locally is still correct.
    }
    logout();
    navigate('/login');
  };

  return (
    <Panel title="Security" blurb="Password, sessions, and connected sign-in methods.">
      <div className="st-group">
        <div className="st-field">
          <span className="st-field__label">Change password</span>
          <input
            className="st-input"
            type="password"
            placeholder="Current password"
            value={current}
            onChange={e => setCurrent(e.target.value)}
            autoComplete="current-password"
          />
          <input
            className="st-input"
            type="password"
            placeholder="New password"
            value={next}
            onChange={e => setNext(e.target.value)}
            autoComplete="new-password"
          />
          <input
            className={'st-input' + (mismatch ? ' st-input--error' : '')}
            type="password"
            placeholder="Confirm new password"
            value={confirm}
            onChange={e => setConfirm(e.target.value)}
            autoComplete="new-password"
          />
          <span className={'st-field__hint' + (mismatch ? ' st-field__hint--error' : '')}>
            {mismatch ? 'Passwords do not match.' : 'At least 8 characters.'}
          </span>
          {err && <span className="st-field__hint st-field__hint--error">{err}</span>}
          {msg && <span className="st-field__hint st-field__hint--ok">{msg}</span>}
          <button
            type="button"
            className="st-btn st-btn--dark st-btn--wide"
            disabled={!canSubmit}
            onClick={changePassword}
          >
            {busy ? 'Saving\u2026' : 'Change password'}
          </button>
        </div>

        <LinkRow
          to="/forgot-password"
          title="Forgot your current password?"
          hint="Send a reset link to your email instead."
        />
      </div>

      <div className="st-group">
        <Row
          title="Google sign-in"
          hint={s.google_connected ? 'Connected' : 'Not connected'}
        >
          <span className={'st-tag' + (s.google_connected ? ' st-tag--ok' : '')}>
            {s.google_connected ? 'Linked' : 'Unlinked'}
          </span>
        </Row>
        <Row
          title="Two-factor authentication"
          hint={s.two_factor_enabled ? 'Enabled via authenticator app.' : 'Add a second step at sign-in.'}
        >
          <span className="st-tag">{s.two_factor_enabled ? 'On' : 'Off'}</span>
        </Row>
        <Row
          title="Active sessions"
          hint={(s.session_count ?? 1) + ' device(s) signed in.'}
        >
          <button type="button" className="st-btn" onClick={signOutEverywhere}>
            Sign out everywhere
          </button>
        </Row>
      </div>
    </Panel>
  );
}

/* ── Danger ───────────────────────────────────────────────── */
function DangerPanel({ s }) {
  const navigate = useNavigate();
  const [confirmText, setConfirmText] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr]   = useState('');
  const phrase = s.username || 'DELETE';

  const deactivate = async () => {
    if (!window.confirm('Hide your profile and content until you sign in again?')) return;
    try {
      await api.deactivateAccount();
      logout();
      navigate('/login');
    } catch (e) { setErr(e.message); }
  };

  const destroy = async () => {
    setBusy(true); setErr('');
    try {
      await api.deleteAccount();
      logout();
      navigate('/');
    } catch (e) {
      setErr(e.message);
      setBusy(false);
    }
  };

  return (
    <Panel title="Close account" blurb="Two options, one of them permanent.">
      <div className="st-group">
        <Row
          stacked
          title="Deactivate temporarily"
          hint="Your profile, posts, and artworks are hidden. Signing back in restores everything. Wallet balances are untouched."
        >
          <button type="button" className="st-btn" onClick={deactivate}>
            Deactivate
          </button>
        </Row>
      </div>

      <div className="st-danger">
        <div className="st-danger__head">
          <AlertIcon />
          <span>Delete account permanently</span>
        </div>
        <p className="st-danger__body">
          This removes your profile, posts, and artwork listings. Provenance
          records and completed transactions are retained where the law or a
          buyer's ownership record requires it. Withdraw any wallet balance
          first — funds cannot be recovered after deletion.
        </p>
        <LinkRow to="/wallet/cash-out" title="Withdraw remaining balance first" />
        <label className="st-field">
          <span className="st-field__label">
            Type <strong>{phrase}</strong> to confirm
          </span>
          <input
            className="st-input"
            value={confirmText}
            onChange={e => setConfirmText(e.target.value)}
            placeholder={phrase}
            autoComplete="off"
          />
        </label>
        {err && <span className="st-field__hint st-field__hint--error">{err}</span>}
        <button
          type="button"
          className="st-btn st-btn--danger st-btn--wide"
          disabled={confirmText !== phrase || busy}
          onClick={destroy}
        >
          {busy ? 'Deleting\u2026' : 'Delete my account'}
        </button>
      </div>
    </Panel>
  );
}