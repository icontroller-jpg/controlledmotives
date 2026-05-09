import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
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

// ── Artwork card (public — no price shown) ─────────────────────
function ArtworkCard({ post, onClick }) {
  const [loaded, setLoaded] = useState(false);
  const image = post.images?.[0]?.image_url ?? post.image_url ?? null;
  const placeholderNum = String(post.id).padStart(3, "0");

  return (
    <div className="cp-card" onClick={onClick}>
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

      {/* Public view: no "Owned" tag, no price — just title on hover */}
      <div className="cp-card-info">
        <p className="cp-card-artist">
          {post.user?.first_name || post.user?.username || "Artist"}
        </p>
        <p className="cp-card-title">{post.title || "Untitled"}</p>
        <div className="cp-card-footer">
          <span className="cp-card-price">{formatDate(post.mint_date)}</span>
        </div>
      </div>
    </div>
  );
}

// ── Following item ─────────────────────────────────────────────
function FollowingItem({ artist, onClick }) {
  const name =
    artist.user?.first_name ||
    artist.user?.username    ||
    artist.username          ||
    "Artist";

  return (
    <div className="cp-following-item" onClick={onClick}>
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
export default function ViewCollectorProfile() {
  const { username } = useParams();
  const navigate     = useNavigate();

  const [profile,    setProfile]    = useState(null);
  const [collection, setCollection] = useState([]);
  const [following,  setFollowing]  = useState([]);
  const [loading,    setLoading]    = useState(true);
  const [error,      setError]      = useState(null);
  const [copied,     setCopied]     = useState(false);

  const API = import.meta.env.VITE_API_URL ?? "";

  useEffect(() => {
    if (!username) return;

    // Public view — no auth header
    setLoading(true);
    setError(null);

    fetch(`${API}/api/collector/${username}/public/`)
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
      .then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      })
      .catch(() => {});
  }

  // ── Computed ─────────────────────────────────────────────────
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
    <main className="cp-root" aria-label={`${displayName}'s collector profile`}>

      {/* ── Header ────────────────────────────────────────────── */}
      <header className="cp-header">
        <span className="cp-wordmark">Controlled Motives</span>
        <span className="cp-verified-badge">
          <VerifiedIcon />
          Verified Collector
        </span>
      </header>

      {/* ── Public notice ─────────────────────────────────────── */}
      <p className="cp-public-notice">Public collection</p>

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

      {/* ── Stats — total invested intentionally hidden publicly ─ */}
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
          <p className="cp-stat-label">Collecting Since</p>
          <p className="cp-stat-value cp-stat-value--sm">
            {firstAcquisition ? formatDate(firstAcquisition) : "—"}
          </p>
        </div>
        <div className="cp-stat" role="listitem">
          <p className="cp-stat-label">Member Since</p>
          <p className="cp-stat-value cp-stat-value--sm">{memberSince}</p>
        </div>
      </div>

      {/* ── Collection ────────────────────────────────────────── */}
      <div className="cp-section-header">
        <span className="cp-section-title">The Collection</span>
        <span className="cp-section-sub">{collection.length} works</span>
      </div>

      {collection.length === 0 ? (
        <div className="cp-empty">No works in this collection yet.</div>
      ) : (
        <div className="cp-grid" role="list" aria-label="Owned artworks">
          {collection.map((post) => (
            <div key={post.id} role="listitem">
              <ArtworkCard
                post={post}
                onClick={() => navigate(`/post/${post.id}`)}
              />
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
            <div
              className="cp-following-list"
              role="list"
              aria-label="Followed artists"
            >
              {following.map((artist, i) => (
                <div key={artist.id ?? i} role="listitem">
                  <FollowingItem
                    artist={artist}
                    onClick={() =>
                      navigate(
                        `/profile/${artist.user?.username ?? artist.username}`
                      )
                    }
                  />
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

      {/* ── Footer — no edit link, share only ─────────────────── */}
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

        <button
          className="cp-share-btn"
          onClick={handleShare}
          aria-label="Share this collection"
        >
          {copied ? "Link Copied" : "Share Collection"}
        </button>
      </footer>

    </main>
  );
}