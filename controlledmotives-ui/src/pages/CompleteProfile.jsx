import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../api';

// ── Field configs per user type ───────────────────────────────────────────

const FIELDS = {
  gallery: [
    {
      key: 'gallery_name',
      label: 'Gallery Name',
      type: 'text',
      placeholder: 'e.g. Meridian Contemporary',
      required: true,
    },
    {
      key: 'city',
      label: 'City',
      type: 'text',
      placeholder: 'e.g. New York',
      required: true,
    },
    {
      key: 'website',
      label: 'Website',
      type: 'url',
      placeholder: 'https://yourgallery.com',
      required: false,
    },
    {
      key: 'bio',
      label: 'About the Gallery',
      type: 'textarea',
      placeholder: 'Tell collectors what makes your gallery unique…',
      required: false,
    },
  ],
  artist: [
    {
      key: 'first_name',
      label: 'First Name',
      type: 'text',
      placeholder: 'Your first name',
      required: true,
    },
    {
      key: 'last_name',
      label: 'Last Name',
      type: 'text',
      placeholder: 'Your last name',
      required: false,
    },
    {
      key: 'city',
      label: 'City',
      type: 'text',
      placeholder: 'Where are you based?',
      required: false,
    },
    {
      key: 'website',
      label: 'Website / Portfolio',
      type: 'url',
      placeholder: 'https://yourportfolio.com',
      required: false,
    },
    {
      key: 'instagram_handle',
      label: 'Instagram',
      type: 'text',
      placeholder: '@yourhandle',
      required: false,
    },
    {
      key: 'bio',
      label: 'About You',
      type: 'textarea',
      placeholder: 'Tell collectors about your practice…',
      required: false,
    },
  ],
  collector: [
    {
      key: 'first_name',
      label: 'First Name',
      type: 'text',
      placeholder: 'Your first name',
      required: false,
    },
    {
      key: 'last_name',
      label: 'Last Name',
      type: 'text',
      placeholder: 'Your last name',
      required: false,
    },
    {
      key: 'city',
      label: 'City',
      type: 'text',
      placeholder: 'Where are you based?',
      required: false,
    },
  ],
};

// ── Component ─────────────────────────────────────────────────────────────

export default function CompleteProfile() {
  const navigate   = useNavigate();
  const userType   = localStorage.getItem('user_type') || 'artist';
  const fields     = FIELDS[userType] || FIELDS.artist;

  const [form,    setForm]    = useState({});
  const [loading, setLoading] = useState(true);
  const [saving,  setSaving]  = useState(false);
  const [error,   setError]   = useState('');
  const [step,    setStep]    = useState(0); // which field is "active" visually

  // Prefill from server
  useEffect(() => {
    api.getMyProfile()
      .then(data => {
        const prefilled = {};
        fields.forEach(f => { prefilled[f.key] = data[f.key] || ''; });
        setForm(prefilled);
      })
      .catch(() => {
        const empty = {};
        fields.forEach(f => { empty[f.key] = ''; });
        setForm(empty);
      })
      .finally(() => setLoading(false));
  }, []);

  const handleChange = (key, value) => {
    setForm(prev => ({ ...prev, [key]: value }));
  };

  const handleSubmit = async () => {
    // Validate required fields
    const missing = fields.filter(f => f.required && !form[f.key]?.trim());
    if (missing.length) {
      setError(`Please fill in: ${missing.map(f => f.label).join(', ')}`);
      return;
    }

    setSaving(true);
    setError('');

    try {
      await api.completeProfile(form);
      // Redirect based on user type
      if (userType === 'gallery')   navigate('/profile');
      else if (userType === 'artist') navigate('/profile');
      else navigate('/');
    } catch (e) {
      setError(e.message || 'Something went wrong. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleSkip = () => {
    if (userType === 'gallery') navigate('/profile');
    else navigate('/');
  };

  // ── Render ──────────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div style={styles.loadingWrap}>
        <div style={styles.spinner} />
      </div>
    );
  }

  const typeLabel = {
    gallery:   'Gallery',
    artist:    'Artist',
    collector: 'Collector',
  }[userType] || 'Profile';

  return (
    <div style={styles.page}>
      {/* Left column — branding / context */}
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

          {/* Field progress pills */}
          <div style={styles.pills}>
            {fields.map((f, i) => (
              <div
                key={f.key}
                style={{
                  ...styles.pill,
                  background: form[f.key]?.trim()
                    ? 'var(--text-dark, #111)'
                    : 'transparent',
                  color: form[f.key]?.trim()
                    ? '#fff'
                    : 'var(--text-muted, #888)',
                  borderColor: form[f.key]?.trim()
                    ? 'var(--text-dark, #111)'
                    : 'var(--mid-grey, #ddd)',
                }}
              >
                {f.label}
                {f.required && (
                  <span style={{ color: form[f.key]?.trim() ? '#fff' : '#c94b4b', marginLeft: 2 }}>*</span>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Right column — form */}
      <div style={styles.right}>
        <div style={styles.formCard}>
          <h2 style={styles.formTitle}>
            {userType === 'gallery' ? 'Gallery details' : 'Your details'}
          </h2>
          <p style={styles.formSub}>
            Fields marked <span style={{ color: '#c94b4b' }}>*</span> are required.
          </p>

          <div style={styles.fields}>
            {fields.map((field, i) => (
              <div
                key={field.key}
                style={styles.fieldWrap}
                onFocus={() => setStep(i)}
              >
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

          {error && (
            <div style={styles.errorBox}>
              {error}
            </div>
          )}

          <div style={styles.actions}>
            <button
              style={{
                ...styles.submitBtn,
                opacity: saving ? 0.6 : 1,
                cursor: saving ? 'not-allowed' : 'pointer',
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
    </div>
  );
}

// ── Styles — matches Controlled Motives' refined, editorial aesthetic ─────

const styles = {
  page: {
    minHeight: '100vh',
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    fontFamily: 'var(--font-display, "Times New Roman", serif)',
  },

  // ── Left ────────────────────────────────────────────────────────────────
  left: {
    background: 'var(--text-dark, #111)',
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
    fontSize: 13,
    letterSpacing: '0.18em',
    color: '#fff',
    textDecoration: 'none',
    marginBottom: 'auto',
  },
  leftContent: {
    marginTop: 'auto',
    paddingBottom: 24,
  },
  leftEyebrow: {
    fontSize: 11,
    letterSpacing: '0.2em',
    textTransform: 'uppercase',
    color: 'rgba(255,255,255,0.45)',
    marginBottom: 16,
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
  },
  leftHeading: {
    fontSize: 52,
    fontWeight: 300,
    lineHeight: 1.05,
    marginBottom: 24,
    letterSpacing: '-0.01em',
  },
  leftSub: {
    fontSize: 15,
    lineHeight: 1.65,
    color: 'rgba(255,255,255,0.6)',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    maxWidth: 360,
    marginBottom: 40,
  },
  pills: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 8,
  },
  pill: {
    fontSize: 11,
    letterSpacing: '0.08em',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    padding: '5px 12px',
    borderRadius: 999,
    border: '1px solid',
    transition: 'all 0.25s ease',
    userSelect: 'none',
  },

  // ── Right ───────────────────────────────────────────────────────────────
  right: {
    background: 'var(--bg-light, #fafaf8)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '48px 40px',
    overflowY: 'auto',
  },
  formCard: {
    width: '100%',
    maxWidth: 480,
  },
  formTitle: {
    fontSize: 28,
    fontWeight: 300,
    letterSpacing: '-0.01em',
    color: 'var(--text-dark, #111)',
    marginBottom: 6,
  },
  formSub: {
    fontSize: 13,
    color: 'var(--text-muted, #888)',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    marginBottom: 36,
  },
  fields: {
    display: 'flex',
    flexDirection: 'column',
    gap: 24,
  },
  fieldWrap: {
    display: 'flex',
    flexDirection: 'column',
    gap: 7,
  },
  label: {
    fontSize: 11,
    letterSpacing: '0.14em',
    textTransform: 'uppercase',
    color: 'var(--text-dark, #111)',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
  },
  input: {
    width: '100%',
    padding: '12px 14px',
    fontSize: 15,
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    color: 'var(--text-dark, #111)',
    background: '#fff',
    border: '1px solid var(--mid-grey, #ddd)',
    borderRadius: 4,
    outline: 'none',
    transition: 'border-color 0.2s',
    boxSizing: 'border-box',
  },
  textarea: {
    resize: 'vertical',
    lineHeight: 1.6,
    minHeight: 100,
  },
  errorBox: {
    marginTop: 20,
    padding: '12px 16px',
    background: '#fff5f5',
    border: '1px solid #fccaca',
    borderRadius: 4,
    fontSize: 13,
    color: '#c94b4b',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
  },
  actions: {
    marginTop: 36,
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
    alignItems: 'flex-start',
  },
  submitBtn: {
    padding: '13px 32px',
    fontSize: 13,
    letterSpacing: '0.1em',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    background: 'var(--text-dark, #111)',
    color: '#fff',
    border: 'none',
    borderRadius: 2,
    cursor: 'pointer',
    transition: 'opacity 0.2s',
  },
  skipBtn: {
    background: 'none',
    border: 'none',
    fontSize: 13,
    color: 'var(--text-muted, #888)',
    fontFamily: 'var(--font-body, "Helvetica Neue", sans-serif)',
    cursor: 'pointer',
    padding: 0,
    textDecoration: 'underline',
    textUnderlineOffset: 3,
  },
  loadingWrap: {
    minHeight: '100vh',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  spinner: {
    width: 24,
    height: 24,
    border: '2px solid var(--mid-grey, #ddd)',
    borderTopColor: 'var(--text-dark, #111)',
    borderRadius: '50%',
    animation: 'spin 0.8s linear infinite',
  },
};