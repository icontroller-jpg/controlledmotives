import { useState, useEffect, useCallback, useRef } from 'react';
import { api } from '../api';
import StoryViewer from './StoriesViewer';
import StoryUpload from './StoriesUpload';
import './StoriesBar.css';

const MAX_RETRIES = 4;
const RETRY_DELAY_MS = 3000;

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
  const [feed,        setFeed]        = useState([]);
  const [meId,        setMeId]        = useState(null);
  const [loading,     setLoading]     = useState(true);
  const [uploading,   setUploading]   = useState(false);
  const retryCount = useRef(0);
  const retryTimer = useRef(null);

  // Index into `allEntries` (see below) of the story group currently
  // open in the viewer, or null when the viewer is closed. Tracking an
  // index — rather than a snapshot of the clicked entry — is what lets
  // "finished last story" advance to whichever entry comes next in the
  // bar, instead of only ever being able to close.
  const [viewIndex, setViewIndex] = useState(null);

  const loadFeed = useCallback(() => {
    api.getStoryFeed()
      .then(data => {
        retryCount.current = 0;
        setMeId(data.me != null ? Number(data.me) : null);
        setFeed(Array.isArray(data.feed) ? data.feed : []);
        setLoading(false);
      })
      .catch(err => {
        console.warn('StoriesBar fetch failed:', err.message);
        const isSessionErr = err.message.includes('Session expired');
        if (isSessionErr) { setLoading(false); return; }
        if (retryCount.current < MAX_RETRIES) {
          retryCount.current += 1;
          retryTimer.current = setTimeout(loadFeed, RETRY_DELAY_MS);
        } else {
          setLoading(false);
        }
      });
  }, []);

  useEffect(() => {
    loadFeed();
    return () => { if (retryTimer.current) clearTimeout(retryTimer.current); };
  }, [loadFeed]);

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
  const handleEntryFinished = useCallback(() => {
    setViewIndex(prev => {
      if (prev === null) return null;
      const next = prev + 1;
      return next < allEntries.length ? next : null;
    });
  }, [allEntries.length]);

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

  if (loading) return <StoriesBarSkeleton />;

  const myRingClass = myEntry
    ? (myEntry.has_unseen ? 'story-ring story-ring--active' : 'story-ring story-ring--viewed')
    : 'story-ring story-ring--add';

  return (
    <>
      <div className="stories-bar">
        <div className="stories-scroll">

          {myEntry && (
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
          isOwn={Number(viewingEntry.user_id) === meId}
          onClose={() => setViewIndex(null)}
          onFinished={handleEntryFinished}
          onDelete={handleDelete}
          onViewed={handleViewed}
        />
      )}

      {uploading && (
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