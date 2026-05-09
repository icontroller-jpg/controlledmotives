import { useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import "./CollectorProfile.css";

// ── Helpers ────────────────────────────────────────────────────
function initials(name = "") {
  return name
    .split(" ")
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

function formatPrice(price) {
  if (!price) return null;
  return `$${parseFloat(price).toLocaleString("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  })}`;
}

function formatDate(dateStr) {
  if (!dateStr) return "—";
  return new Date(dateStr).toLocaleDateString("en-US", {
    month: "long",
    year:  "numeric",
  });
}

// ── Icons ──────────────────────────────────────────────────────
function VerifiedIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M9 12l2 2 4-4" />
      <path d="M12 2a10 10 0 1 0 0 20A10 10 0 0 0 12 2z" />
    </svg>
  );
}

function CertificateIcon() {
  return (
    <svg className="cp-cert-icon" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="8" r="6" />
      <path d="M8.21 13.89L7 23l5-3 5 3-1.21-9.12" />
    </svg>
  );
}

// ── Artwork card ───────────────────────────────────────────────
function ArtworkCard({ post }) {
  const [loaded, setLoaded] = useState(false);
  const image = post.images?.[0]?.image_url ?? post.image_url ?? null;
  const placeholderNum = String(post.id).padStart(3, "0");

  return (
    <div className="cp-card">
      {image ? (
        <img
          src={image}
          alt={post.title}
          className="cp-card-img"
          onLoad={() => setLoaded(true)}
          style={{ opacity: loaded ? 1 : 0, transition: "opacity 0.4s ease" }}
        />
      ) : (
        <div className="cp-card-placeholder">
          <span>no. {placeholderNum}</span>
        </div>
      )}

      <span className="cp-owned-tag">Owned</span>

      <div className="cp-card-info">
        <p className="cp-card-artist">
          {post.user?.first_name || post.user?.username || "Artist"}
        </p>
        <p className="cp-card-title">{post.title || "Untitled"}</p>
        <div className="cp-card-footer">
          <span className="cp-card-price">
            {formatPrice(post.price) ?? "—"}
          </span>
          <span className="cp-card-dot" />
        </div>
      </div>
    </div>
  );
}

// ── Following item ─────────────────────────────────────────────
function FollowingItem({ artist }) {
  const name =
    artist.user?.first_name ||
    artist.user?.username    ||
    artist.username          ||
    "Artist";

  return (
    <div className="cp-following-item">
      <div className="cp-following-avatar">
        {artist.profile_picture
          ? <img src={artist.profile_picture} alt={name} />
          : initials(name)
        }
      </div>
      <p className="cp-following-name">{name}</p>
      <p className="cp-following-cat">{artist.category || "Artist"}</p>
    </div>
  );
}

// ── Loading skeleton ───────────────────────────────────────────
function LoadingSkeleton() {
  return (
    <div className="cp-root cp-root--loading">
      <header className="cp-header">
        <span className="cp-wordmark">Controlled Motives</span>
        <span className="cp-verified-badge">
          <VerifiedIcon /> Verified Collector
        </span>
      </header>
      <div className="cp-hero">
        <div className="cp-avatar cp-skeleton" style={{ border: "none" }} />
        <div className="cp-hero-text">
          <div className="cp-skeleton cp-skeleton-name" />
          <div className="cp-skeleton cp-skeleton-meta" />
        </div>
      </div>
    </div>
  );
}

// ── Main ───────────────────────────────────────────────────────
export default function CollectorProfile() {
  const { username } = useParams();
  const navigate     = useNavigate();

  const [profile,    setProfile]    = useState(null);
  const [collection, setCollection] = useState([]);
  const [following,  setFollowing]  = useState([]);
  const [loading,    setLoading]    = useState(true);
  const [error,      setError]      = useState(null);

  const API = import.meta.env.VITE_API_URL ?? "";

  useEffect(() => {
    if (!username) return;

    const token   = localStorage.getItem("access_token");
    const headers = token ? { Authorization: `Bearer ${token}` } : {};

    setLoading(true);
    setError(null);

    fetch(`${API}/api/collector/${username}/`, { headers })
      .then((r) => {
        if (!r.ok) throw new Error("Collector not found");
        return r.json();
      })
      .then((data) => {
        setProfile(data);
        setCollection(data.collection       ?? []);
        setFollowing(data.following_artists ?? []);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [username, API]);

  function handleShare() {
    const url = `${window.location.origin}/collector/${username}`;
    navigator.clipboard
      .writeText(url)
      .then(() => alert("Collector link copied."))
      .catch(() => {});
  }

  // ── Computed ─────────────────────────────────────────────────
  const totalInvested = collection.reduce(
    (sum, p) => sum + (parseFloat(p.price) || 0),
    0
  );

  const firstAcquisition =
    collection.length > 0
      ? collection.reduce((earliest, p) =>
          new Date(p.mint_date) < new Date(earliest.mint_date) ? p : earliest
        ).mint_date
      : null;

  // ── States ───────────────────────────────────────────────────
  if (loading) return <LoadingSkeleton />;

  if (error) {
    return (
      <div className="cp-root">
        <header className="cp-header">
          <span className="cp-wordmark">Controlled Motives</span>
        </header>
        <div className="cp-empty">
          {error === "Collector not found"
            ? "This collector profile doesn't exist."
            : "Something went wrong. Please try again."}
        </div>
      </div>
    );
  }

  const displayName =
    profile?.username
      ? profile.username.charAt(0).toUpperCase() + profile.username.slice(1)
      : username;

  const avatarInitials = initials(
    profile?.first_name && profile?.last_name
      ? `${profile.first_name} ${profile.last_name}`
      : displayName
  );

  const profilePicture = profile?.profile_picture ?? null;
  const memberSince    = formatDate(profile?.date_joined);
  const collectorUrl   = `controlledmotives.com/collector/${username}`;

  return (
    <main className="cp-root" aria-label="Collector profile">

      {/* ── Header ────────────────────────────────────────────── */}
      <header className="cp-header">
        <span className="cp-wordmark">Controlled Motives</span>
        <span className="cp-verified-badge">
          <VerifiedIcon />
          Verified Collector
        </span>
      </header>

      {/* ── Owner controls ────────────────────────────────────── */}
      <div className="cp-owner-bar">
        <Link to="/profile/edit" className="cp-btn cp-btn--ghost">
          Edit Profile
        </Link>
        <button className="cp-btn" onClick={handleShare}>
          Share Collection
        </button>
      </div>

      {/* ── Hero ──────────────────────────────────────────────── */}
      <section className="cp-hero">
        <div className="cp-avatar">
          {profilePicture
            ? <img src={profilePicture} alt={displayName} />
            : avatarInitials
          }
        </div>

        <div className="cp-hero-text">
          <p className="cp-collector-label">Collector</p>
          <h1 className="cp-name">{displayName}</h1>
          <p className="cp-meta">
            {collectorUrl}&ensp;·&ensp;Member since {memberSince}
          </p>
        </div>
      </section>

      {/* ── Stats ─────────────────────────────────────────────── */}
      <div className="cp-stats" role="list" aria-label="Collection statistics">
        <div className="cp-stat" role="listitem">
          <p className="cp-stat-label">Works Owned</p>
          <p className="cp-stat-value">{collection.length}</p>
        </div>
        <div className="cp-stat" role="listitem">
          <p className="cp-stat-label">Artists Followed</p>
          <p className="cp-stat-value">
            {profile?.following_count ?? following.length}
          </p>
        </div>
        <div className="cp-stat" role="listitem">
          <p className="cp-stat-label">Total Invested</p>
          <p className="cp-stat-value">
            {totalInvested > 0 ? formatPrice(totalInvested) : "—"}
          </p>
        </div>
        <div className="cp-stat" role="listitem">
          <p className="cp-stat-label">First Acquisition</p>
          <p className="cp-stat-value cp-stat-value--sm">
            {firstAcquisition ? formatDate(firstAcquisition) : "—"}
          </p>
        </div>
      </div>

      {/* ── Collection ────────────────────────────────────────── */}
      <div className="cp-section-header">
        <span className="cp-section-title">The Collection</span>
        <span className="cp-section-sub">{collection.length} works</span>
      </div>

      {collection.length === 0 ? (
        <div className="cp-empty">No works acquired yet.</div>
      ) : (
        <div className="cp-grid" role="list" aria-label="Owned artworks">
          {collection.map((post) => (
            <div
              key={post.id}
              role="listitem"
              onClick={() => navigate(`/post/${post.id}`)}
            >
              <ArtworkCard post={post} />
            </div>
          ))}
        </div>
      )}

      {/* ── Following ─────────────────────────────────────────── */}
      {following.length > 0 && (
        <>
          <div className="cp-divider" style={{ marginTop: 48 }} />

          <div className="cp-section-header">
            <span className="cp-section-title">Following</span>
            <span className="cp-section-sub">
              {profile?.following_count ?? following.length} artists
            </span>
          </div>

          <div className="cp-following">
            <div className="cp-following-list" role="list" aria-label="Followed artists">
              {following.map((artist, i) => (
                <div
                  key={artist.id ?? i}
                  role="listitem"
                  onClick={() =>
                    navigate(`/profile/${artist.user?.username ?? artist.username}`)
                  }
                >
                  <FollowingItem artist={artist} />
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      {/* ── Certificate ───────────────────────────────────────── */}
      <div className="cp-certificate" role="note" aria-label="Collector certificate">
        <CertificateIcon />
        <div className="cp-cert-text">
          <p className="cp-cert-title">Collector Certificate</p>
          <p className="cp-cert-body">
            This profile is verified by Controlled Motives. Every acquisition
            is recorded on-chain and attributed to this collector permanently.
          </p>
        </div>
      </div>

      {/* ── Footer ────────────────────────────────────────────── */}
      <footer className="cp-footer">
        <button
          className="cp-footer-link"
          onClick={() =>
            collection[0]?.transaction_id &&
            window.open(
              `https://etherscan.io/tx/${collection[0].transaction_id}`,
              "_blank"
            )
          }
          aria-label="View on blockchain"
        >
          View on blockchain →
        </button>

        <button className="cp-share-btn" onClick={handleShare} aria-label="Share collection">
          Share Collection
        </button>
      </footer>

    </main>
  );
}