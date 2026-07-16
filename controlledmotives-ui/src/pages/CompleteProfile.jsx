import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../api';

// ── Field configs per user type ───────────────────────────────────────────

const FIELDS = {
  gallery: [
    {
      key:         'gallery_name',
      label:       'Gallery Name',
      type:        'text',
      placeholder: 'e.g. Meridian Contemporary',
      required:    true,
    },
    {
      key:         'city',
      label:       'City',
      type:        'text',
      placeholder: 'e.g. New Delhi',
      required:    true,
    },
    {
      key:         'website',
      label:       'Website',
      type:        'url',
      placeholder: 'https://yourgallery.com',
      required:    false,
    },
    {
      key:         'bio',
      label:       'About the Gallery',
      type:        'textarea',
      placeholder: 'Tell collectors what makes your gallery unique…',
      required:    false,
    },
  ],
  artist: [
    {
      key:         'first_name',
      label:       'First Name',
      type:        'text',
      placeholder: 'Your first name',
      required:    true,
    },
    {
      key:         'last_name',
      label:       'Last Name',
      type:        'text',
      placeholder: 'Your last name',
      required:    false,
    },
    {
      key:         'city',
      label:       'City',
      type:        'text',
      placeholder: 'Where are you based?',
      required:    false,
    },
    {
      key:         'website',
      label:       'Website / Portfolio',
      type:        'url',
      placeholder: 'https://yourportfolio.com',
      required:    false,
    },
    {
      key:         'instagram_handle',
      label:       'Instagram',
      type:        'text',
      placeholder: '@yourhandle',
      required:    false,
    },
    {
      key:         'bio',
      label:       'About You',
      type:        'textarea',
      placeholder: 'Tell collectors about your practice…',
      required:    false,
    },
  ],
  collector: [
    {
      key:         'first_name',
      label:       'First Name',
      type:        'text',
      placeholder: 'Your first name',
      required:    false,
    },
    {
      key:         'last_name',
      label:       'Last Name',
      type:        'text',
      placeholder: 'Your last name',
      required:    false,
    },
    {
      key:         'city',
      label:       'City',
      type:        'text',
      placeholder: 'Where are you based?',
      required:    false,
    },
  ],
};

// ── Component ─────────────────────────────────────────────────────────────

export default function CompleteProfile() {
  const navigate = useNavigate();

  // Read user_type from localStorage — set by AuthCallback from the
  // OAuth URL param (most reliable source for new users)
  const userType = localStorage.getItem('user_type') || 'artist';
  const fields   = FIELDS[userType] || FIELDS.artist;

  const [form,    setForm]    = useState(() => {
    const empty = {};
    fields.forEach(f => { empty[f.key] = ''; });
    return empty;
  });
  const [loading, setLoading] = useState(true);
  const [saving,  setSaving]  = useState(false);
  const [error,   setError]   = useState('');

  // Prefill from server — /api/me/ returns { user: {...}, gallery: {...}, artist: {...} }
  useEffect(() => {
    api.getMyProfile()
      .then(data => {
        // Merge all sub-objects so any field key resolves regardless of nesting
        const u       = data.user    ?? {};
        const g       = data.gallery ?? {};
        const a       = data.artist  ?? {};
        const merged  = { ...a, ...g, ...u };   // user fields win

        const prefilled = {};
        fields.forEach(f => {
          prefilled[f.key] = merged[f.key] || '';
        });
        setForm(prefilled);

        // Also sync username and user_type in case they weren't stored yet
        if (u.username)  localStorage.setItem('username',  u.username);
        if (u.user_type) localStorage.setItem('user_type', u.user_type);
      })
      .catch(() => {
        // Leave form empty — user can fill it in
      })
      .finally(() => setLoading(false));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleChange = (key, value) => {
    setForm(prev => ({ ...prev, [key]: value }));
    if (error) setError('');
  };

  const handleSubmit = async () => {
    const missing = fields.filter(f => f.required && !form[f.key]?.trim());
    if (missing.length) {
      setError(`Please fill in: ${missing.map(f => f.label).join(', ')}`);
      return;
    }

    setSaving(true);
    setError('');

    try {
      await api.completeProfile(form);
      navigate('/profile', { replace: true });
    } catch (e) {
      setError(e.message || 'Something went wrong. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleSkip = () => navigate('/profile', { replace: true });

  // ── Loading ──────────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div style={styles.loadingWrap}>
        <div style={styles.spinner} />
        <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
      </div>
    );
  }

  // ── Labels ───────────────────────────────────────────────────────────────

  const typeLabel = { gallery: 'Gallery', artist: 'Artist', collector: 'Collector' }[userType] || 'Profile';

  const filledCount = fields.filter(f => form[f.key]?.trim()).length;
  const progress    = Math.round((filledCount / fields.length) * 100);

  // ── Render ───────────────────────────────────────────────────────────────

  return (
    <div style={styles.page}>

      {/* ── Left panel — branding ── */}
      <div style={styles.left}>
        <a href="/" style={styles.logo}>CONTROLLED.MOTIVES</a>

        <div style={styles.leftContent}>
          <p style={styles.leftEyebrow}>{typeLabel} account</p>
          <h1 style={styles.leftHeading}>
            Complete<br />your profile
          </h1>
          <p style={styles.leftSub}>
            {userType === 'gallery'
              ? 'Help collectors and artists discover your gallery. A complete profile builds trust and drives engagement.'
              : userType === 'artist'
              ? 'Let collectors find and follow your work. A complete profile increases your visibility on the platform.'
              : 'Tell us a little about yourself to personalise your experience.'}
          </p>

          {/* Progress bar */}
          <div style={styles.progressWrap}>
            <div style={styles.progressTrack}>
              <div style={{ ...styles.progressFill, width: `${progress}%` }} />
            </div>
            <p style={styles.progressLabel}>{filledCount} / {fields.length} fields complete</p>
          </div>

          {/* Field pills */}
          <div style={styles.pills}>
            {fields.map(f => {
              const filled = !!form[f.key]?.trim();
              return (
                <div
                  key={f.key}
                  style={{
                    ...styles.pill,
                    background:   filled ? 'rgba(255,255,255,0.15)' : 'transparent',
                    color:        filled ? '#fff' : 'rgba(255,255,255,0.4)',
                    borderColor:  filled ? 'rgba(255,255,255,0.3)' : 'rgba(255,255,255,0.15)',
                  }}
                >
                  {filled && <span style={{ marginRight: 5, fontSize: 9 }}>✓</span>}
                  {f.label}
                  {f.required && !filled && (
                    <span style={{ color: '#e07070', marginLeft: 2 }}>*</span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* ── Right panel — form ── */}
      <div style={styles.right}>
        <div style={styles.formCard}>
          <h2 style={styles.formTitle}>
            {userType === 'gallery' ? 'Gallery details' : 'Your details'}
          </h2>
          <p style={styles.formSub}>
            Fields marked <span style={{ color: '#c94b4b' }}>*</span> are required.
          </p>

          <div style={styles.fields}>
            {fields.map(field => (
              <div key={field.key} style={styles.fieldWrap}>
                <label style={styles.label}>
                  {field.label}
                  {field.required && (
                    <span style={{ color: '#c94b4b', marginLeft: 3 }}>*</span>
                  )}
                </label>

                {field.type === 'textarea' ? (
                  <textarea
                    style={{ ...styles.input, ...styles.textarea }}
                    placeholder={field.placeholder}
                    value={form[field.key] || ''}
                    onChange={e => handleChange(field.key, e.target.value)}
                    rows={4}
                  />
                ) : (
                  <input
                    style={styles.input}
                    type={field.type}
                    placeholder={field.placeholder}
                    value={form[field.key] || ''}
                    onChange={e => handleChange(field.key, e.target.value)}
                  />
                )}
              </div>
            ))}
          </div>

          {error && <div style={styles.errorBox}>{error}</div>}

          <div style={styles.actions}>
            <button
              style={{
                ...styles.submitBtn,
                opacity: saving ? 0.6 : 1,
                cursor:  saving ? 'not-allowed' : 'pointer',
              }}
              onClick={handleSubmit}
              disabled={saving}
            >
              {saving ? 'Saving…' : 'Save & continue'}
            </button>

            <button style={styles.skipBtn} onClick={handleSkip}>
              Skip for now
            </button>
          </div>
        </div>
      </div>

      <style>{`
        @keyframes spin { to { transform: rotate(360deg); } }
        * { box-sizing: border-box; }
        textarea:focus, input:focus {
          outline: none;
          border-color: #111 !important;
        }
        @media (max-width: 768px) {
          .cp-page { grid-template-columns: 1fr !important; }
          .cp-left { display: none !important; }
        }
      `}</style>
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────

const styles = {
  page: {
    minHeight: '100vh',
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    fontFamily: 'var(--font-display, "Times New Roman", serif)',
  },

  // Left
  left: {
    background: '#111',
    color: '#fff',
    padding: '48px 56px',
    display: 'flex',
    flexDirection: 'column',
    position: 'sticky',
    top: 0,
    height: '100vh',
    overflowY: 'auto',
  },
  logo: {
    fontFamily: 'var(--font-display, "Times New Roman", serif)',
    fontSize: 12,
    letterSpacing: '0.18em',
    color: '#fff',
    textDecoration: 'none',
    marginBottom: 'auto',
    opacity: 0.7,
  },
  leftContent: {
    marginTop: 'auto',
    paddingBottom: 24,
  },
  leftEyebrow: {
    fontSize: 10,
    letterSpacing: '0.2em',
    textTransform: 'uppercase',
    color: 'rgba(255,255,255,0.4)',
    marginBottom: 16,
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
  },
  leftHeading: {
    fontSize: 48,
    fontWeight: 300,
    lineHeight: 1.05,
    marginBottom: 20,
    letterSpacing: '-0.01em',
  },
  leftSub: {
    fontSize: 14,
    lineHeight: 1.7,
    color: 'rgba(255,255,255,0.5)',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    maxWidth: 340,
    marginBottom: 32,
  },
  progressWrap: {
    marginBottom: 24,
  },
  progressTrack: {
    height: 1,
    background: 'rgba(255,255,255,0.12)',
    borderRadius: 1,
    overflow: 'hidden',
    marginBottom: 8,
  },
  progressFill: {
    height: '100%',
    background: 'rgba(255,255,255,0.6)',
    borderRadius: 1,
    transition: 'width 0.3s ease',
  },
  progressLabel: {
    fontSize: 11,
    color: 'rgba(255,255,255,0.35)',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    letterSpacing: '0.08em',
  },
  pills: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 8,
  },
  pill: {
    fontSize: 11,
    letterSpacing: '0.06em',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    padding: '5px 12px',
    borderRadius: 999,
    border: '1px solid',
    transition: 'all 0.2s ease',
    userSelect: 'none',
  },

  // Right
  right: {
    background: '#fafaf8',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '48px 40px',
    overflowY: 'auto',
  },
  formCard: {
    width: '100%',
    maxWidth: 460,
  },
  formTitle: {
    fontSize: 26,
    fontWeight: 300,
    letterSpacing: '-0.01em',
    color: '#111',
    marginBottom: 6,
  },
  formSub: {
    fontSize: 13,
    color: '#999',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    marginBottom: 32,
  },
  fields: {
    display: 'flex',
    flexDirection: 'column',
    gap: 22,
  },
  fieldWrap: {
    display: 'flex',
    flexDirection: 'column',
    gap: 7,
  },
  label: {
    fontSize: 10,
    letterSpacing: '0.14em',
    textTransform: 'uppercase',
    color: '#111',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
  },
  input: {
    width: '100%',
    padding: '11px 14px',
    fontSize: 14,
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    color: '#111',
    background: '#fff',
    border: '1px solid #e0e0e0',
    borderRadius: 3,
    outline: 'none',
    transition: 'border-color 0.2s',
    boxSizing: 'border-box',
  },
  textarea: {
    resize: 'vertical',
    lineHeight: 1.6,
    minHeight: 96,
  },
  errorBox: {
    marginTop: 20,
    padding: '11px 14px',
    background: '#fff5f5',
    border: '1px solid #fccaca',
    borderRadius: 3,
    fontSize: 13,
    color: '#c94b4b',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
  },
  actions: {
    marginTop: 32,
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
    alignItems: 'flex-start',
  },
  submitBtn: {
    padding: '12px 28px',
    fontSize: 12,
    letterSpacing: '0.1em',
    textTransform: 'uppercase',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    background: '#111',
    color: '#fff',
    border: 'none',
    borderRadius: 2,
    cursor: 'pointer',
    transition: 'opacity 0.2s',
  },
  skipBtn: {
    background: 'none',
    border: 'none',
    fontSize: 12,
    color: '#aaa',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    cursor: 'pointer',
    padding: 0,
    textDecoration: 'underline',
    textUnderlineOffset: 3,
    letterSpacing: '0.04em',
  },
  loadingWrap: {
    minHeight: '100vh',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 16,
    background: '#fafaf8',
  },
  spinner: {
    width: 22,
    height: 22,
    border: '1.5px solid #e0e0e0',
    borderTopColor: '#111',
    borderRadius: '50%',
    animation: 'spin 0.8s linear infinite',
  },
};