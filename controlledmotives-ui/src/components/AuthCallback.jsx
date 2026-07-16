import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

const BASE = import.meta.env.VITE_API_URL || 'https://controlledmotives-jpg.onrender.com';

export default function AuthCallback() {
  const navigate = useNavigate();

  useEffect(() => {
    const params   = new URLSearchParams(window.location.search);
    const access   = params.get("access");
    const refresh  = params.get("refresh");
    const userType = params.get("user_type");
    const isNew    = params.get("is_new") === "true";

    if (!access) {
      navigate("/login", { replace: true });
      return;
    }

    // Store tokens immediately
    localStorage.setItem("access_token",  access);
    if (refresh)  localStorage.setItem("refresh_token", refresh);
    if (userType) localStorage.setItem("user_type",     userType);

    // Fetch full user info to store username + confirm user_type
    // (user_type from URL params is the source of truth for new users,
    //  but we also want username stored for ViewProfile detection)
    fetch(`${BASE}/api/me/`, {
      headers: { Authorization: `Bearer ${access}` },
    })
      .then(r => r.ok ? r.json() : null)
      .then(data => {
        if (!data) return;
        const u = data.user ?? data;

        // Store username for ViewProfile gallery detection
        if (u.username) localStorage.setItem('username', u.username);

        // user_type from URL params takes priority for new users
        // (they just selected it on signup); for returning users,
        // trust what the server says
        const resolvedType = userType || u.user_type;
        if (resolvedType) localStorage.setItem('user_type', resolvedType);
      })
      .catch(() => {
        // Non-fatal — tokens are stored, navigation will proceed
      })
      .finally(() => {
        navigate(isNew ? "/complete-profile" : "/", { replace: true });
      });

  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      fontFamily: 'var(--font-display, serif)',
      gap: 16,
    }}>
      <div style={{
        width: 24,
        height: 24,
        border: '1.5px solid #ddd',
        borderTopColor: '#111',
        borderRadius: '50%',
        animation: 'spin 0.8s linear infinite',
      }} />
      <p style={{
        fontSize: 13,
        letterSpacing: '0.1em',
        color: '#999',
        fontFamily: 'var(--font-body, sans-serif)',
      }}>
        Signing you in…
      </p>
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
    </div>
  );
}