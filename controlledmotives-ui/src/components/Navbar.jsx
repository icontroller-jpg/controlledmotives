import { useState, useEffect, useRef } from 'react';
import { Link, useLocation } from 'react-router-dom';
import './Navbar.css';

const links = [
  {
    to: '/',
    label: 'Home',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" width="18" height="18">
        <path d="M3 12L12 4l9 8" /><path d="M5 10v9a1 1 0 001 1h4v-5h4v5h4a1 1 0 001-1v-9" />
      </svg>
    ),
  },
  {
    to: '/gallery',
    label: 'Gallery',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" width="18" height="18">
        <rect x="3" y="3" width="18" height="18" rx="2" />
        <circle cx="8.5" cy="8.5" r="1.5" />
        <path d="M21 15l-5-5L5 21" />
      </svg>
    ),
  },
];

function useScrollHide(threshold = 8) {
  const [hidden, setHidden] = useState(false);
  const lastY   = useRef(0);
  const ticking = useRef(false);

  useEffect(() => {
    const handler = () => {
      if (ticking.current) return;
      ticking.current = true;
      requestAnimationFrame(() => {
        const y     = window.scrollY;
        const delta = y - lastY.current;
        if (Math.abs(delta) > threshold) {
          setHidden(delta > 0 && y > 60);
          lastY.current = y;
        }
        ticking.current = false;
      });
    };
    window.addEventListener('scroll', handler, { passive: true });
    return () => window.removeEventListener('scroll', handler);
  }, [threshold]);

  return hidden;
}

/*
  Tracks login state from the access token in localStorage.
  Updates on: route changes (re-render), other tabs ('storage' event),
  and the same tab when you dispatch: window.dispatchEvent(new Event('auth-change'))
  right after setting or removing the token in your login/logout code.
*/
const hasToken = () => !!localStorage.getItem('access_token');

function useIsLoggedIn() {
  const [loggedIn, setLoggedIn] = useState(hasToken);

  useEffect(() => {
    const sync = () => setLoggedIn(hasToken());
    sync(); // catch any change that happened before the listeners attached
    window.addEventListener('storage', sync);
    window.addEventListener('auth-change', sync);
    return () => {
      window.removeEventListener('storage', sync);
      window.removeEventListener('auth-change', sync);
    };
  }, []);

  return loggedIn;
}

export default function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false);
  const location  = useLocation();
  const navHidden = useScrollHide();

  const isLoggedIn = useIsLoggedIn();

  // Close drawer on route change
  useEffect(() => setMenuOpen(false), [location]);

  // Also reveal navbar when drawer is open
  const isHidden = navHidden && !menuOpen;

  return (
    <nav className={`navbar${isHidden ? ' navbar--hidden' : ''}`}>
      <div className="navbar__inner">

        {/* Logo */}
        <Link to="/" className="navbar__logo">
          <span className="navbar__logo-full">controlled.motives</span>
        </Link>

        {/* Desktop links */}
        <ul className="navbar__links">
          {links.map(({ to, label }) => (
            <li key={to}>
              <Link
                to={to}
                className={`navbar__link ${location.pathname === to ? 'navbar__link--active' : ''}`}
              >
                {label}
              </Link>
            </li>
          ))}
        </ul>

        {/* Desktop auth */}
        <div className="navbar__actions">
          {!isLoggedIn && (
            <>
              <Link to="/login"  className="navbar__btn navbar__btn--ghost">Sign in</Link>
              <Link to="/signup" className="navbar__btn navbar__btn--solid">Join</Link>
            </>
          )}
        </div>

      </div>

      {/* Mobile drawer */}
      <div className={`navbar__drawer ${menuOpen ? 'navbar__drawer--open' : ''}`} aria-hidden={!menuOpen}>
        <ul className="navbar__drawer-links">
          {links.map(({ to, label, icon }) => (
            <li key={to}>
              <Link
                to={to}
                className={`navbar__drawer-link ${location.pathname === to ? 'navbar__drawer-link--active' : ''}`}
              >
                <span className="navbar__drawer-icon">{icon}</span>
                {label}
              </Link>
            </li>
          ))}
        </ul>

        {!isLoggedIn && (
          <div className="navbar__drawer-actions">
            <Link to="/login"  className="navbar__btn navbar__btn--ghost">Sign in</Link>
            <Link to="/signup" className="navbar__btn navbar__btn--solid">Join</Link>
          </div>
        )}
      </div>
    </nav>
  );
}