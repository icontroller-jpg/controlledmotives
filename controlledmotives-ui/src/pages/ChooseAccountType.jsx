import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getDefaultRouteForUserType } from '../utils/authRouting';
import './Signup.css'; // reuses the type-card styles from Signup step 1

const BASE = import.meta.env.VITE_API_URL || 'https://controlledmotives-jpg.onrender.com';

const ACCOUNT_TYPES = [
  { id: 'collector', label: 'Collector', icon: '◎' },
  { id: 'artist',    label: 'Artist',    icon: '◈' },
  { id: 'gallery',   label: 'Gallery',   icon: '▣' },
];

// Reached only when a Google sign-in created a brand-new account with no
// explicit user_type — Google One Tap and the "Continue with Google"
// button on Login.jsx both skip the type choice entirely (there's no UI
// moment to ask during either), so the account lands here as
// user_type='artist' by default (see _resolve_user_type in the backend
// patch) until the person actually picks one.
export default function ChooseAccountType() {
  const navigate = useNavigate();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSelect = async (userType) => {
    setError('');
    setSaving(true);
    try {
      const access = localStorage.getItem('access_token');
      const res = await fetch(`${BASE}/api/set-account-type/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${access}`,
        },
        body: JSON.stringify({ user_type: userType }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || 'Could not save your account type.');

      localStorage.setItem('user_type', data.user_type);
      navigate(getDefaultRouteForUserType(data.user_type), { replace: true });
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <div className="signup">
      <div className="signup__panel">
        <span className="signup__logo">controlled.motives</span>
        <div className="signup__headline-wrap">
          <h1 className="signup__headline">
            <span>One last</span>
            <span className="signup__headline-last">thing.</span>
          </h1>
          <p className="signup__subline">
            How do you want<br />to exist here.
          </p>
        </div>
      </div>

      <div className="signup__form-panel">
        <div className="signup__form-inner">
          <p className="signup__eyebrow">You're signed in</p>
          <p className="signup__step-label">I am a —</p>

          {error && <p className="signup__error">{error}</p>}

          <div className="signup__type-grid">
            {ACCOUNT_TYPES.map(type => (
              <button
                key={type.id}
                className="signup__type-card"
                onClick={() => handleSelect(type.id)}
                disabled={saving}
                type="button"
              >
                <span className="signup__type-icon">{type.icon}</span>
                <span className="signup__type-name">{type.label}</span>
                <span className="signup__type-arrow">→</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}