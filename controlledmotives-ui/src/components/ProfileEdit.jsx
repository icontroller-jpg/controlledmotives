import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import './ProfileEdit.css';

const PROXY = 'https://controlledmotives-jpg.onrender.com';

const ARTIST_TYPES = [
  'Painting', 'Digital Art', 'Sculpture', 'Photography',
  'Graphic Design', 'Illustration', 'Street Art', 'Fine Art',
  '3D Art', 'Mixed Media', 'Printmaking', 'Concept Art',
  'Animation', 'Textile Art', 'Calligraphy',
];

const MEDIUM_OPTIONS = [
  { value: 'painting',    label: 'Painting' },
  { value: 'photography', label: 'Photography' },
  { value: 'drawing',     label: 'Drawing' },
  { value: 'mixed',       label: 'Mixed Media' },
];

const BLOCKCHAIN_OPTIONS = ['Ethereum', 'Polygon', 'Solana', 'Tezos'];

// Networks that use Ethereum-style 0x addresses
const ETH_STYLE_NETWORKS = ['Ethereum', 'Polygon'];

// ── Token helper — tries refresh, falls back to stored token ──────────────
async function getToken() {
  const refresh = localStorage.getItem('refresh_token');
  if (refresh) {
    try {
      const res = await fetch(`${PROXY}/api/token/refresh/`, {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ refresh }),
      });
      if (res.ok) {
        const data = await res.json();
        localStorage.setItem('access_token', data.access);
        return data.access;
      }
    } catch {}
  }
  return localStorage.getItem('access_token');
}

function Field({ label, hint, error, children }) {
  return (
    <div className="field">
      <label className="field-label">{label}</label>
      {children}
      {hint && !error && <p className="field-hint">{hint}</p>}
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}

function SectionHeader({ title }) {
  return <p className="section-label">{title}</p>;
}

export default function ProfileEdit() {
  const navigate     = useNavigate();
  const fileInputRef = useRef(null);

  const [saving,      setSaving]      = useState(false);
  const [saved,       setSaved]       = useState(false);
  const [errors,      setErrors]      = useState({});
  const [serverError, setServerError] = useState('');
  const [preview,     setPreview]     = useState(null);

  const [form, setForm] = useState({
    first_name:         '',
    last_name:          '',
    username:           '',
    email:              '',
    bio:                '',
    artist_types:       [],
    medium:             'painting',
    blockchain_address: '',
    blockchain_network: 'Ethereum',
    instagram:          '',
    website:            '',
    twitter:            '',
    profile_picture:    null,
  });

  const [pwForm, setPwForm] = useState({
    current_password: '',
    new_password:     '',
    confirm_password: '',
  });
  const [showPwSection,    setShowPwSection]    = useState(false);
  const [showEmailSection, setShowEmailSection] = useState(false);
  const [newEmail,         setNewEmail]         = useState('');
  const [pwErrors,         setPwErrors]         = useState({});
  const [emailError,       setEmailError]       = useState('');

  useEffect(() => {
    async function load() {
      try {
        const token = await getToken();
        if (!token) { navigate('/login'); return; }
        const res = await fetch(`${PROXY}/api/me/`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.status === 401) { navigate('/login'); return; }
        if (!res.ok) return;
        const data = await res.json();
        const u = data.user ?? data;
        setForm(prev => ({
          ...prev,
          first_name:         u.first_name         ?? '',
          last_name:          u.last_name          ?? '',
          username:           u.username           ?? '',
          email:              u.email              ?? '',
          bio:                u.bio                ?? '',
          artist_types:       Array.isArray(u.artist_types) ? u.artist_types : [],
          medium:             u.medium             ?? 'painting',
          // FIX: trim stored address on load to avoid hidden whitespace issues
          blockchain_address: (u.blockchain_address ?? '').trim(),
          blockchain_network: u.blockchain_network ?? 'Ethereum',
          instagram:          u.instagram          ?? '',
          website:            u.website            ?? '',
          twitter:            u.twitter            ?? '',
        }));
        if (u.profile_image_url) setPreview(u.profile_image_url);
      } catch (e) {
        console.error('Failed to load profile', e);
      }
    }
    load();
  }, [navigate]);

  function set(key, value) {
    setForm(prev => ({ ...prev, [key]: value }));
    if (errors[key]) setErrors(prev => ({ ...prev, [key]: '' }));
    setServerError('');
  }

  function toggleArtistType(type) {
    setForm(prev => ({
      ...prev,
      artist_types: prev.artist_types.includes(type)
        ? prev.artist_types.filter(t => t !== type)
        : [...prev.artist_types, type],
    }));
  }

  function handleFileChange(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      setErrors(prev => ({ ...prev, profile_picture: 'File must be under 5 MB' }));
      return;
    }
    setForm(prev => ({ ...prev, profile_picture: file }));
    setPreview(URL.createObjectURL(file));
    setErrors(prev => ({ ...prev, profile_picture: '' }));
  }

  // FIX: Network-aware address validation — Solana/Tezos addresses are not 0x style
  function validate() {
    const e = {};
    if (!form.username.trim()) e.username = 'Username is required';

    const addr = form.blockchain_address.trim();
    if (addr) {
      if (ETH_STYLE_NETWORKS.includes(form.blockchain_network)) {
        if (!/^0x[a-fA-F0-9]{40}$/.test(addr)) {
          e.blockchain_address = 'Must be a valid Ethereum-style address (0x…)';
        }
      } else if (form.blockchain_network === 'Solana') {
        // Solana addresses: base58, 32–44 chars
        if (!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(addr)) {
          e.blockchain_address = 'Must be a valid Solana address';
        }
      } else if (form.blockchain_network === 'Tezos') {
        // Tezos addresses start with tz1, tz2, tz3, or KT1
        if (!/^(tz[123]|KT1)[1-9A-HJ-NP-Za-km-z]{33}$/.test(addr)) {
          e.blockchain_address = 'Must be a valid Tezos address (tz1…, tz2…, tz3… or KT1…)';
        }
      }
    }

    if (form.website && !/^https?:\/\/.+/.test(form.website)) {
      e.website = 'Must start with http:// or https://';
    }
    return e;
  }

  async function handleSave() {
    const e = validate();
    if (Object.keys(e).length) { setErrors(e); return; }

    setSaving(true);
    setServerError('');

    try {
      const token = await getToken();
      if (!token) { navigate('/login'); return; }

      const body = new FormData();
      body.append('first_name', form.first_name.trim() || form.username.trim() || 'Artist');
      body.append('last_name',  form.last_name.trim()  || form.username.trim() || 'Artist');
      body.append('username',   form.username.trim());

      if (form.bio)    body.append('bio',    form.bio);
      if (form.medium) body.append('medium', form.medium);

      // FIX: Always send blockchain fields unconditionally so the backend
      // can save or clear them. Trim address to strip any copy-paste whitespace.
      body.append('blockchain_address', form.blockchain_address.trim());
      body.append('blockchain_network', form.blockchain_network);

      if (form.instagram) body.append('instagram', form.instagram.trim());
      if (form.website)   body.append('website',   form.website.trim());
      if (form.twitter)   body.append('twitter',   form.twitter.trim());

      form.artist_types.forEach(t => body.append('artist_types', t));

      if (form.profile_picture instanceof File) {
        body.append('profile_picture', form.profile_picture);
      }

      const res = await fetch(`${PROXY}/api/profile/update/`, {
        method:  'PATCH',
        headers: { Authorization: `Bearer ${token}` },
        // Do NOT set Content-Type — browser sets it with boundary for FormData
        body,
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        console.error('Profile update failed:', res.status, data);
        Object.entries(data).forEach(([field, msgs]) =>
          console.error(`  ${field}:`, Array.isArray(msgs) ? msgs.join(', ') : msgs)
        );

        if (typeof data === 'object' && !data.detail) {
          setErrors(data);
          setServerError('Please fix the errors below.');
        } else {
          setServerError(data.detail ?? `Save failed (${res.status}). Check console for details.`);
        }
        return;
      }

      setSaved(true);
      setTimeout(() => navigate('/profile'), 800);
    } catch (err) {
      console.error('Save error:', err);
      setServerError('Network error — please try again.');
    } finally {
      setSaving(false);
    }
  }

  async function handleEmailChange() {
    setEmailError('');
    if (!newEmail || !/\S+@\S+\.\S+/.test(newEmail)) {
      setEmailError('Enter a valid email address');
      return;
    }
    try {
      const token = await getToken();
      const res = await fetch(`${PROXY}/api/profile/change-email/`, {
        method:  'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body:    JSON.stringify({ email: newEmail }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setEmailError(data.email ?? data.detail ?? 'Could not update email');
        return;
      }
      setForm(prev => ({ ...prev, email: newEmail }));
      setNewEmail('');
      setShowEmailSection(false);
    } catch {
      setEmailError('Something went wrong');
    }
  }

  async function handlePasswordChange() {
    const e = {};
    if (!pwForm.current_password)       e.current_password = 'Required';
    if (pwForm.new_password.length < 8) e.new_password     = 'At least 8 characters';
    if (pwForm.new_password !== pwForm.confirm_password) e.confirm_password = 'Passwords do not match';
    if (Object.keys(e).length) { setPwErrors(e); return; }
    try {
      const token = await getToken();
      const res = await fetch(`${PROXY}/api/profile/change-password/`, {
        method:  'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body:    JSON.stringify({
          old_password: pwForm.current_password,
          new_password: pwForm.new_password,
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setPwErrors({ current_password: data.old_password?.[0] ?? data.detail ?? 'Incorrect password' });
        return;
      }
      setPwForm({ current_password: '', new_password: '', confirm_password: '' });
      setShowPwSection(false);
    } catch {
      setPwErrors({ current_password: 'Something went wrong' });
    }
  }

  const initials = [form.first_name[0], form.last_name[0]]
    .filter(Boolean).join('').toUpperCase() || 'CM';

  return (
    <div className="pe-page">

      <button className="pe-back" onClick={() => navigate(-1)}>
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
          <path d="M9 2L4 7l5 5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
        Back to profile
      </button>

      <h1 className="pe-page-title">Edit profile</h1>

      {/* ── Avatar ── */}
      <div className="pe-avatar-row">
        <div className="pe-avatar" onClick={() => fileInputRef.current?.click()}>
          {preview
            ? <img src={preview} alt="Profile" className="pe-avatar-img" />
            : <span className="pe-avatar-initials">{initials}</span>
          }
          <div className="pe-avatar-overlay">
            <svg width="18" height="18" viewBox="0 0 20 20" fill="none">
              <path d="M3 17h14M12.5 3.5l3 3-9 9H3.5v-3l9-9z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </div>
        </div>
        <div>
          <button className="pe-avatar-btn" onClick={() => fileInputRef.current?.click()}>
            Change photo
          </button>
          <p className="pe-avatar-hint">JPG, PNG or WebP · max 5 MB</p>
          {errors.profile_picture && <p className="field-error">{errors.profile_picture}</p>}
        </div>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={handleFileChange}
          style={{ display: 'none' }}
        />
      </div>

      {/* ── Server error banner ── */}
      {serverError && (
        <div style={{
          margin: '0 0 16px',
          padding: '10px 14px',
          background: '#fff0f0',
          border: '1px solid #fcc',
          borderRadius: 6,
          fontSize: 13,
          color: '#c00',
        }}>
          {serverError}
        </div>
      )}

      {/* ── Basic info ── */}
      <section className="pe-section">
        <SectionHeader title="Basic info" />
        <div className="pe-field-row">
          <Field label="First name (optional)">
            <input
              className="pe-input"
              value={form.first_name}
              onChange={e => set('first_name', e.target.value)}
              placeholder="First name"
            />
          </Field>
          <Field label="Last name (optional)">
            <input
              className="pe-input"
              value={form.last_name}
              onChange={e => set('last_name', e.target.value)}
              placeholder="Last name"
            />
          </Field>
        </div>
        <Field label="Username" error={errors.username}>
          <div className="pe-input-prefix">
            <span className="pe-prefix">@</span>
            <input
              className={`pe-input pe-input-with-prefix${errors.username ? ' pe-input-error' : ''}`}
              value={form.username}
              onChange={e => set('username', e.target.value)}
              placeholder="yourhandle"
            />
          </div>
        </Field>
        <Field label="Bio" hint="Tell the world what moves you">
          <textarea
            className="pe-textarea"
            value={form.bio}
            onChange={e => set('bio', e.target.value)}
            placeholder="Artist. Somewhere between chaos and canvas."
            rows={3}
          />
        </Field>
      </section>

      {/* ── Artist type ── */}
      <section className="pe-section">
        <SectionHeader title="Artist type" />
        <div className="pe-chips">
          {ARTIST_TYPES.map(type => (
            <button
              key={type}
              className={`pe-chip${form.artist_types.includes(type) ? ' pe-chip-on' : ''}`}
              onClick={() => toggleArtistType(type)}
              type="button"
            >
              {type}
            </button>
          ))}
        </div>
        <Field label="Primary medium" hint="Used for gallery filtering and display">
          <select
            className="pe-select"
            value={form.medium}
            onChange={e => set('medium', e.target.value)}
          >
            {MEDIUM_OPTIONS.map(opt => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </Field>
      </section>

      {/* ── Social links ── */}
      <section className="pe-section">
        <SectionHeader title="Social links" />
        <Field label="Instagram">
          <div className="pe-input-prefix">
            <span className="pe-prefix">instagram.com/</span>
            <input
              className="pe-input pe-input-with-prefix"
              value={form.instagram}
              onChange={e => set('instagram', e.target.value)}
              placeholder="yourhandle"
            />
          </div>
        </Field>
        <Field label="Website" error={errors.website}>
          <input
            className={`pe-input${errors.website ? ' pe-input-error' : ''}`}
            value={form.website}
            onChange={e => set('website', e.target.value)}
            placeholder="https://yoursite.com"
          />
        </Field>
        <Field label="Twitter / X">
          <div className="pe-input-prefix">
            <span className="pe-prefix">x.com/</span>
            <input
              className="pe-input pe-input-with-prefix"
              value={form.twitter}
              onChange={e => set('twitter', e.target.value)}
              placeholder="yourhandle"
            />
          </div>
        </Field>
      </section>

      {/* ── Blockchain wallet ── */}
      <section className="pe-section">
        <SectionHeader title="Blockchain wallet" />
        <Field
          label="Wallet address"
          hint="Used for NFT minting and transactions"
          error={errors.blockchain_address}
        >
          <input
            className={`pe-input pe-input-mono${errors.blockchain_address ? ' pe-input-error' : ''}`}
            value={form.blockchain_address}
            // FIX: trim on every keystroke to eliminate hidden whitespace
            onChange={e => set('blockchain_address', e.target.value.trim())}
            placeholder={
              ETH_STYLE_NETWORKS.includes(form.blockchain_network)
                ? '0x…'
                : form.blockchain_network === 'Solana'
                  ? 'Solana address…'
                  : 'tz1… / KT1…'
            }
          />
        </Field>
        <Field label="Network">
          <div className="pe-chips">
            {BLOCKCHAIN_OPTIONS.map(net => (
              <button
                key={net}
                className={`pe-chip${form.blockchain_network === net ? ' pe-chip-on' : ''}`}
                onClick={() => {
                  // FIX: when switching networks, clear any existing address
                  // validation error so the wrong-format error disappears
                  set('blockchain_network', net);
                  setErrors(prev => ({ ...prev, blockchain_address: '' }));
                }}
                type="button"
              >
                {net}
              </button>
            ))}
          </div>
        </Field>
      </section>

      <hr className="pe-divider" />

      {/* ── Account ── */}
      <section className="pe-section">
        <SectionHeader title="Account" />

        <div className="pe-account-row">
          <div>
            <p className="pe-account-row-title">Email address</p>
            <p className="pe-account-row-sub">{form.email || '—'}</p>
          </div>
          <button
            className="pe-btn-ghost"
            onClick={() => { setShowEmailSection(v => !v); setShowPwSection(false); }}
          >
            {showEmailSection ? 'Cancel' : 'Change'}
          </button>
        </div>

        {showEmailSection && (
          <div className="pe-inline-form">
            <Field label="New email address" error={emailError}>
              <input
                className={`pe-input${emailError ? ' pe-input-error' : ''}`}
                value={newEmail}
                onChange={e => { setNewEmail(e.target.value); setEmailError(''); }}
                placeholder="new@email.com"
                type="email"
              />
            </Field>
            <button className="pe-btn-primary" onClick={handleEmailChange}>
              Update email
            </button>
          </div>
        )}

        <div className="pe-account-row">
          <div>
            <p className="pe-account-row-title">Password</p>
            <p className="pe-account-row-sub">••••••••••••</p>
          </div>
          <button
            className="pe-btn-ghost"
            onClick={() => { setShowPwSection(v => !v); setShowEmailSection(false); }}
          >
            {showPwSection ? 'Cancel' : 'Update'}
          </button>
        </div>

        {showPwSection && (
          <div className="pe-inline-form">
            <Field label="Current password" error={pwErrors.current_password}>
              <input
                className={`pe-input${pwErrors.current_password ? ' pe-input-error' : ''}`}
                type="password"
                value={pwForm.current_password}
                onChange={e => { setPwForm(p => ({ ...p, current_password: e.target.value })); setPwErrors({}); }}
                placeholder="Enter current password"
              />
            </Field>
            <Field label="New password" error={pwErrors.new_password}>
              <input
                className={`pe-input${pwErrors.new_password ? ' pe-input-error' : ''}`}
                type="password"
                value={pwForm.new_password}
                onChange={e => setPwForm(p => ({ ...p, new_password: e.target.value }))}
                placeholder="Min. 8 characters"
              />
            </Field>
            <Field label="Confirm new password" error={pwErrors.confirm_password}>
              <input
                className={`pe-input${pwErrors.confirm_password ? ' pe-input-error' : ''}`}
                type="password"
                value={pwForm.confirm_password}
                onChange={e => setPwForm(p => ({ ...p, confirm_password: e.target.value }))}
                placeholder="Repeat new password"
              />
            </Field>
            <button className="pe-btn-primary" onClick={handlePasswordChange}>
              Update password
            </button>
          </div>
        )}
      </section>

      {/* ── Save bar ── */}
      <div className="pe-save-row">
        <button className="pe-btn-ghost" onClick={() => navigate(-1)}>
          Cancel
        </button>
        <button
          className={`pe-btn-primary${saving ? ' pe-btn-saving' : ''}${saved ? ' pe-btn-saved' : ''}`}
          onClick={handleSave}
          disabled={saving || saved}
        >
          {saved ? '✓ Saved' : saving ? 'Saving…' : 'Save changes'}
        </button>
      </div>

    </div>
  );
}