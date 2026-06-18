import { BrowserRouter, Routes, Route, useLocation, Outlet, Navigate } from 'react-router-dom';
import { lazy, Suspense, useEffect, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import Home from './pages/Home';
import Gallery from './pages/Gallery';
import ArtworkDetail from './pages/ArtworkDetail';
import Artists from './pages/Artists';
import Profile from './pages/Profile';
import Login from './pages/Login';
import Signup from './pages/Signup';
import UploadPage from './pages/UploadPage';
import Notifications from './pages/Notifications';
import ProfileEdit from './components/ProfileEdit';
import ViewProfile from './pages/ViewProfile';
import PricingPage from './pages/PricingPage';
import CollectorProfile from './pages/CollectorProfile';
import ViewCollectorProfile from './pages/ViewCollectorProfile';
import Search from './pages/Search';
import Terms from './components/Terms';
import Help from './components/Help';
import About from './components/About';
import Privacy from './components/Privacy';

import SplashScreen from './components/SplashScreen';
import './index.css';
import AuthCallback from "./components/AuthCallback";
import WalletDashboard    from './pages/WalletDashboard';
import CashOut            from './pages/CashOut';
import Deposit            from './pages/Deposit';
import SendInternal       from './pages/SendInternal';
import SendOnChain        from './pages/SendOnChain';
import TransactionHistory from './pages/TransactionHistory';
import CompleteProfile from './pages/CompleteProfile';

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

function RequireAuth() {
  return isLoggedIn() ? <Outlet /> : <Navigate to="/login" replace />;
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
        <Routes>

          {/* ── Fully public — no navbar, no auth ── */}
          <Route path="/login"  element={<PublicOnly><Login /></PublicOnly>} />
          <Route path="/signup" element={<PublicOnly><Signup /></PublicOnly>} />
          <Route path="/about" element={<PublicOnly><About /></PublicOnly>} />
          <Route path="/help" element={<PublicOnly><Help /></PublicOnly>} />
          <Route path="/privacy" element={<PublicOnly><Privacy /></PublicOnly>} />
          <Route path="/terms" element={<PublicOnly><Terms /></PublicOnly>} />
          <Route path="/auth/callback" element={<AuthCallback />} />
          <Route path="/complete-profile" element={<CompleteProfile />} />

          {/* ── Fullscreen, no navbar/footer ── */}
          <Route path="/moments" element={
            <Suspense fallback={<div style={{ background: '#000', height: '100vh' }} />}>
              <Moments />
            </Suspense>
          } />

          {/* ── All app routes require auth ── */}
          <Route element={<RequireAuth />}>
            <Route path="/" element={<AppShell />}>
              <Route index element={<Home />} />
              <Route path="gallery"              element={<Gallery />} />
              <Route path="artwork/:id"          element={<ArtworkDetail />} />
              <Route path="artists"              element={<Artists />} />
              <Route path="notifications"        element={<Notifications onClose={() => window.history.back()} />} />
              <Route path="upload"               element={<UploadPage />} />
              <Route path="profile"              element={<Profile />} />
              <Route path="profile/edit"         element={<ProfileEdit />} />
              <Route path="profile/:username"    element={<ViewProfile />} />
              <Route path="collector/:username"  element={<CollectorProfile />} />
              <Route path="collector/:username"  element={<ViewCollectorProfile />} />
              <Route path="pricing"              element={<PricingPage />} />
              <Route path="search"               element={<Search />} />
              <Route path="wallet"               element={<WalletDashboard />} />
              <Route path="wallet/send"          element={<SendInternal />} />
              <Route path="wallet/send-onchain"  element={<SendOnChain />} />
              <Route path="wallet/history"       element={<TransactionHistory />} />
              <Route path="wallet/cash-out"      element={<CashOut />} />
              <Route path="wallet/deposit"       element={<Deposit />} />
              <Route path="*"                    element={<NotFound />} />
            </Route>
          </Route>

        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}