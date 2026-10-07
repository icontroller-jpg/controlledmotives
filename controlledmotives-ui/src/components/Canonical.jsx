// src/components/Canonical.jsx
//
// Sets a per-route canonical URL and og:url. Render it ONCE inside your
// router layout (inside <BrowserRouter> and <HelmetProvider>), e.g.:
//
//   <HelmetProvider>
//     <BrowserRouter>
//       <Canonical />
//       <Routes>...</Routes>
//     </BrowserRouter>
//   </HelmetProvider>
//
// Query strings and hashes are intentionally dropped so URLs like
// /art/some-slug?ref=share canonicalize to /art/some-slug.
import { Helmet } from "react-helmet-async";
import { useLocation } from "react-router-dom";

const SITE_URL = "https://controlledmotives.com";

export default function Canonical() {
  const { pathname } = useLocation();
  const path = pathname === "/" ? "" : pathname.replace(/\/+$/, "");
  const url = `${SITE_URL}${path || "/"}`;

  return (
    <Helmet>
      <link rel="canonical" href={url} />
      <meta property="og:url" content={url} />
    </Helmet>
  );
}