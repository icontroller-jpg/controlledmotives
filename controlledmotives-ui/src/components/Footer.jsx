import { useState, useEffect, useRef } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api';
import SwitchAccountModal from './SwitchAccountModal';
import './Footer.css';

/* ── Icons ───────────────────────────────────────────────────── */
const IconHome = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 12L12 4l9 8" />
    <path d="M5 10v9a1 1 0 001 1h4v-5h4v5h4a1 1 0 001-1v-9" />
  </svg>
);

const IconProfile = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="12" cy="8" r="4" />
    <path d="M4 20c0-4 3.582-7 8-7s8 3 8 7" />
  </svg>
);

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
      className={`dock__item${active ? ' is-active' : ''}`}
      aria-label={canSwitch ? `${label} (hold to switch account)` : label}
      aria-current={active ? 'page' : undefined}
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
        <img className="dock__avatar" src={avatar} alt={username || label} draggable={false} />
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
    <footer className="dock-root">
      {/* Floating dock: Home and Profile only, on every screen size. */}
      <nav className="dock" aria-label="Primary">
        <Link
          to="/"
          className={`dock__item${pathname === '/' ? ' is-active' : ''}`}
          aria-label="Home"
          aria-current={pathname === '/' ? 'page' : undefined}
        >
          <IconHome />
          <span>Home</span>
        </Link>

        <ProfileTab
          active={pathname === '/profile'}
          label="Profile"
          avatar={avatar}
          username={username}
          canSwitch={isLoggedIn}
          onLongPress={() => setShowSwitchOpen(true)}
        />
      </nav>

      {/* Outside the <nav>: its backdrop-filter would trap a fixed-position modal. */}
      {showSwitchOpen && (
        <SwitchAccountModal onClose={() => setShowSwitchOpen(false)} />
      )}
    </footer>
  );
}