import { Link, useLocation } from 'react-router-dom';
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
  { to: '/artists', Icon: IconArtists, label: 'Artists' },
  { to: '/profile', Icon: IconProfile, label: 'Profile' },
];

export default function Footer() {
  const { pathname } = useLocation();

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
        {NAV.map(({ to, Icon, label }) => (
          <Link
            key={to}
            to={to}
            className={pathname === to ? 'active' : ''}
            aria-label={label}
          >
            <Icon />
            <span>{label}</span>
          </Link>
        ))}
      </nav>

    </footer>
  );
}