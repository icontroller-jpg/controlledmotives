import { useState, useEffect, useCallback, useRef } from 'react';
import { api } from '../api';
import { snapshotUrl } from '../lib/backupFetch';
import StoryViewer from './StoriesViewer';
import StoryUpload from './StoriesUpload';
import './StoriesBar.css';

const MAX_RETRIES = 4;
const RETRY_DELAY_MS = 3000;

// Where logged-out visitors are sent after they finish watching the last
// story. Change this if your login route is different.
const LOGIN_PATH = '/login';

// ─── Public, edge-cached feed ────────────────────────────────────────────
// GET /api/stories/public/ is identical for every visitor (no login, no
// per-user fields), so Cloudflare can serve it without waking the Render
// backend. It is fetched in parallel with the normal personalised feed:
// whichever arrives first paints the bar, and the personalised feed
// replaces it as soon as it lands. Adjust the path if your urls.py
// mounts the view somewhere else, or set VITE_PUBLIC_STORY_FEED_URL.
const PUBLIC_FEED_URL =
  import.meta.env.VITE_PUBLIC_STORY_FEED_URL ||
  'https://api.controlledmotives.com/api/stories/public/';
const PUBLIC_FETCH_TIMEOUT_MS = 150000;  // a cold Render start can take minutes

// Permanent backup copy on Cloudinary, refreshed every ~10 min by the
// snapshot-api GitHub workflow. Painted while the live feed is still waking up.
const SNAPSHOT_URL = snapshotUrl('stories');
const SNAPSHOT_TIMEOUT_MS = 8000;

// ─── Saved copy of the last public feed ──────────────────────────────────
// Only the PUBLIC feed is saved — never the personalised one — so a shared
// computer can't show the previous person's "your story" / seen state.
const SAVED_FEED_KEY = 'cm_story_feed_public_v1';
// Media/avatar URLs in the feed are signed Backblaze links that expire after
// 1 hour (X-Amz-Expires=3600), so a saved copy must be well under that or it
// would paint broken images. 20 minutes leaves a safe margin. (If you later
// make the bucket public and the URLs stop expiring, this can go back up.)
const SAVED_FEED_MAX_AGE_MS = 20 * 60 * 1000;
// Once media URLs are permanent Cloudinary links (no X-Amz-* signature) a saved
// copy never goes stale-broken, so it may be kept much longer.
const PERMANENT_FEED_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
const hasExpiringUrls = (feed) => JSON.stringify(feed).includes('X-Amz-');

// If nothing (saved copy, public feed or personal feed) has painted the bar
// after this long, the row is hidden instead of showing skeletons forever.
// It appears on its own as soon as data arrives.
const PAINT_TIMEOUT_MS = 3000;

function readSavedFeed() {
  try {
    const raw = localStorage.getItem(SAVED_FEED_KEY);
    if (!raw) return null;
    const { t, feed } = JSON.parse(raw);
    if (!Array.isArray(feed) || feed.length === 0) return null;
    const maxAge = hasExpiringUrls(feed) ? SAVED_FEED_MAX_AGE_MS : PERMANENT_FEED_MAX_AGE_MS;
    if (Date.now() - t > maxAge) return null;
    return feed;
  } catch {
    return null;
  }
}

function writeSavedFeed(feed) {
  try {
    localStorage.setItem(SAVED_FEED_KEY, JSON.stringify({ t: Date.now(), feed }));
  } catch {
    /* storage full or blocked (private mode) — the saved copy is optional */
  }
}

// Errors that mean "not logged in" rather than "backend is slow/asleep".
const isAuthError = (err) =>
  /session|expired|authenticat|credentials|unauthor|\b40[13]\b/i.test(err?.message || '');

function StoriesBarSkeleton() {
  return (
    <div className="stories-bar">
      <div className="stories-scroll">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="story-skeleton">
            <div className="story-skeleton__ring" />
            <div className="story-skeleton__label" />
          </div>
        ))}
      </div>
    </div>
  );
}

export default function StoriesBar() {
  // Lazy init so localStorage is read once, and the bar can paint on the
  // very first render when a saved copy exists.
  const [saved] = useState(readSavedFeed);

  const [feed,      setFeed]      = useState(saved || []);
  const [meId,      setMeId]      = useState(null);
  const [loading,   setLoading]   = useState(!saved);
  const [uploading, setUploading] = useState(false);

  // 'pending'     — the personalised feed hasn't answered yet.
  // 'in'          — logged in.
  // 'out'         — the server said we're not logged in. Only this state
  //                 sends the visitor to the login page after the last story.
  // 'unreachable' — the personal feed never answered (backend asleep/down).
  //                 We can't tell if they're logged in, so no redirect.
  // 'out' and 'unreachable' are both read-only: no upload buttons, and no
  // view-tracking calls that would fail.
  const [authState, setAuthState] = useState('pending');
  const readOnly = authState === 'out' || authState === 'unreachable';
  const [gaveUp,    setGaveUp]    = useState(false);

  const scrollRef    = useRef(null);   // the horizontal story row
  const retryCount   = useRef(0);
  const retryTimer   = useRef(null);
  const authedLoaded = useRef(false);

  // Index into `allEntries` (see below) of the story group currently
  // open in the viewer, or null when the viewer is closed. Tracking an
  // index — rather than a snapshot of the clicked entry — is what lets
  // "finished last story" advance to whichever entry comes next in the
  // bar, instead of only ever being able to close.
  const [viewIndex, setViewIndex] = useState(null);

  // Personalised feed (needs login). Same retry behaviour as before, but a
  // login error now ends immediately instead of retrying 4 times.
  const loadFeed = useCallback(() => {
    api.getStoryFeed()
      .then(data => {
        retryCount.current = 0;
        authedLoaded.current = true;
        setAuthState('in');
        setMeId(data.me != null ? Number(data.me) : null);
        setFeed(Array.isArray(data.feed) ? data.feed : []);
        setLoading(false);
      })
      .catch(err => {
        console.warn('StoriesBar fetch failed:', err.message);
        if (isAuthError(err)) {
          setAuthState('out');
          setLoading(false);
          return;
        }
        if (retryCount.current >= MAX_RETRIES) {
          setAuthState('unreachable');
          setLoading(false);
          return;
        }
        retryCount.current += 1;
        retryTimer.current = setTimeout(loadFeed, RETRY_DELAY_MS);
      });
  }, []);

  // Public feed (no login, edge-cached). Never overwrites the personalised
  // feed once that has arrived. Returns a cleanup function.
  const loadPublicFeed = useCallback(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), PUBLIC_FETCH_TIMEOUT_MS);
    let liveArrived = false;

    // Backup snapshot (CDN, works even when the backend is cold). Ignored if the
    // live/personal feed already landed, or if its media links would be expired.
    const snapCtrl = new AbortController();
    const snapTimer = setTimeout(() => snapCtrl.abort(), SNAPSHOT_TIMEOUT_MS);
    fetch(SNAPSHOT_URL, { credentials: 'omit', signal: snapCtrl.signal })
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(data => {
        const list = Array.isArray(data.feed) ? data.feed : [];
        if (liveArrived || authedLoaded.current || list.length === 0 || hasExpiringUrls(list)) return;
        writeSavedFeed(list);
        setFeed(list);
        setLoading(false);
      })
      .catch(() => { /* backup is optional */ })
      .finally(() => clearTimeout(snapTimer));

    fetch(PUBLIC_FEED_URL, {
      credentials: 'omit',               // no cookies/token: keeps it cacheable
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(data => {
        liveArrived = true;
        const list = Array.isArray(data.feed) ? data.feed : [];
        writeSavedFeed(list);
        if (!authedLoaded.current) {
          setFeed(list);
          setLoading(false);
        }
      })
      .catch(err => console.warn('Public stories fetch failed:', err.message))
      .finally(() => clearTimeout(timer));

    return () => { clearTimeout(timer); clearTimeout(snapTimer); controller.abort(); snapCtrl.abort(); };
  }, []);

  useEffect(() => {
    const stopPublic = loadPublicFeed();
    loadFeed();
    const giveUpTimer = setTimeout(() => setGaveUp(true), PAINT_TIMEOUT_MS);
    return () => {
      stopPublic();
      clearTimeout(giveUpTimer);
      if (retryTimer.current) clearTimeout(retryTimer.current);
    };
  }, [loadFeed, loadPublicFeed]);

  // The row must always open at its very first avatar. Reset once the bar
  // first paints (and again when the personalised feed replaces the public
  // one) so the first ring is never left half-clipped off the left edge.
  // Something (late-loading images, the public→personal feed swap, scroll
  // snapping, focus) can move the row after first paint. Until the visitor
  // touches the row themselves, any scroll is undone, so it always rests at
  // the first avatar. Gives up after 4 s or on the first gesture.
  useEffect(() => {
    const el = scrollRef.current;
    if (loading || !el) return undefined;

    let userMoved = false;
    const release = () => { userMoved = true; };
    const pin = () => { if (!userMoved && el.scrollLeft !== 0) el.scrollLeft = 0; };

    pin();
    el.addEventListener('scroll', pin, { passive: true });
    ['pointerdown', 'wheel', 'touchstart', 'keydown'].forEach(ev =>
      el.addEventListener(ev, release, { once: true, passive: true }));
    const stop = setTimeout(() => el.removeEventListener('scroll', pin), 4000);

    return () => {
      clearTimeout(stop);
      el.removeEventListener('scroll', pin);
      ['pointerdown', 'wheel', 'touchstart', 'keydown'].forEach(ev =>
        el.removeEventListener(ev, release));
    };
  }, [loading, authState, feed.length]);

  const myEntry      = feed.find(e => Number(e.user_id) === meId);
  const otherEntries = feed.filter(e => Number(e.user_id) !== meId);

  // Same left-to-right order the bar renders in: your story bubble
  // first (if you have one), then everyone else. Hopping after the
  // last story just walks forward through this list.
  const allEntries = myEntry ? [myEntry, ...otherEntries] : otherEntries;

  const viewingEntry = viewIndex !== null ? allEntries[viewIndex] : null;

  // ─── Open a story group at a specific position in the bar ────────────────
  const openEntryAt = (idx) => {
    if (idx < 0 || idx >= allEntries.length) { setViewIndex(null); return; }
    setViewIndex(idx);
  };

  const handleStoryClick = (entry) => {
    const idx = allEntries.findIndex(e => Number(e.user_id) === Number(entry.user_id));
    openEntryAt(idx === -1 ? 0 : idx);
  };

  // NOTE — removed the effect that used to live here, which called
  // api.markStoryViewed(firstUnseen.id) on every viewIndex change with
  // no isOwn check. `viewed_by_me` (from StorySerializer) is
  // obj.views.filter(viewer=request.user).exists() — since you, the
  // owner, never record a StoryView on your own story, your own story
  // always looked like "firstUnseen" from your own perspective too. That
  // meant opening your own entry in the bar fired a mark-viewed call on
  // your own story every time, undermining the isOwn guard that
  // StoryViewer's internal marking logic already enforces correctly.
  // StoryViewer already handles marking-as-viewed itself (owner-guarded,
  // deduped per story via viewedIdsRef) once its intro hold elapses, so
  // this was also firing a redundant second call for non-owner views.

  // ─── Called by StoryViewer once the current entry's last story ends ──────
  // (auto-advance timer running out, or tapping/pressing right past it).
  // Distinct from onClose, which is only the explicit "X" / Escape exit.
  // After the very last entry: close the viewer, and if the visitor is
  // confirmed logged out, send them to the login page. (Logged-in users
  // and "can't tell" visitors just get the viewer closed, as before.)
  const handleEntryFinished = useCallback(() => {
    if (viewIndex === null) return;
    const next = viewIndex + 1;
    if (next < allEntries.length) {
      setViewIndex(next);
      return;
    }
    setViewIndex(null);
    if (authState === 'out') window.location.assign(LOGIN_PATH);
  }, [viewIndex, allEntries.length, authState]);

  const handleUploadComplete = useCallback((newStory) => {
    setUploading(false);
    setFeed(prev => {
      const existing = prev.find(e => Number(e.user_id) === meId);
      if (existing) {
        return prev.map(e =>
          Number(e.user_id) === meId
            ? { ...e, stories: [newStory, ...(e.stories || [])], has_unseen: true }
            : e
        );
      }
      return [{
        user_id:     meId,
        username:    newStory.username,
        story_count: 1,
        has_unseen:  true,
        stories:     [newStory],
      }, ...prev];
    });
  }, [meId]);

  // ─── Called by StoryViewer after marking a story viewed ──────────────────
  // Increments views_count optimistically and flips viewed_by_me
  const handleViewed = useCallback((id) => {
    setFeed(prev => prev.map(entry => {
      const hasStory = entry.stories.some(s => s.id === id);
      if (!hasStory) return entry;

      const updatedStories = entry.stories.map(s =>
        s.id === id
          ? { ...s, viewed_by_me: true, views_count: (s.views_count || 0) + 1 }
          : s
      );
      return {
        ...entry,
        stories:    updatedStories,
        has_unseen: updatedStories.some(s => !s.viewed_by_me),
      };
    }));
  }, []);

  // ─── Called by StoryViewer when a story is deleted ───────────────────────
  const handleDelete = useCallback((storyId) => {
    setFeed(prev =>
      prev
        .map(entry => ({
          ...entry,
          stories: entry.stories.filter(s => s.id !== storyId),
        }))
        .filter(entry => entry.stories.length > 0)
    );
  }, []);

  // Nothing yet: skeleton for up to PAINT_TIMEOUT_MS, then hide the row
  // (it shows up by itself when data finally arrives).
  if (loading) return gaveUp ? null : <StoriesBarSkeleton />;

  // Logged out and no stories to show — render nothing rather than an
  // empty bar.
  if (feed.length === 0 && readOnly) return null;

  const myRingClass = myEntry
    ? (myEntry.has_unseen ? 'story-ring story-ring--active' : 'story-ring story-ring--viewed')
    : 'story-ring story-ring--add';

  return (
    <>
      <div className="stories-bar">
        <div className="stories-scroll" ref={scrollRef}>

          {myEntry && !readOnly && (
            <button
              className="story story--add-more"
              onClick={() => setUploading(true)}
              aria-label="Add another story"
            >
              <div className="story-ring story-ring--add">
                <div className="story-avatar story-avatar--add" style={{ padding: 0, overflow: 'hidden' }}>
                  <span className="story-add-icon">+</span>
                </div>
              </div>
              <span className="story-name">+ story</span>
            </button>
          )}

          {/* "Your story" / add button only for logged-in users — it opens
              the uploader, which needs a login. */}
          {!readOnly && (
            <button
              className="story story--add"
              onClick={() => myEntry ? handleStoryClick(myEntry) : setUploading(true)}
              aria-label="Your story"
            >
              <div className={myRingClass}>
                <div className="story-avatar story-avatar--add" style={{ padding: 0, overflow: 'hidden' }}>
                  {myEntry?.avatar
                    ? <img
                        src={myEntry.avatar}
                        alt="your story"
                        style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }}
                      />
                    : <span className="story-add-icon">
                        {myEntry ? (myEntry.username || '??').slice(0, 2).toUpperCase() : '+'}
                      </span>
                  }
                </div>
              </div>
              <span className="story-name">your story</span>
            </button>
          )}

          {otherEntries.map(entry => (
            <StoryEntry
              key={entry.user_id}
              entry={entry}
              onClick={() => handleStoryClick(entry)}
            />
          ))}

        </div>
      </div>

      {viewingEntry && (
        <StoryViewer
          // Remounts the viewer per person so all its internal timers,
          // audio/video refs, and progress state start clean instead of
          // needing to be manually reset for every hop.
          key={viewingEntry.user_id}
          stories={viewingEntry.stories}
          username={viewingEntry.username}
          avatar={viewingEntry.avatar}
          isOwn={Number(viewingEntry.user_id) === meId}
          trackViews={authState === 'in'}
          onClose={() => setViewIndex(null)}
          onFinished={handleEntryFinished}
          onDelete={handleDelete}
          onViewed={handleViewed}
        />
      )}

      {uploading && !readOnly && (
        <StoryUpload
          onComplete={handleUploadComplete}
          onClose={() => setUploading(false)}
        />
      )}
    </>
  );
}

function StoryEntry({ entry, onClick }) {
  const initials  = (entry.username || '??').slice(0, 2).toUpperCase();
  const ringClass = entry.has_unseen
    ? 'story-ring story-ring--active'
    : 'story-ring story-ring--viewed';

  return (
    <button className="story" onClick={onClick} aria-label={entry.username}>
      <div className={ringClass}>
        <div className="story-avatar" style={{ padding: 0, overflow: 'hidden' }}>
          {entry.avatar
            ? <img
                src={entry.avatar}
                alt={entry.username}
                style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }}
              />
            : initials
          }
        </div>
      </div>
      <span className="story-name">{entry.username}</span>
    </button>
  );
}