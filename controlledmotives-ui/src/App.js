import { HashRouter, Routes, Route, useLocation, Outlet, Navigate, lazy, Suspense } from 'react-router-dom';
import { useEffect } from 'react';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import Home from './pages/Home';
import Gallery from './pages/Gallery';
import ArtworkDetail from './pages/ArtworkDetail';
import Artists from './pages/Artists';
import Profile from './pages/Profile';
import CashOut from './pages/CashOut';
import Login from './pages/Login';
import ProfileEdit from './components/ProfileEdit';
import './index.css';

const Moments = lazy(() => import('./pages/Moments'));

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}

function RequireAuth() {
  const token = localStorage.getItem('access_token');
  return token ? <Outlet /> : <Navigate to="/login" replace />;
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
  return (
    <HashRouter>
      <Routes>
        <Route path="/login" element={<Login />} />

        {/* Moments — fullscreen, no navbar/footer */}
        <Route path="/moments" element={
          <Suspense fallback={<div style={{background:'#000',height:'100vh'}} />}>
            <Moments />
          </Suspense>
        } />

        <Route path="/" element={<AppShell />}>
          <Route index element={<Home />} />
          <Route path="gallery" element={<Gallery />} />
          <Route path="artwork/:id" element={<ArtworkDetail />} />
          <Route path="artists" element={<Artists />} />



          <Route element={<RequireAuth />}>
            <Route path="profile" element={<Profile />} />
            <Route path="/profile/edit" element={<ProfileEdit />} />
            <Route path="/wallet/cash-out" element={<CashOut />} />
          </Route>

          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </HashRouter>
  );
}