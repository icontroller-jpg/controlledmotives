import { useState, useEffect, useRef, useCallback } from 'react';
import api from '../api';
import './StoriesViewer.css';

const CLIP_DURATION    = 15;
const DEFAULT_DURATION = 9000;
const INTRO_HOLD_MS    = 400;
// If a story's media hasn't loaded after this long (dead/expired link, slow
// network), skip to the next one instead of sitting on the spinner forever.
const MEDIA_STALL_MS   = 8000;

function MusicTag({ music, playing }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (music) {
      const t = setTimeout(() => setVisible(true), 120);
      return () => clearTimeout(t);
    }
    setVisible(false);
  }, [music]);

  if (!music) return null;

  return (
    <div className={`sv-music-tag${visible ? ' sv-music-tag--in' : ''}`}>
      <div className={`sv-music-tag-art${playing ? ' sv-music-tag-art--spin' : ''}`}>
        {music.music_art
          ? <img src={music.music_art} alt="" />
          : <span>♪</span>
        }
      </div>
      <div className="sv-music-tag-text">
        <span className="sv-music-tag-title">{music.music_title}</span>
        <span className="sv-music-tag-artist">{music.music_artist}</span>
      </div>
      <div className="sv-music-eq-mini">
        {[1, 2, 3].map(i => (
          <div
            key={i}
            className={`sv-eq-bar${playing ? ' sv-eq-bar--active' : ''}`}
            style={{ animationDelay: `${i * 0.13}s` }}
          />
        ))}
      </div>
    </div>
  );
}

function StoryMenu({ onDelete, onClose: pauseTimer, onOpen: resumeTimer }) {
  const [open, setOpen] = useState(false);
  const menuRef = useRef(null);

  const openMenu = (e) => {
    e.stopPropagation();
    pauseTimer();
    setOpen(true);
  };

  const closeMenu = () => {
    setOpen(false);
    resumeTimer();
  };

  useEffect(() => {
    if (!open) return;
    const handler = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) closeMenu();
    };
    document.addEventListener('mousedown', handler);
    document.addEventListener('touchstart', handler);
    return () => {
      document.removeEventListener('mousedown', handler);
      document.removeEventListener('touchstart', handler);
    };
  }, [open]); // eslint-disable-line

  const handleDelete = (e) => {
    e.stopPropagation();
    setOpen(false);
    onDelete();
  };

  return (
    <div
      className="sv-menu-wrap"
      ref={menuRef}
      onMouseDown={(e) => e.stopPropagation()}
      onTouchStart={(e) => e.stopPropagation()}
      onMouseUp={(e) => e.stopPropagation()}
      onTouchEnd={(e) => e.stopPropagation()}
    >
      <button className="sv-menu-btn" onClick={openMenu} aria-label="Story options">
        <span /><span /><span />
      </button>

      {open && (
        <div className="sv-menu-dropdown">
          <button
            className="sv-menu-item sv-menu-item--danger"
            onMouseDown={(e) => e.stopPropagation()}
            onClick={handleDelete}
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="3 6 5 6 21 6" />
              <path d="M19 6l-1 14H6L5 6" />
              <path d="M10 11v6M14 11v6" />
              <path d="M9 6V4h6v2" />
            </svg>
            Delete Story
          </button>
        </div>
      )}
    </div>
  );
}

// ─── Views pill is a button — clicking it opens the ViewersModal via the
// `onClick` handler passed down from StoryViewer. Event propagation is
// stopped on mousedown/touchstart/mouseup/touchend the same way
// StoryMenu's button does it, so a tap here doesn't also trigger the
// sv-overlay's pause/resume handlers or the tap-prev/tap-next zones.
function ViewsPill({ count, onClick }) {
  return (
    <button
      className="sv-views-pill"
      onClick={onClick}
      onMouseDown={(e) => e.stopPropagation()}
      onTouchStart={(e) => e.stopPropagation()}
      onMouseUp={(e) => e.stopPropagation()}
      onTouchEnd={(e) => e.stopPropagation()}
      aria-label="See viewers"
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M1 12S5 4 12 4s11 8 11 8-4 8-11 8S1 12 1 12z" />
        <circle cx="12" cy="12" r="3" />
        <circle cx="13.5" cy="10.5" r="0.8" fill="currentColor" stroke="none" />
      </svg>
      <span>{count ?? 0}</span>
    </button>
  );
}

// ─── ViewersModal ────────────────────────────────────────────────────────
// Bottom-sheet style modal listing who viewed a story. Fetches on mount
// via api.getStoryViewers(storyId) and re-fetches if storyId changes
// while open.
//
// Backdrop click closes; clicking inside the sheet does not (stopped via
// stopPropagation on the sheet itself). mousedown/touchstart are also
// stopped on the backdrop so this doesn't fight with the story viewer's
// own pause-on-press overlay handlers underneath it.
function ViewersModal({ storyId, onClose }) {
  const [viewers, setViewers] = useState(null); // null = loading
  const [error, setError]     = useState(null);

  useEffect(() => {
    let cancelled = false;
    setViewers(null);
    setError(null);

    api.getStoryViewers(storyId)
      .then((data) => { if (!cancelled) setViewers(data); })
      .catch((err) => {
        console.error('getStoryViewers failed:', err);
        if (!cancelled) setError('Could not load viewers.');
      });

    return () => { cancelled = true; };
  }, [storyId]);

  return (
    <div
      className="sv-viewers-backdrop"
      onMouseDown={(e) => e.stopPropagation()}
      onTouchStart={(e) => e.stopPropagation()}
      onClick={onClose}
    >
      <div className="sv-viewers-sheet" onClick={(e) => e.stopPropagation()}>
        <div className="sv-viewers-header">
          <span>Viewers</span>
          <button className="sv-viewers-close" onClick={onClose} aria-label="Close viewers">✕</button>
        </div>

        {error && <div className="sv-viewers-empty">{error}</div>}
        {!error && viewers === null && <div className="sv-viewers-empty">Loading…</div>}
        {!error && viewers?.length === 0 && <div className="sv-viewers-empty">No views yet.</div>}

        {!error && viewers?.length > 0 && (
          <ul className="sv-viewers-list">
            {viewers.map((v) => (
              <li key={v.id} className="sv-viewers-item">
                <div className="sv-viewers-avatar">
                  {v.profile_picture
                    ? <img src={v.profile_picture} alt="" />
                    : <span>{v.username.slice(0, 2).toUpperCase()}</span>}
                </div>
                <span className="sv-viewers-username">
                  {v.username}
                  {v.is_verified && (
                    <svg
                      className="sv-viewers-badge"
                      width="14" height="14" viewBox="0 0 24 24" fill="none"
                      aria-label="Verified"
                      role="img"
                    >
                      <title>Verified</title>
                      <path d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z"
                        stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                      <polyline points="9 12 11 14 15 10" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

// onFinished: called when the LAST story in `stories` ends naturally
//   (auto-advance timer elapsing, or tapping/pressing past it). This is
//   what lets the parent hop to the next person in the stories bar.
// onClose: the explicit exit — the "X" button and Escape — which should
//   fully close the viewer rather than advancing to anyone else.
//   Falls back to onClose if onFinished isn't provided.
// avatar: profile picture URL for the header; falls back to initials.
// trackViews: false for logged-out visitors, so no markStoryViewed call
//   is made (it needs a login and would fail on every story).
export default function StoryViewer({ stories, username, avatar, isOwn, trackViews = true, onClose, onFinished, onDelete, onViewed }) {
  const [index,        setIndex]        = useState(0);
  const [progress,     setProgress]     = useState(0);
  const [paused,       setPaused]       = useState(false);
  const [musicPlaying, setMusicPlaying] = useState(false);
  const [ready,        setReady]        = useState(false);
  const [live,         setLive]         = useState(false);
  const [viewersOpen,  setViewersOpen]  = useState(false);

  const intervalRef   = useRef(null);
  const introTimerRef = useRef(null);
  const startTimeRef  = useRef(null);
  const elapsedRef    = useRef(0);
  const audioRef      = useRef(null);
  const videoRef      = useRef(null);
  const viewedIdsRef  = useRef(new Set());
  const stallTimerRef = useRef(null);
  const readyRef      = useRef(false);
  const advanceRef    = useRef(() => {});

  // Local, per-story view counts. Starts empty and re-syncs from `stories`
  // whenever it changes, merging rather than overwriting so a just-recorded
  // optimistic bump (non-owner path below) isn't stomped back down by a
  // slower-to-arrive prop update.
  const [viewCounts, setViewCounts] = useState({});

  useEffect(() => {
    setViewCounts(prev => {
      const next = { ...prev };
      stories.forEach(s => {
        const serverCount = s.views_count ?? 0;
        if (next[s.id] === undefined || serverCount > next[s.id]) {
          next[s.id] = serverCount;
        }
      });
      return next;
    });
  }, [stories]);

  const onCloseRef = useRef(onClose);
  useEffect(() => { onCloseRef.current = onClose; }, [onClose]);

  const onFinishedRef = useRef(onFinished);
  useEffect(() => { onFinishedRef.current = onFinished; }, [onFinished]);

  const current = stories[index];
  const isVideo = current?.media_type === 'video';

  // Stories posted with the new composer carry a caption position
  // (fractions 0–1 of the story). Older stories don't, so they keep the
  // original bottom-row caption.
  const capPlaced =
    !!current?.caption && current.caption_x != null && current.caption_y != null;

  const storyDurationMs = (() => {
    const d = parseFloat(current?.story_duration);
    return d > 0 ? d * 1000 : DEFAULT_DURATION;
  })();

  const music = (!isVideo && current?.music_title) ? {
    music_title:  current.music_title,
    music_artist: current.music_artist,
    music_url:    current.music_url,
    music_art:    current.music_art,
    music_start:  parseFloat(current.music_start_time || 0),
  } : null;

  // ─── advance to next story ───────────────────────────────────────────────
  const advance = useCallback(() => {
    setIndex(prev => {
      const next = prev + 1;
      if (next >= stories.length) {
        // Last story in this person's set just ended — hand off to the
        // parent to move to the next person, rather than closing.
        setTimeout(() => (onFinishedRef.current || onCloseRef.current)(), 0);
        return prev;
      }
      return next;
    });
    setProgress(0);
    setReady(false);
    setLive(false);
    elapsedRef.current = 0;
  }, [stories]);

  useEffect(() => { advanceRef.current = advance; }, [advance]);
  useEffect(() => { readyRef.current = ready; }, [ready]);

  // ─── timer helpers ───────────────────────────────────────────────────────
  const startTimer = useCallback((durationMs) => {
    clearInterval(intervalRef.current);
    startTimeRef.current = Date.now();
    intervalRef.current  = setInterval(() => {
      const elapsed = elapsedRef.current + (Date.now() - startTimeRef.current);
      const pct     = (elapsed / durationMs) * 100;
      if (pct >= 100) {
        clearInterval(intervalRef.current);
        advance();
      } else {
        setProgress(pct);
      }
    }, 50);
  }, [advance]);

  const pauseTimer = useCallback(() => {
    // Only freeze the progress clock if it is actually running. Before the
    // story is live there is nothing to freeze, and clearing the intro
    // timer here used to strand the viewer on the spinner: a press during
    // loading cancelled the timer that starts playback, and resumeTimer
    // refuses to restart it until the story is live.
    if (live) {
      clearInterval(intervalRef.current);
      elapsedRef.current += Date.now() - (startTimeRef.current ?? Date.now());
    }
    setPaused(true);
    if (audioRef.current) { audioRef.current.pause(); setMusicPlaying(false); }
    if (videoRef.current) { videoRef.current.pause(); }
  }, [live]);

  const resumeTimer = useCallback(() => {
    if (!live) return;
    startTimeRef.current = Date.now();
    startTimer(storyDurationMs);
    setPaused(false);
    if (!isVideo && music?.music_url && audioRef.current) {
      audioRef.current.play().then(() => setMusicPlaying(true)).catch(() => {});
    }
    if (isVideo && videoRef.current) {
      videoRef.current.play().catch(() => {});
    }
  }, [live, startTimer, storyDurationMs, music, isVideo]);

  // ─── media-ready handler ─────────────────────────────────────────────────
  const handleMediaReady = useCallback(() => {
    if (ready) return;
    setReady(true);

    if (isVideo && videoRef.current) {
      videoRef.current.pause();
    }

    introTimerRef.current = setTimeout(() => {
      setLive(true);
      elapsedRef.current   = 0;
      startTimeRef.current = Date.now();

      startTimer(storyDurationMs);

      if (isVideo && videoRef.current) {
        videoRef.current.play().catch(() => {});
      }

      if (!isVideo && music?.music_url) {
        if (!audioRef.current) audioRef.current = new Audio();
        audioRef.current.src         = music.music_url;
        audioRef.current.currentTime = music.music_start;
        audioRef.current.play()
          .then(() => setMusicPlaying(true))
          .catch(() => setMusicPlaying(false));
      }

      // Mark story as viewed + notify parent — but never for the owner's
      // own story (opening your own story to check on it shouldn't count
      // as a "view" of it), and never for logged-out visitors, whose
      // request would be rejected.
      if (!isOwn && trackViews) {
        const storyId = stories[index]?.id;
        if (storyId && !viewedIdsRef.current.has(storyId)) {
          viewedIdsRef.current.add(storyId);
          api.markStoryViewed(storyId)
            .then((res) => {
              // Use the server's count if it sent one back; otherwise
              // optimistically bump by 1 so the pill still moves.
              const serverCount = res?.views_count ?? res?.view_count;
              setViewCounts(prev => ({
                ...prev,
                [storyId]: serverCount ?? (prev[storyId] ?? 0) + 1,
              }));
              onViewed?.(storyId, serverCount); // notify StoriesBar to update views_count & viewed_by_me
            })
            .catch((err) => {
              console.error('markStoryViewed failed:', err);
              // Request failed — don't touch the local count, and don't
              // tell the parent a view happened that the server doesn't
              // know about.
              viewedIdsRef.current.delete(storyId);
            });
        }
      }
    }, INTRO_HOLD_MS);
  }, [ready, isVideo, music, storyDurationMs, startTimer, stories, index, onViewed, isOwn, trackViews]);

  // ─── reset on story index change ─────────────────────────────────────────
  useEffect(() => {
    setReady(false);
    setLive(false);
    setProgress(0);
    elapsedRef.current = 0;
    clearInterval(intervalRef.current);
    clearTimeout(introTimerRef.current);
    clearTimeout(stallTimerRef.current);
    // Close the viewers sheet on navigation — otherwise it would keep
    // showing viewer data for whichever story was current when it was
    // opened, silently stale against the new `current` story.
    setViewersOpen(false);
    // Watchdog: media that never loads (and never errors) must not trap
    // the viewer on the spinner.
    stallTimerRef.current = setTimeout(() => {
      if (!readyRef.current) advanceRef.current();
    }, MEDIA_STALL_MS);
    return () => {
      clearInterval(intervalRef.current);
      clearTimeout(introTimerRef.current);
      clearTimeout(stallTimerRef.current);
    };
  }, [index]);

  // ─── music clip-end enforcement ──────────────────────────────────────────
  useEffect(() => {
    if (!audioRef.current) audioRef.current = new Audio();
    const audio = audioRef.current;

    if (!isVideo && current?.music_url) {
      const stopAt   = parseFloat(current.music_start_time || 0) + CLIP_DURATION;
      const checkEnd = setInterval(() => {
        if (!audioRef.current) { clearInterval(checkEnd); return; }
        if (audioRef.current.currentTime >= stopAt) {
          audioRef.current.pause();
          setMusicPlaying(false);
          clearInterval(checkEnd);
        }
      }, 200);
      return () => { clearInterval(checkEnd); audio.pause(); setMusicPlaying(false); };
    } else {
      audio.pause();
      setMusicPlaying(false);
    }
  }, [index, isVideo]); // eslint-disable-line

  // ─── keyboard navigation ─────────────────────────────────────────────────
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'ArrowRight') advance();
      if (e.key === 'ArrowLeft')  setIndex(i => Math.max(0, i - 1));
      if (e.key === 'Escape') {
        // Escape closes the viewers sheet first if it's open, otherwise
        // closes the whole story viewer.
        if (viewersOpen) {
          setViewersOpen(false);
          resumeTimer();
        } else {
          onCloseRef.current();
        }
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [advance, viewersOpen, resumeTimer]);

  // ─── cleanup on unmount ──────────────────────────────────────────────────
  useEffect(() => () => { audioRef.current?.pause(); }, []);

  // ─── lock background scroll while the viewer is open ────────────────────
  // Restore whatever overflow value was set before mounting, rather than
  // blindly clearing it.
  useEffect(() => {
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = prevOverflow; };
  }, []);

  // ─── delete handler ──────────────────────────────────────────────────────
  const handleDelete = useCallback(async () => {
    if (!current) return;
    const storyId = current.id;

    if (stories.length === 1) {
      // Deleting your only story counts as "finished" this entry, not an
      // explicit close — so the bar can hop onward like a normal last story.
      setTimeout(() => (onFinishedRef.current || onCloseRef.current)(), 0);
    } else {
      const nextIndex = index < stories.length - 1 ? index : index - 1;
      setIndex(nextIndex);
      setProgress(0);
      setReady(false);
      setLive(false);
      elapsedRef.current = 0;
    }
    onDelete?.(storyId);

    try {
      await api.deleteStory(storyId);
    } catch (err) {
      console.error('Delete story error:', err);
    }
  }, [current, stories.length, index, onDelete]);

  // ─── viewers pill handlers ────────────────────────────────────────────────
  const openViewers = (e) => {
    e.stopPropagation();
    pauseTimer();
    setViewersOpen(true);
  };

  const closeViewers = () => {
    setViewersOpen(false);
    resumeTimer();
  };

  // ─── render ──────────────────────────────────────────────────────────────
  const showSpinner = !ready || !live;

  return (
    <div className="sv-scene">
      <div className="sv-phone">
        <div className="sv-notch" />
        <div
          className="sv-overlay"
          onMouseDown={pauseTimer}
          onMouseUp={resumeTimer}
          onTouchStart={pauseTimer}
          onTouchEnd={resumeTimer}
        >
          <div className="sv-progress-row">
            {stories.map((s, i) => (
              <div key={s.id} className="sv-progress-track">
                <div className="sv-progress-fill" style={{
                  width: i < index ? '100%' : i === index ? `${progress}%` : '0%',
                }} />
              </div>
            ))}
          </div>

          <div className="sv-header">
            <div className="sv-user">
              <div className="sv-avatar">
                {avatar
                  ? <img
                      src={avatar}
                      alt=""
                      style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }}
                    />
                  : username.slice(0, 2).toUpperCase()}
              </div>
              <div className="sv-user-info">
                <div className="sv-user-top">
                  <span className="sv-username">{username}</span>
                  <span className="sv-time">{current && formatTimeAgo(current.created_at)}</span>
                </div>
              </div>
            </div>

            <div className="sv-header-actions">
              {/* Delete menu only shown for your own stories */}
              {isOwn && (
                <StoryMenu
                  onDelete={handleDelete}
                  onClose={pauseTimer}
                  onOpen={resumeTimer}
                />
              )}
              <button
                className="sv-close"
                onClick={() => onCloseRef.current()}
                onMouseDown={(e) => e.stopPropagation()}
                onTouchStart={(e) => e.stopPropagation()}
                onTouchEnd={(e) => e.stopPropagation()}
                aria-label="Close"
              >✕</button>
            </div>
          </div>

          <div className="sv-media-wrap">
            {/* Blurred copy of the photo fills the 9:16 frame behind the
                (uncropped) image, same as in the composer. */}
            {!isVideo && current?.media_url && (
              <div
                className="sv-media-fill"
                style={{ backgroundImage: `url(${current.media_url})` }}
              />
            )}
            {isVideo ? (
              <video
                key={current.id}
                ref={videoRef}
                src={current.media_url}
                className="sv-media"
                playsInline
                onCanPlay={handleMediaReady}
                onError={advance}
                onEnded={advance}
              />
            ) : (
              <img
                key={current?.id}
                src={current?.media_url}
                alt=""
                className="sv-media"
                onLoad={handleMediaReady}
                onError={advance}
              />
            )}
          </div>

          {showSpinner && (
            <div style={{
              position: 'absolute', inset: 0, display: 'flex',
              alignItems: 'center', justifyContent: 'center', zIndex: 20,
              // Never swallow taps: this layer covers the whole frame and
              // used to sit on top of the prev/next zones while loading.
              pointerEvents: 'none',
            }}>
              <div style={{
                width: 28, height: 28, borderRadius: '50%',
                border: '2px solid rgba(255,255,255,0.2)',
                borderTopColor: '#fff',
                animation: 'spin 0.8s linear infinite',
              }} />
            </div>
          )}

          <div className="sv-bottom-row">
            {/* Legacy bottom caption — only for stories with no saved position */}
            {current?.caption && !capPlaced && (
              <div className="sv-caption">{current.caption}</div>
            )}
            {/* Views pill only shown for your own stories — tapping it
                opens the ViewersModal below */}
            {isOwn && (
              <ViewsPill
                count={viewCounts[current?.id] ?? current?.views_count}
                onClick={openViewers}
              />
            )}
            {/* Music tag only shown for non-video stories */}
            <MusicTag music={music} playing={musicPlaying} />
          </div>

          {/* Caption at the position the author chose in the composer */}
          {capPlaced && (
            <div
              className="sv-caption-placed"
              style={{
                left: `${current.caption_x * 100}%`,
                top:  `${current.caption_y * 100}%`,
              }}
            >
              {current.caption}
            </div>
          )}

          <div className="sv-tap-prev" onClick={() => setIndex(i => Math.max(0, i - 1))} />
          <div className="sv-tap-next" onClick={advance} />

          {/* Viewers bottom sheet — only reachable via the owner-only pill
              above, but gated again here on isOwn as defense in depth. */}
          {isOwn && viewersOpen && current && (
            <ViewersModal storyId={current.id} onClose={closeViewers} />
          )}
        </div>
      </div>
    </div>
  );
}

function formatTimeAgo(isoString) {
  if (!isoString) return '';
  const diff = (Date.now() - new Date(isoString).getTime()) / 1000;
  if (diff < 60)   return `${Math.floor(diff)}s`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m`;
  return `${Math.floor(diff / 3600)}h`;
}