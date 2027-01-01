import { BrowserRouter, Routes, Route, useLocation, Outlet, Navigate } from 'react-router-dom';
import { lazy, Suspense, useEffect, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Helmet } from 'react-helmet-async';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import Canonical from './components/Canonical';
import Home from './pages/Home';
import DeskApp from './desk/DeskApp.jsx';
import Gallery from './pages/Gallery';
import ArtworkDetail from './pages/ArtworkDetail';
import OwnPage from './pages/OwnPage';
import Artists from './pages/Artists';
import Profile from './pages/Profile';
import Login from './pages/Login';
import Signup from './pages/Signup';
import ChooseAccountType from './pages/ChooseAccountType';
import UploadPage from './pages/UploadPage';
import Notifications from './pages/Notifications';
import ProfileEdit from './components/ProfileEdit';
import ViewProfile from './pages/ViewProfile';
import PricingPage from './pages/PricingPage';
import CollectorProfile from './pages/CollectorProfile';
import Search from './pages/Search';
import Settings from './pages/Settings';
import Terms from './components/Terms';
import Help from './components/Help';
import About from './components/About';
import Privacy from './components/Privacy';
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";
import SplashScreen from './components/SplashScreen';
import './index.css';
import EditPost from './components/EditPost';
import AuthCallback from "./components/AuthCallback";
import WalletDashboard    from './pages/WalletDashboard';
import CashOut            from './pages/CashOut';
import Deposit            from './pages/Deposit';
import SendInternal       from './pages/SendInternal';
import SendOnChain        from './pages/SendOnChain';
import TransactionHistory from './pages/TransactionHistory';
import InvitationRequest from "./pages/InvitationRequest";
import AdminPage  from "./pages/Admin.jsx";
import Verify     from './pages/Verify';
import Bank       from './pages/Bank';
import BankConsole from './pages/BankConsole';

const Moments = lazy(() => import('./pages/Moments'));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000,
    },
  },
});

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}

const isLoggedIn = () => !!localStorage.getItem('access_token');

function PublicOnly({ children }) {
  return isLoggedIn() ? <Navigate to="/" replace /> : children;
}

// Wraps a single route's element rather than gating a whole subtree.
// Account-only actions (home, upload, wallet, edit profile, notifications)
// are gated, while content pages (artwork, artists, gallery, profiles,
// search) are readable by anyone, logged in or not.
function RequireAuth({ children }) {
  return isLoggedIn() ? children : <Navigate to="/login" replace />;
}

function AppShell() {
  return (
    <>
      <ScrollToTop />
      <Navbar />
      <main>
        <Outlet />
      </main>
      <Footer />
    </>
  );
}

function NotFound() {
  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      paddingTop: 'var(--nav-height)',
      fontFamily: 'var(--font-display)',
      textAlign: 'center',
    }}>
      {/* The server returns HTTP 200 for unknown SPA routes, which Google
          reports as a "Soft 404". noindex tells it not to index this view. */}
      <Helmet>
        <meta name="robots" content="noindex, nofollow" />
        <title>Page not found | Controlled Motives</title>
      </Helmet>
      <p style={{ fontSize: 11, letterSpacing: '0.2em', textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 16 }}>
        404
      </p>
      <h1 style={{ fontSize: 56, fontWeight: 300, color: 'var(--text-dark)', marginBottom: 16 }}>
        Page not found
      </h1>
      <a href="/" style={{ fontSize: 13, color: 'var(--text-muted)', borderBottom: '1px solid var(--mid-grey)', paddingBottom: 2 }}>
        Return home
      </a>
    </div>
  );
}

export default function App() {
  const [showSplash, setShowSplash] = useState(true);

  return (
    <QueryClientProvider client={queryClient}>
      {showSplash && <SplashScreen onDone={() => setShowSplash(false)} />}

      <BrowserRouter>
        {/* Per-route <link rel="canonical"> and og:url. Replaces the static
            canonical that used to live in index.html. */}
        <Canonical />

        <Routes>

          {/* ── Fully public — no navbar, no auth ── */}
          <Route path="/login"  element={<PublicOnly><Login /></PublicOnly>} />
          <Route path="/signup" element={<PublicOnly><Signup /></PublicOnly>} />
          {/* Open to everyone, including signed-in members who share the link. */}
          <Route path="/invitation" element={<InvitationRequest />} />
          {/* Not wrapped in RequireAuth — reached right after a Google
              sign-in that created a type-less account, with the fresh
              access_token already in localStorage but before the user
              is considered "logged in" anywhere else in the app. */}
          <Route path="/choose-type" element={<ChooseAccountType />} />
          <Route path="/about" element={<About />} />
          <Route path="/help" element={<Help />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/terms" element={<Terms />} />
          <Route path="/auth/callback" element={<AuthCallback />} />
          <Route path="/admin-1707" element={<AdminPage />} />
          {/* Public artwork check: NFC tap / surface scan, no login */}
          <Route path="/verify" element={<Verify />} />
          {/* Bank customer portal and sandbox bank console (talk to /api/v1) */}
          <Route path="/bank" element={<Bank />} />
          <Route path="/bank/console" element={<BankConsole />} />
          <Route path="/desk/*" element={<DeskApp />} />


          {/* ── Fullscreen, no navbar/footer ── */}
          <Route path="/moments" element={
            <Suspense fallback={<div style={{ background: '#000', height: '100vh' }} />}>
              <Moments />
            </Suspense>
          } />

          {/* ── Single layout for everything else. Public content routes and
               account-only routes live side by side here — auth is
               applied per-route below, not to the whole subtree. ── */}
          <Route path="/" element={<AppShell />}>
            {/* Home is gated again: logged-out visitors go to /login. */}
            <Route index element={
              <RequireAuth><Home /></RequireAuth>
            } />

            {/* Public — indexable content. No auth required to view. */}
            <Route path="gallery"              element={<Gallery />} />
            <Route path="artwork/:id"          element={<ArtworkDetail />} />
            {/* Provenance page shown after "Own" is clicked. Public on
                purpose: it is the case for owning the piece. Its button
                asks logged-out visitors to sign in before paying. */}
            <Route path="own/:type/:id"        element={<OwnPage />} />
            <Route path="artists"              element={<Artists />} />
            <Route path="profile/:username"    element={<ViewProfile />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />

          <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="collector/:username"  element={<CollectorProfile />} />
            {/* NOTE: this path was previously declared twice — once for
                CollectorProfile, once for ViewCollectorProfile. React Router
                only matches the first, so ViewCollectorProfile was already
                dead code. Confirm whether it's used anywhere else before
                removing the import for good. */}
            <Route path="search"               element={<Search />} />
            <Route path="pricing"              element={<PricingPage />} />

            {/* Account-only — gated per-route, not per-subtree. */}
            <Route path="notifications" element={
              <RequireAuth><Notifications onClose={() => window.history.back()} /></RequireAuth>
            } />
            <Route path="upload" element={
              <RequireAuth><UploadPage /></RequireAuth>
            } />
            <Route path="profile" element={
              <RequireAuth><Profile /></RequireAuth>
            } />
            <Route path="profile/edit" element={
              <RequireAuth><ProfileEdit /></RequireAuth>
            } />
             <Route path="/edit-post/:postId" element={
              <RequireAuth><EditPost /></RequireAuth>
            } />

            {/* Site-wide settings. Both paths render the same page —
                :tab just deep-links a section (/settings/privacy). */}
            <Route path="settings" element={
              <RequireAuth><Settings /></RequireAuth>
            } />
            <Route path="settings/:tab" element={
              <RequireAuth><Settings /></RequireAuth>
            } />

            <Route path="wallet" element={
              <RequireAuth><WalletDashboard /></RequireAuth>
            } />
            <Route path="wallet/send" element={
              <RequireAuth><SendInternal /></RequireAuth>
            } />
            <Route path="wallet/send-onchain" element={
              <RequireAuth><SendOnChain /></RequireAuth>
            } />
            <Route path="wallet/history" element={
              <RequireAuth><TransactionHistory /></RequireAuth>
            } />
            <Route path="wallet/cash-out" element={
              <RequireAuth><CashOut /></RequireAuth>
            } />
            <Route path="wallet/deposit" element={
              <RequireAuth><Deposit /></RequireAuth>
            } />

            <Route path="*" element={<NotFound />} />
          </Route>

        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}