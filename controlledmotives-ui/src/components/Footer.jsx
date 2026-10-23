import { useState, useEffect, useRef } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api';
import SwitchAccountModal from './SwitchAccountModal';
import './Footer.css';

/* ── Crisp SVG icons ─────────────────────────────────────────── */
const IconHome = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 12L12 4l9 8" />
    <path d="M5 10v9a1 1 0 001 1h4v-5h4v5h4a1 1 0 001-1v-9" />
  </svg>
);

const IconGallery = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="3" width="7" height="7" rx="0.5" />
    <rect x="14" y="3" width="7" height="7" rx="0.5" />
    <rect x="3" y="14" width="7" height="7" rx="0.5" />
    <rect x="14" y="14" width="7" height="7" rx="0.5" />
  </svg>
);

const IconMoments = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="3" width="18" height="18" rx="2" />
    <circle cx="12" cy="12" r="4" />
    <line x1="12" y1="3" x2="12" y2="7" />
    <line x1="12" y1="17" x2="12" y2="21" />
    <line x1="3" y1="12" x2="7" y2="12" />
    <line x1="17" y1="12" x2="21" y2="12" />
  </svg>
);

/* Artists — group/multiple-people icon to distinguish from Profile */
const IconArtists = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
    {/* back person */}
    <circle cx="16" cy="8" r="2.8" />
    <path d="M20.5 20c0-3.038-2.015-5.5-4.5-5.5" />
    {/* front person */}
    <circle cx="9" cy="7.5" r="3" />
    <path d="M3 20c0-3.314 2.686-6 6-6s6 2.686 6 6" />
  </svg>
);

/* Profile — single person with a subtle settings/cog badge to signal "my account" */
const IconProfile = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="8" r="3.5" />
    <path d="M4.5 20c0-4.142 3.358-7.5 7.5-7.5s7.5 3.358 7.5 7.5" />
    {/* small badge ring bottom-right to differentiate */}
    <circle cx="17.5" cy="16.5" r="2.5" />
    <line x1="17.5" y1="15" x2="17.5" y2="15.1" strokeWidth="1.6" strokeLinecap="round" />
    <line x1="17.5" y1="18" x2="17.5" y2="18.1" strokeWidth="1.6" strokeLinecap="round" />
    <line x1="16" y1="16.5" x2="16.1" y2="16.5" strokeWidth="1.6" strokeLinecap="round" />
    <line x1="19" y1="16.5" x2="19.1" y2="16.5" strokeWidth="1.6" strokeLinecap="round" />
  </svg>
);

const NAV = [
  { to: '/',        Icon: IconHome,    label: 'Home'    },
  { to: '/gallery', Icon: IconGallery, label: 'Gallery' },
  { to: '/moments', Icon: IconMoments, label: 'Moments' },
  { to: '/profile', Icon: IconProfile, label: 'Profile' },
];

// How long a press must be held to count as a "long press" (ms).
const LONG_PRESS_MS = 500;

/* Login state from the access token. Updates on other tabs ('storage')
   and in this tab when login/logout code dispatches 'auth-change'. */
const hasToken = () => !!localStorage.getItem('access_token');

function useIsLoggedIn() {
  const [loggedIn, setLoggedIn] = useState(hasToken);
  useEffect(() => {
    const sync = () => setLoggedIn(hasToken());
    sync();
    window.addEventListener('storage', sync);
    window.addEventListener('auth-change', sync);
    return () => {
      window.removeEventListener('storage', sync);
      window.removeEventListener('auth-change', sync);
    };
  }, []);
  return loggedIn;
}

/* ── Profile tab: avatar instead of the svg, long press = switch account ── */
function ProfileTab({ active, label, avatar, username, canSwitch, onLongPress }) {
  const timer        = useRef(null);
  const didLongPress = useRef(false);

  const clear = () => {
    if (timer.current) {
      clearTimeout(timer.current);
      timer.current = null;
    }
  };

  const start = () => {
    if (!canSwitch) return;
    didLongPress.current = false;
    clear();
    timer.current = setTimeout(() => {
      timer.current = null;
      didLongPress.current = true;
      onLongPress();
    }, LONG_PRESS_MS);
  };

  // Don't leave a pending timer behind if the footer unmounts mid-press.
  useEffect(() => clear, []);

  return (
    <Link
      to="/profile"
      className={`footer__profile-tab${active ? ' active' : ''}`}
      aria-label={canSwitch ? `${label} (hold to switch account)` : label}
      draggable={false}
      onPointerDown={start}
      onPointerUp={clear}
      onPointerLeave={clear}
      onPointerCancel={clear}
      onContextMenu={e => { if (canSwitch) e.preventDefault(); }}  // stop the long-press context menu on touch
      onClick={e => {
        // The long press already opened the switcher — don't also navigate.
        if (didLongPress.current) {
          e.preventDefault();
          didLongPress.current = false;
        }
      }}
    >
      {avatar ? (
        <img
          className="footer__avatar"
          src={avatar}
          alt={username || label}
          draggable={false}
        />
      ) : (
        <IconProfile />
      )}
      <span>{label}</span>
    </Link>
  );
}

export default function Footer() {
  const { pathname } = useLocation();
  const isLoggedIn = useIsLoggedIn();
  const [showSwitchOpen, setShowSwitchOpen] = useState(false);

  // Shared/cached via React Query, so it doesn't refetch on every navigation.
  const { data: profile } = useQuery({
    queryKey: ['my-profile'],
    queryFn: () => api.getMyProfile(),
    enabled: isLoggedIn,
    staleTime: 5 * 60_000,
  });

  const avatar   = isLoggedIn ? (profile?.artist?.profile_picture ?? null) : null;
  const username = isLoggedIn ? (profile?.user?.username ?? null) : null;

  return (
    <footer className="footer">

      {/* ── Desktop: minimal strip ─────────────────────────────── */}
      <div className="footer__inner">
        <div className="footer__brand">
          <span className="footer__logo-cm">controlled.motives</span>
          <p className="footer__tagline">A curated platform for independent artists.</p>
        </div>

        <div className="footer__links">
          <div className="footer__col">
            <h4 className="footer__col-title">Explore</h4>
            <Link to="/gallery">Gallery</Link>
            <Link to="/artists">Artists</Link>
          </div>
          <div className="footer__col">
            <h4 className="footer__col-title">Account</h4>
            <Link to="/login">Sign In</Link>
            <Link to="/signup">Join</Link>
          </div>
        </div>
      </div>

      <div className="footer__bottom">
        <p>© {new Date().getFullYear()} Controlled Motives. All rights reserved.</p>
      </div>

      {/* ── Mobile: fixed hybrid nav (icon + label + dot) ─────── */}
      <nav className="footer__mob-nav" aria-label="Mobile navigation">
        {NAV.map(({ to, Icon, label }) => {
          if (to === '/profile') {
            return (
              <ProfileTab
                key={to}
                active={pathname === to}
                label={label}
                avatar={avatar}
                username={username}
                canSwitch={isLoggedIn}
                onLongPress={() => setShowSwitchOpen(true)}
              />
            );
          }
          return (
            <Link
              key={to}
              to={to}
              className={pathname === to ? 'active' : ''}
              aria-label={label}
            >
              <Icon />
              <span>{label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Outside the <nav>: its backdrop-filter would trap a fixed-position modal. */}
      {showSwitchOpen && (
        <SwitchAccountModal onClose={() => setShowSwitchOpen(false)} />
      )}

    </footer>
  );
}